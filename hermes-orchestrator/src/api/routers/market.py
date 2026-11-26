"""
Hermes Orchestrator — Market Router (`market.py`) — F1-T2, F1-T3, F1-T4, F2

Prefixo do router: `/market` (montado em `src/main.py` sob `/api/v1` -> `/api/v1/market/...`).
Regras invioláveis:
- Zero mock: se uma fonte externa (CCEE PLD, BBCE forward, etc.) ainda não tiver dados
  no banco, retorna `status: "em_preparacao"` e metadados explícitos da fonte faltante,
  jamais inventando números.
- Expõe o contrato de metadados obrigatório: `event_time`, `publish_time`, `collected_time`,
  `source_version`, `freshness`, `license`.
- Expõe as métricas reais do protocolo congelado (`frozen_metrics_v2.json` — F0-T2/T3)
  incluindo `FAR`, `POD`, `cover_all`, `cover_ramp` e a reconciliação `NE_WIND`.
"""
from __future__ import annotations

import json
import csv
import hashlib
import io
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sqlite3
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo
from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy import select, func, desc
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.deps import get_db_session
from src.agents.forecasting.inference import MODEL_REGISTRY, resolve_specialist_predictor
from src.agents.market import (
    ingest_aneel_siga_catalog,
    ingest_ccee_pld_historical,
    ingest_ccee_pld_open_data,
    ingest_ons_curtailment_open_data,
    ingest_ons_hydrology_open_data,
    sync_ons_market_summary,
    ensure_retail_tariffs_seeded,
    calculate_acl_migration_savings,
    OFFICIAL_DISTRIBUTOR_TARIFFS,
    BANDEIRAS_TARIFARIAS,
    CURRENT_BANDEIRA_DEFAULT,
    ensure_default_portfolios_seeded,
    get_latest_plds_by_subsystem,
    calculate_portfolio_metrics,
    run_portfolio_stress_test,
)
from src.agents.market.bess_optimizer import optimize_bess_dispatch
from src.agents.market.shadow_engine import (
    aggregate_net_load_forecasts,
    build_delta_ons_series,
    component_delta_attribution,
    estimate_curtailment_risk,
    estimate_shadow_prices,
    find_historical_price_analogs,
    walk_forward_price_gate,
)
from src.models.database import (
    CurtailmentEvent,
    Forecast,
    MarketAssetCatalog,
    MarketDecisionJournalEntry,
    MarketForwardCurve,
    MarketOperatorSchedule,
    MarketPrice,
    MarketSourceHealth,
    MarketHydrology,
    MarketPortfolioContract,
    MarketRetailTariff,
    BessOptimizationRun,
    MeteoBasinVintage,
    ModelSkillScoreboard,
    SubstationVerticalLoad,
)

router = APIRouter(prefix="/market", tags=["market"])

_PROJECT_ROOT = Path(__file__).resolve().parents[3]
_SAFE_DB_PATH = Path.home() / ".energetico" / "jobs.db"
_DEFAULT_DB_PATH = _SAFE_DB_PATH if _SAFE_DB_PATH.exists() else (_PROJECT_ROOT / "jobs.db")
_FROZEN_METRICS_PATH = _PROJECT_ROOT / "data" / "processed" / "frozen_metrics_v2.json"

MARKET_MENU_SECTIONS: List[Dict[str, Any]] = [
    {"id": "overview", "order": 1, "label": "Visão Geral", "priority": "P1", "category": "Operação & Preço"},
    {"id": "prices_curves", "order": 2, "label": "Preços e Curvas", "priority": "P1", "category": "Operação & Preço"},
    {"id": "supply_load", "order": 3, "label": "Oferta, Carga e Intercâmbios", "priority": "P1", "category": "Operação & Preço"},
    {"id": "renewables_curtailment", "order": 4, "label": "Renováveis e Curtailment", "priority": "P1", "category": "Renováveis & Clima"},
    {"id": "climate_hydro", "order": 5, "label": "Clima e Hidrologia", "priority": "P1", "category": "Renováveis & Clima"},
    {"id": "portfolios_ccee", "order": 6, "label": "Carteiras, Contratos e Exposição CCEE", "priority": "P2", "category": "Comercial & Risco"},
    {"id": "bess_flex", "order": 7, "label": "BESS e Flexibilidade", "priority": "P3", "category": "Flexibilidade & Ativos"},
    {"id": "assets_grid", "order": 8, "label": "Ativos, Rede e Disponibilidade", "priority": "P1", "category": "Flexibilidade & Ativos"},
    {"id": "scenarios_risk", "order": 9, "label": "Cenários e Risco", "priority": "P2", "category": "Comercial & Risco"},
    {"id": "regulation_auctions", "order": 10, "label": "Regulação e Leilões", "priority": "P1", "category": "Governança & Varejo"},
    {"id": "retail_consumer", "order": 11, "label": "Varejo e Consumidor", "priority": "P3", "category": "Governança & Varejo"},
    {"id": "alerts_journal", "order": 12, "label": "Alertas e Diário de Decisão", "priority": "P1", "category": "Governança & Varejo"},
    {"id": "sources_quality", "order": 13, "label": "Fontes e Qualidade", "priority": "P1", "category": "Governança & Varejo"},
]


async def _ensure_health_seeded(db: AsyncSession) -> None:
    count_q = await db.execute(select(func.count()).select_from(MarketSourceHealth))
    if (count_q.scalar_one() or 0) == 0:
        await sync_ons_market_summary(db)
        await ingest_aneel_siga_catalog(db)
    await ensure_retail_tariffs_seeded(db)
    await ensure_default_portfolios_seeded(db)


@router.get("/status")
async def get_market_status(db: AsyncSession = Depends(get_db_session)) -> Dict[str, Any]:
    """
    Status geral do módulo Mercado, menu de 13 opções, estado do roteador de 16 especialistas
    e resumo das fontes reais conectadas vs. em preparação.
    """
    await _ensure_health_seeded(db)

    health_rows = (await db.execute(select(MarketSourceHealth))).scalars().all()
    prices_count = int((await db.execute(select(func.count()).select_from(MarketPrice))).scalar_one() or 0)
    assets_count = int((await db.execute(select(func.count()).select_from(MarketAssetCatalog))).scalar_one() or 0)

    # Ensure all 16 specialists are resolved in registry
    for sub in ("NE", "SE", "S", "N"):
        for asset in ("WIND", "SOLAR", "HYDRO", "LOAD"):
            resolve_specialist_predictor(sub, asset)

    connected_sources = [h.source_key for h in health_rows if h.status == "conectado"]
    pending_sources = [h.source_key for h in health_rows if h.status != "conectado"]

    return {
        "status": "operacional_parcial" if connected_sources else "em_preparacao",
        "fonte": "ONS Dados Abertos + CCEE Dados Abertos + ANEEL SIGA + Motor Especialista 4x4",
        "zero_mock_policy": True,
        "specialist_models_loaded": len(MODEL_REGISTRY),
        "market_prices_count": prices_count,
        "asset_catalog_count": assets_count,
        "connected_sources": connected_sources,
        "pending_sources": pending_sources,
        "menu_sections": MARKET_MENU_SECTIONS,
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/health")
async def get_market_sources_health(
    refresh: bool = Query(False, description="Se True, ressincroniza ONS/ANEEL/CCEE antes de retornar"),
    db: AsyncSession = Depends(get_db_session),
) -> Dict[str, Any]:
    """
    Dashboard 13 — Fontes e Qualidade: retorna o contrato de metadados completo de cada fonte
    sem jamais expor valores secretos de chaves de API.
    """
    if refresh:
        await ingest_ccee_pld_historical(db)
        await ingest_ons_curtailment_open_data(db)
        await sync_ons_market_summary(db)
        await ingest_aneel_siga_catalog(db)
    else:
        await _ensure_health_seeded(db)

    now_utc = datetime.now(timezone.utc)
    rows = (await db.execute(select(MarketSourceHealth).order_by(MarketSourceHealth.source_key))).scalars().all()
    items = []
    stale_alerts = []
    for r in rows:
        freshness_val = r.freshness
        age_hours: Optional[float] = None
        if r.status == "conectado" and r.last_collected_time:
            col_dt = r.last_collected_time
            if col_dt.tzinfo is None:
                col_dt = col_dt.replace(tzinfo=timezone.utc)
            age_hours = round((now_utc - col_dt).total_seconds() / 3600.0, 2)
            freshness_val = "recente" if age_hours <= 6.0 else "defasado"
            if freshness_val != r.freshness:
                r.freshness = freshness_val
            if age_hours > 6.0:
                stale_alerts.append({
                    "source_key": r.source_key,
                    "display_name": r.display_name,
                    "age_hours": age_hours,
                    "threshold_hours": 6.0,
                    "severity": "warning" if age_hours <= 24.0 else "critical",
                    "remediation": "POST /api/v1/market/sync ou GET /api/v1/market/health?refresh=true",
                })
        items.append({
            "source_key": r.source_key,
            "display_name": r.display_name,
            "category": r.category,
            "provider_org": r.provider_org,
            "cadence_expected": r.cadence_expected,
            "requires_credentials": r.requires_credentials,
            "credential_env_var": r.credential_env_var,
            "credential_configured": r.credential_configured,
            "status": r.status,
            "freshness": freshness_val,
            "age_hours": age_hours,
            "event_time": r.last_event_time.isoformat() if r.last_event_time else None,
            "publish_time": r.last_publish_time.isoformat() if r.last_publish_time else None,
            "collected_time": r.last_collected_time.isoformat() if r.last_collected_time else None,
            "source_version": r.source_version,
            "row_count": r.row_count,
            "license": r.license,
            "official_url": r.official_url,
            "notes": r.notes,
        })
    if stale_alerts:
        await db.commit()
    return {
        "total_sources": len(items),
        "connected_count": sum(1 for i in items if i["status"] == "conectado"),
        "stale_count": len(stale_alerts),
        "stale_alerts": stale_alerts,
        "sources": items,
    }


@router.post("/sync")
async def trigger_market_public_sync(db: AsyncSession = Depends(get_db_session)) -> Dict[str, Any]:
    """Aciona coleta sob demanda das fontes públicas (ONS, CCEE PLD_HORARIO 2025/2026, Constrained-Off ONS, ANEEL SIGA)."""
    ccee_res = await ingest_ccee_pld_historical(db)
    coff_res = await ingest_ons_curtailment_open_data(db)
    hydro_res = await ingest_ons_hydrology_open_data(db)
    aneel_res = await ingest_aneel_siga_catalog(db)
    await ensure_retail_tariffs_seeded(db)
    await ensure_default_portfolios_seeded(db)
    ons_res = await sync_ons_market_summary(db)
    return {
        "status": "synced",
        "ons": ons_res,
        "ons_curtailment": coff_res,
        "ons_hydrology": hydro_res,
        "aneel": aneel_res,
        "ccee": ccee_res,
        "synced_at_utc": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/overview")
async def get_market_overview(
    subsystem: str = Query("NE", description="Subsistema: NE, SE_CO, S, N ou ALL"),
    db: AsyncSession = Depends(get_db_session),
) -> Dict[str, Any]:
    """
    Dashboard 1 — Visão Geral do Mercado: consolida observações reais ONS (geração/carga),
    métricas auditadas de rampa/previsão 4×4 (`frozen_metrics_v2.json`), preços PLD CCEE
    (se presentes no banco) e saúde das fontes.
    """
    await _ensure_health_seeded(db)
    sub_db = "SE" if subsystem.upper() == "SE_CO" else subsystem.upper()

    # Load real latest generation & load from SQLite jobs.db
    db_path = _DEFAULT_DB_PATH
    gen_by_tech: Dict[str, Any] = {}
    latest_load_mw: Optional[float] = None
    latest_load_ts: Optional[str] = None
    recent_ramps: List[Dict[str, Any]] = []

    if db_path.exists():
        conn = sqlite3.connect(str(db_path))
        conn.row_factory = sqlite3.Row
        try:
            if sub_db == "ALL":
                g_rows = conn.execute(
                    """
                    SELECT technology, source_timestamp, SUM(value_mwmed) as val
                      FROM generation_observations
                     WHERE aggregation_level = 'subsystem_hourly'
                       AND value_mwmed IS NOT NULL
                       AND source_timestamp = (
                           SELECT MAX(source_timestamp) FROM generation_observations WHERE value_mwmed IS NOT NULL
                       )
                     GROUP BY technology, source_timestamp
                    """
                ).fetchall()
            else:
                g_rows = conn.execute(
                    """
                    SELECT technology, source_timestamp, value_mwmed as val
                      FROM generation_observations
                     WHERE subsystem = ? AND aggregation_level = 'subsystem_hourly'
                       AND value_mwmed IS NOT NULL
                     ORDER BY source_timestamp DESC
                     LIMIT 12
                    """,
                    (sub_db,),
                ).fetchall()
            for r in g_rows:
                tech = str(r["technology"])
                if tech not in gen_by_tech:
                    gen_by_tech[tech] = {
                        "value_mwmed": round(float(r["val"]), 2),
                        "event_time": str(r["source_timestamp"]),
                        "source": "ONS Dados Abertos (geracao_usina_2)",
                        "freshness": "recente",
                    }

            l_row = conn.execute(
                """
                SELECT source_timestamp, SUM(value_mwmed) as total_load
                  FROM load_observations
                 WHERE (? = 'ALL' OR subsystem = ?)
                   AND value_mwmed IS NOT NULL
                 GROUP BY source_timestamp
                 ORDER BY source_timestamp DESC
                 LIMIT 1
                """,
                (sub_db, sub_db),
            ).fetchone()
            if l_row and l_row["total_load"] is not None:
                latest_load_mw = round(float(l_row["total_load"]), 2)
                latest_load_ts = str(l_row["source_timestamp"])

            r_rows = conn.execute(
                """
                SELECT id, subsystem, asset_id, start_time_utc, end_time_utc,
                       delta_power_mw, ramp_rate_mw_min, event_type, severity
                  FROM ramp_events
                 WHERE (? = 'ALL' OR subsystem = ?)
                 ORDER BY start_time_utc DESC
                 LIMIT 8
                """,
                (sub_db, sub_db),
            ).fetchall()
            recent_ramps = [dict(r) for r in r_rows]
        except Exception:
            pass
        finally:
            conn.close()

    # Check PLD prices in market_prices
    sub_pld = "SE_CO" if sub_db in ("SE", "SE_CO", "ALL") else sub_db
    pld_q = await db.execute(
        select(MarketPrice)
        .where(MarketPrice.submarket == sub_pld)
        .order_by(desc(MarketPrice.event_time))
        .limit(1)
    )
    latest_pld = pld_q.scalar_one_or_none()

    frozen_summary = None
    if _FROZEN_METRICS_PATH.exists():
        try:
            frozen_data = json.loads(_FROZEN_METRICS_PATH.read_text(encoding="utf-8"))
            frozen_summary = {
                "protocol_version": frozen_data.get("protocol_version"),
                "canonical_window": frozen_data.get("canonical_holdout_window"),
                "summary": frozen_data.get("summary"),
                "ne_wind_reconciliation": frozen_data.get("ne_wind_reconciliation"),
            }
        except Exception:
            frozen_summary = None

    return {
        "subsystem_requested": subsystem,
        "subsystem_normalized": sub_db,
        "generation_latest": gen_by_tech,
        "load_latest": {
            "status": "conectado" if latest_load_mw is not None else "em_preparacao",
            "value_mwmed": latest_load_mw,
            "event_time": latest_load_ts,
            "source": "ONS Carga Verificada",
            "freshness": "recente" if latest_load_mw is not None else "indisponivel",
        },
        "pld_latest": (
            {
                "status": "conectado",
                "submarket": latest_pld.submarket,
                "price_type": latest_pld.price_type,
                "value_brl_mwh": latest_pld.value_brl_mwh,
                "unit": latest_pld.unit,
                "event_time": latest_pld.event_time.isoformat(),
                "publish_time": latest_pld.publish_time.isoformat() if latest_pld.publish_time else None,
                "collected_time": latest_pld.collected_time.isoformat(),
                "source_version": latest_pld.source_version,
                "freshness": latest_pld.freshness,
                "license": latest_pld.license,
            }
            if latest_pld is not None
            else {
                "status": "em_preparacao",
                "submarket": sub_pld,
                "value_brl_mwh": None,
                "missing_source": "CCEE Dados Abertos (conjunto pld_horario) — acione 'Sincronizar Fontes Públicas' ou aguarde janela de rede.",
                "freshness": "indisponivel",
            }
        ),
        "recent_ramp_events": recent_ramps,
        "frozen_evaluation_summary": frozen_summary,
    }


@router.get("/prices")
async def get_market_prices(
    submarket: str = Query("NE", description="SE_CO, S, NE, N"),
    limit: int = Query(168, ge=1, le=1000),
    db: AsyncSession = Depends(get_db_session),
) -> Dict[str, Any]:
    """
    Dashboard 2 — Preços e Curvas: retorna série real de PLD Horário/Sombra da CCEE
    e status explícito da curva forward BBCE (sem simular valores quando ausente).
    """
    sub_norm = "SE_CO" if submarket.upper() in ("SE", "SE_CO") else submarket.upper()
    rows = (
        await db.execute(
            select(MarketPrice)
            .where(MarketPrice.submarket == sub_norm)
            .order_by(desc(MarketPrice.event_time))
            .limit(limit)
        )
    ).scalars().all()

    forward_rows = (
        await db.execute(
            select(MarketForwardCurve)
            .where(MarketForwardCurve.submarket == sub_norm)
            .order_by(desc(MarketForwardCurve.event_time))
            .limit(limit)
        )
    ).scalars().all()

    return {
        "submarket": sub_norm,
        "pld_horario": {
            "status": "conectado" if rows else "em_preparacao",
            "source": "CCEE Dados Abertos (pld_horario)",
            "missing_reason": None if rows else "Falta sincronização do arquivo CSV pld_horario da CCEE Dados Abertos.",
            "count": len(rows),
            "series": [
                {
                    "event_time": r.event_time.isoformat(),
                    "publish_time": r.publish_time.isoformat() if r.publish_time else None,
                    "collected_time": r.collected_time.isoformat(),
                    "source_version": r.source_version,
                    "price_type": r.price_type,
                    "value_brl_mwh": r.value_brl_mwh,
                    "unit": r.unit,
                    "freshness": r.freshness,
                    "license": r.license,
                }
                for r in reversed(rows)
            ],
        },
        "forward_curve": {
            "status": "conectado" if forward_rows else "em_preparacao",
            "source": "BBCE Connect / EHUB",
            "missing_reason": (
                None
                if forward_rows
                else "Em preparação — falta fonte comercial contratada (credenciais BBCE_EHUB_USER e BBCE_API_KEY)."
            ),
            "count": len(forward_rows),
            "series": [
                {
                    "product_code": f.product_code,
                    "tenor_start": f.tenor_start.isoformat(),
                    "tenor_end": f.tenor_end.isoformat(),
                    "price_brl_mwh": f.price_brl_mwh,
                    "event_time": f.event_time.isoformat(),
                    "freshness": f.freshness,
                }
                for f in forward_rows
            ],
        },
    }


@router.get("/supply")
async def get_market_supply_and_net_load(
    subsystem: str = Query("NE", description="NE, SE_CO, S, N"),
    limit: int = Query(168, ge=24, le=720),
) -> Dict[str, Any]:
    """
    Dashboard 3 — Oferta, Carga e Intercâmbios: retorna a série horária real de geração por fonte,
    carga observada e carga líquida (`Carga - (Eólica + Solar)`) do subsistema a partir do banco.
    """
    sub_db = "SE" if subsystem.upper() == "SE_CO" else subsystem.upper()
    db_path = _DEFAULT_DB_PATH
    if not db_path.exists():
        return {"status": "em_preparacao", "subsystem": sub_db, "series": []}

    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        gen_rows = conn.execute(
            """
            SELECT source_timestamp, technology, value_mwmed
              FROM generation_observations
             WHERE subsystem = ? AND aggregation_level = 'subsystem_hourly'
               AND value_mwmed IS NOT NULL
             ORDER BY source_timestamp DESC
             LIMIT ?
            """,
            (sub_db, limit * 4),
        ).fetchall()

        load_rows = conn.execute(
            """
            SELECT source_timestamp, SUM(value_mwmed) as load_mw
              FROM load_observations
             WHERE subsystem = ? AND value_mwmed IS NOT NULL
             GROUP BY source_timestamp
             ORDER BY source_timestamp DESC
             LIMIT ?
            """,
            (sub_db, limit),
        ).fetchall()
    finally:
        conn.close()

    by_ts: Dict[str, Dict[str, Any]] = {}
    for r in gen_rows:
        ts = str(r["source_timestamp"])
        entry = by_ts.setdefault(ts, {"event_time": ts, "wind_mw": None, "solar_mw": None, "hydro_mw": None, "load_mw": None})
        tech = str(r["technology"])
        if tech == "Eólica":
            entry["wind_mw"] = round(float(r["value_mwmed"]), 2)
        elif tech == "Solar fotovoltaica":
            entry["solar_mw"] = round(float(r["value_mwmed"]), 2)
        elif tech == "Hidrelétrica":
            entry["hydro_mw"] = round(float(r["value_mwmed"]), 2)

    for r in load_rows:
        ts = str(r["source_timestamp"])
        entry = by_ts.setdefault(ts, {"event_time": ts, "wind_mw": None, "solar_mw": None, "hydro_mw": None, "load_mw": None})
        if r["load_mw"] is not None:
            entry["load_mw"] = round(float(r["load_mw"]), 2)

    sorted_series = sorted(by_ts.values(), key=lambda x: x["event_time"])[-limit:]
    for item in sorted_series:
        w = item["wind_mw"] or 0.0
        s = item["solar_mw"] or 0.0
        l = item["load_mw"]
        item["net_load_mw"] = round(l - (w + s), 2) if l is not None else None

    return {
        "status": "conectado" if sorted_series else "em_preparacao",
        "subsystem": sub_db,
        "source": "ONS Dados Abertos (generation_observations + load_observations)",
        "timezone_basis": "America/Sao_Paulo (UTC-3)",
        "freshness": "recente" if sorted_series else "indisponivel",
        "count": len(sorted_series),
        "series": sorted_series,
    }


@router.get("/curtailment-and-ramps")
async def get_market_renewables_and_curtailment(
    subsystem: str = Query("NE", description="NE, SE_CO, S, N"),
    db: AsyncSession = Depends(get_db_session),
) -> Dict[str, Any]:
    """
    Dashboard 4 — Renováveis, Rampas 4×4 e Curtailment:
    Expõe com transparência total as métricas do protocolo congelado (F0-T2/T3: cobertura global,
    cobertura em rampas, POD, FAR antes/depois do ajuste) por alvo e o status da tabela de
    eventos de restrição de operação (constrained-off ONS).
    """
    sub_db = "SE" if subsystem.upper() == "SE_CO" else subsystem.upper()

    frozen_targets: List[Dict[str, Any]] = []
    reconciliation: Optional[Dict[str, Any]] = None
    if _FROZEN_METRICS_PATH.exists():
        data = json.loads(_FROZEN_METRICS_PATH.read_text(encoding="utf-8"))
        reconciliation = data.get("ne_wind_reconciliation")
        frozen_targets = [
            t for t in data.get("targets", [])
            if sub_db == "ALL" or t.get("subsystem") == sub_db
        ]

    curt_stmt = select(CurtailmentEvent)
    if sub_db != "ALL":
        curt_stmt = curt_stmt.where(CurtailmentEvent.subsystem == sub_db)
    curt_rows = (
        await db.execute(curt_stmt.order_by(desc(CurtailmentEvent.event_time)).limit(100))
    ).scalars().all()

    claim_stmt = select(CurtailmentEvent)
    if sub_db != "ALL":
        claim_stmt = claim_stmt.where(CurtailmentEvent.subsystem == sub_db)
    all_claim_rows = (await db.execute(claim_stmt.order_by(desc(CurtailmentEvent.collected_time)))).scalars().all()
    latest_claim_rows: Dict[tuple, CurtailmentEvent] = {}
    for event in all_claim_rows:
        natural_key = (
            event.source_type,
            event.ceg or event.plant_name,
            event.event_time.isoformat(),
        )
        latest_claim_rows.setdefault(natural_key, event)

    non_reimbursable_mwh = 0.0
    ene_par_mwh = 0.0
    rel_franchise_mwh = 0.0
    cnf_disqualified_mwh = 0.0
    ess_reimbursable_mwh = 0.0
    ess_rel_reimbursable_mwh = 0.0
    ess_cnf_reimbursable_mwh = 0.0
    historical_candidate_mwh = 0.0
    pending_mwh = 0.0
    missing_duration_count = 0
    unknown_code_count = 0
    historical_term_events = 0
    ess_candidate_events = 0
    pending_by_reason: Dict[str, int] = {}
    for event in latest_claim_rows.values():
        reason = (event.reason_code_raw or "").upper()
        total_event_mwh = (
            max(0.0, event.curtailed_mwmed) * event.event_duration_minutes / 60.0
            if event.event_duration_minutes is not None
            else None
        )
        if reason in {"ENE", "PAR", "CNF", "REL"} and total_event_mwh is None:
            missing_duration_count += 1
        if reason not in {"ENE", "PAR", "CNF", "REL"}:
            unknown_code_count += 1
            if total_event_mwh is not None:
                pending_mwh += total_event_mwh
        known_non_reimbursable = event.non_reimbursable_mwh
        if reason in {"ENE", "PAR"}:
            amount = known_non_reimbursable if known_non_reimbursable is not None else total_event_mwh
            if amount is not None:
                ene_par_mwh += amount
                non_reimbursable_mwh += amount
        elif known_non_reimbursable is not None:
            non_reimbursable_mwh += known_non_reimbursable
            if reason == "REL" and event.compensation_regime == "ESS":
                rel_franchise_mwh += known_non_reimbursable
            elif reason == "CNF" and event.eligibility_status == "ineligible":
                cnf_disqualified_mwh += known_non_reimbursable
        if event.reimbursable_mwh is not None and event.compensation_regime == "ESS":
            ess_reimbursable_mwh += event.reimbursable_mwh
            if event.reimbursable_mwh > 0 and reason in {"REL", "CNF"}:
                ess_candidate_events += 1
            if reason == "REL":
                ess_rel_reimbursable_mwh += event.reimbursable_mwh
            elif reason == "CNF":
                ess_cnf_reimbursable_mwh += event.reimbursable_mwh
        elif event.reimbursable_mwh is not None and event.compensation_regime == "historical_term_commitment":
            historical_candidate_mwh += event.reimbursable_mwh
            historical_term_events += 1
            if total_event_mwh is not None:
                pending_mwh += total_event_mwh
        elif reason in {"CNF", "REL"}:
            pending_by_reason[reason] = pending_by_reason.get(reason, 0) + 1
            if total_event_mwh is not None:
                pending_mwh += total_event_mwh

    if not latest_claim_rows:
        claim_status = "em_preparacao"
    else:
        if pending_by_reason or missing_duration_count or historical_term_events or unknown_code_count:
            claim_status = "pendente_dados"
        elif ess_candidate_events:
            claim_status = "candidato_ressarcimento"
        else:
            claim_status = "calculado"

    return {
        "subsystem": sub_db,
        "specialist_models_metrics": {
            "status": "conectado" if frozen_targets else "em_preparacao",
            "protocol_version": "frozen-v2.0",
            "ne_wind_reconciliation": reconciliation,
            "targets": frozen_targets,
        },
        "curtailment_constrained_off": {
            "status": "conectado" if curt_rows else "em_preparacao",
            "source": "ONS Dados Abertos — Restrição de Operação Constrained-Off Eólico/Solar",
            "missing_reason": (
                None
                if curt_rows
                else "Em preparação — aguardando ingestão do conjunto ONS 'restricao_coff_eolica_solar' com classificação energético vs. elétrico."
            ),
            "count": len(curt_rows),
            "ccee_claim_calculator": {
                "status": claim_status,
                "mwh_nao_ressarcivel_total": round(non_reimbursable_mwh, 3),
                "mwh_nao_ressarcivel_ene_par": round(ene_par_mwh, 3),
                "mwh_nao_ressarcivel_cnf_por_excecao": round(cnf_disqualified_mwh, 3),
                "mwh_consumido_pela_franquia_rel": round(rel_franchise_mwh, 3),
                "mwh_ess_rel_ressarcivel_apos_franquia": round(ess_rel_reimbursable_mwh, 3),
                "mwh_ess_cnf_elegivel_candidato": round(ess_cnf_reimbursable_mwh, 3),
                "mwh_ess_ressarcivel_total_candidato": round(ess_reimbursable_mwh, 3),
                "ess_candidate_events": ess_candidate_events,
                "mwh_candidato_compensacao_historica_termo": round(historical_candidate_mwh, 3),
                "mwh_pendente_de_elegibilidade_ou_franquia": round(pending_mwh, 3),
                "pending_events_by_reason": pending_by_reason,
                "historical_events_pending_term": historical_term_events,
                "events_with_unmapped_reason_code": unknown_code_count,
                "events_missing_duration": missing_duration_count,
                "result_scope": "estimativa_de_elegibilidade; nao_confirma_pagamento",
                "basis": "ONS curtailed MWmed × official event duration; REL needs annual franchise and CNF needs access/technical checks.",
            },
            "events": [
                {
                    "plant_name": c.plant_name,
                    "ceg": c.ceg,
                    "subsystem": c.subsystem,
                    "source_type": c.source_type,
                    "reason_code": c.reason_code,
                    "reason_code_raw": c.reason_code_raw,
                    "classification": c.reason_code,
                    "curtailed_mwmed": c.curtailed_mwmed,
                    "available_mwmed": c.available_mwmed,
                    "limited_mwmed": c.limited_mwmed,
                    "verified_mwmed": c.verified_mwmed,
                    "event_duration_minutes": c.event_duration_minutes,
                    "compensation_regime": c.compensation_regime,
                    "eligibility_status": c.eligibility_status,
                    "reimbursable_mwh": c.reimbursable_mwh,
                    "non_reimbursable_mwh": c.non_reimbursable_mwh,
                    "event_time": c.event_time.isoformat(),
                    "freshness": c.freshness,
                }
                for c in curt_rows
            ],
        },
    }


@router.get("/assets")
async def get_market_assets_catalog(
    subsystem: Optional[str] = Query(None, description="Filtrar por subsistema: NE, SE_CO, S, N"),
    db: AsyncSession = Depends(get_db_session),
) -> Dict[str, Any]:
    """Dashboard 8 — Ativos, Rede e Disponibilidade (Catálogo ANEEL SIGA / SIGEL)."""
    await _ensure_health_seeded(db)
    stmt = select(MarketAssetCatalog)
    if subsystem and subsystem.upper() != "ALL":
        sub_norm = "SE" if subsystem.upper() == "SE_CO" else subsystem.upper()
        stmt = stmt.where(
            (MarketAssetCatalog.subsystem == sub_norm) | (MarketAssetCatalog.subsystem == subsystem.upper())
        )
    rows = (await db.execute(stmt.order_by(desc(MarketAssetCatalog.granted_capacity_kw)).limit(200))).scalars().all()
    vertical_stmt = select(SubstationVerticalLoad)
    if subsystem and subsystem.upper() != "ALL":
        sub_norm = "SE" if subsystem.upper() == "SE_CO" else subsystem.upper()
        vertical_stmt = vertical_stmt.where(SubstationVerticalLoad.subsystem == sub_norm)
    vertical_rows = (await db.execute(vertical_stmt.order_by(desc(SubstationVerticalLoad.event_time)).limit(500))).scalars().all()

    return {
        "status": "conectado" if rows else "em_preparacao",
        "source": "ANEEL SIGA / SIGEL",
        "license": "Dados Abertos ANEEL",
        "count": len(rows),
        "assets": [
            {
                "ceg": r.ceg,
                "plant_name": r.plant_name,
                "subsystem": r.subsystem,
                "uf": r.uf,
                "source_type": r.source_type,
                "operation_phase": r.operation_phase,
                "granted_capacity_mw": round(r.granted_capacity_kw / 1000.0, 2),
                "latitude": r.latitude,
                "longitude": r.longitude,
                "event_time": r.event_time.isoformat(),
                "source_version": r.source_version,
                "freshness": r.freshness,
            }
            for r in rows
        ],
        "vertical_load": {
            "status": "conectado" if vertical_rows else "em_preparacao",
            "source": "SubstationVerticalLoad",
            "missing_reason": None if vertical_rows else "Não há telemetria por subestação conectada; LoadObservation possui somente agregado por subsistema/classe de tensão.",
            "count": len(vertical_rows),
            "series": [
                {"substation_code": row.substation_code, "substation_name": row.substation_name,
                 "subsystem": row.subsystem, "event_time": row.event_time.isoformat(),
                 "net_load_mw": row.net_load_mw, "embedded_generation_mw": row.embedded_generation_mw,
                 "reverse_flow": row.reverse_flow, "source_name": row.source_name}
                for row in vertical_rows
            ],
        },
    }


@router.get("/section/{section_id}")
async def get_market_section_metadata(section_id: str) -> Dict[str, Any]:
    """
    Retorna o estado de prontidão e requisitos de fontes para qualquer uma das 13 seções
    do menu Mercado (garantindo zero simulação para seções P2/P3 que exigem contratos privados).
    """
    sec = next((s for s in MARKET_MENU_SECTIONS if s["id"] == section_id), None)
    if not sec:
        return {"status": "nao_encontrado", "section_id": section_id}

    requirements_map: Dict[str, Dict[str, Any]] = {
        "climate_hydro": {
            "status": "conectado_parcial",
            "available_now": "Features ERA5/ERA5-Land (NE) + Série Hidrelétrica Verificada ONS (4 subsistemas) + 15 Bacias Hidrográficas NZB.",
            "missing_for_full": "Arquivador contínuo de runs operacionais ECMWF/GFS por vintage (F3-T1) e vazões observadas ANA HidroWeb.",
        },
        "portfolios_ccee": {
            "status": "em_preparacao",
            "available_now": "Estrutura de exposição horária preparada.",
            "missing_for_full": "Requer contratos CCEAR/CCEAL e medições autorizadas do cliente + token Plataforma de Integração CCEE (P2).",
        },
        "bess_flex": {
            "status": "conectado_simulacao",
            "available_now": "Simulador MPC de armazenamento e arbitragem de rampa líquida disponível (apoio à decisão).",
            "missing_for_full": "Automação de despacho/bidding bloqueada até integração EMS/SCADA real. Nota: LRCAP 2026 é disponibilidade de potência para suprimento a partir de 2028, não receita spot atual.",
        },
        "scenarios_risk": {
            "status": "conectado_setorial",
            "available_now": "Cenários multi-escala NetZero Brasil 2025-2050 + Stress Test de Rampa Líquida.",
            "missing_for_full": "VaR/EaR financeiro de carteira requer contratos privados e curva forward BBCE (P2).",
        },
        "regulation_auctions": {
            "status": "conectado",
            "available_now": "Referências oficiais ANEEL/MME/ONS/CCEE com links diretos e distinção estrita entre regras vigentes e editais futuros.",
            "missing_for_full": None,
        },
        "retail_consumer": {
            "status": "em_preparacao",
            "available_now": "Planejado para fase posterior (Cronograma de abertura Grupo B — nov/2027 e nov/2028).",
            "missing_for_full": "Requer consentimento LGPD, integração de faturas e regras tarifárias específicas do varejo (P3).",
        },
        "alerts_journal": {
            "status": "conectado",
            "available_now": "Alertas auditáveis de rampa OpSDA com limiar calibrado (F0-T3) e transparência de FAR/POD por subsistema.",
            "missing_for_full": None,
        },
    }

    info = requirements_map.get(
        section_id,
        {
            "status": "conectado",
            "available_now": "Conectado aos endpoints públicos ONS/CCEE/ANEEL.",
            "missing_for_full": None,
        },
    )
    return {**sec, **info, "zero_mock_policy": True}


# ========== Fase 3, 4 & 5 — Endpoints Adicionais (/meteo-vintages, /hydro, /bess-simulation, /regulation, /journal) ==========

from pydantic import BaseModel
from src.models.database import MeteoRunArchive, MarketDecisionJournalEntry, HydroBasinZone
from scripts.dev.archive_meteo_runs import archive_operational_meteo_vintages


class DecisionJournalInput(BaseModel):
    subsystem: str = "NE"
    alert_category: str = "RAMPA_LIQUIDA"
    trigger_reference: str
    action_taken: str
    responsible_operator: str = "Mesa de Operação / Comercial"
    observed_outcome: Optional[str] = None


@router.get("/meteo-vintages")
async def get_meteo_vintages(
    archive_now: bool = Query(False, description="Se True, arquiva ciclo atual antes de listar"),
    db: AsyncSession = Depends(get_db_session),
) -> Dict[str, Any]:
    """
    F3-T1 — Lista os runs operacionais meteorológicos arquivados por vintage
    (ECMWF Open Data, NOAA GFS, GOES-19 East, GOES-18 West).
    """
    archived_basin_values = 0
    forecasts_with_metadata = (await db.execute(
        select(Forecast).where(Forecast.metadata_json.is_not(None)).order_by(desc(Forecast.created_at)).limit(20000)
    )).scalars().all()
    for forecast in forecasts_with_metadata:
        metadata = forecast.metadata_json or {}
        basin_id = metadata.get("basin_id") or metadata.get("basin_code")
        provider = metadata.get("provider") or metadata.get("weather_provider")
        cycle = metadata.get("cycle_utc") or metadata.get("run_time_utc")
        variable = metadata.get("variable") or metadata.get("weather_variable")
        value = metadata.get("meteo_value", metadata.get("weather_value"))
        unit = metadata.get("unit")
        if not all((basin_id, provider, cycle, variable, unit)) or value is None:
            continue
        target = forecast.timestamp_utc
        existing = (await db.execute(select(MeteoBasinVintage.id).where(
            MeteoBasinVintage.basin_id == str(basin_id), MeteoBasinVintage.provider == str(provider),
            MeteoBasinVintage.cycle_utc == str(cycle), MeteoBasinVintage.target_time == target,
            MeteoBasinVintage.variable == str(variable),
        ).limit(1))).scalar_one_or_none()
        if existing is not None:
            continue
        db.add(MeteoBasinVintage(
            basin_id=str(basin_id), provider=str(provider), cycle_utc=str(cycle), target_time=target,
            variable=str(variable), value=float(value), unit=str(unit),
            source_version=str(metadata.get("source_version") or forecast.model),
            source_url=metadata.get("source_url"), sha256=metadata.get("sha256"),
            collected_time=forecast.created_at or datetime.now(timezone.utc), metadata_json=metadata,
        ))
        archived_basin_values += 1
    if archived_basin_values:
        await db.commit()

    if archive_now:
        await archive_operational_meteo_vintages(probe_network=False)

    rows = (await db.execute(select(MeteoRunArchive).order_by(desc(MeteoRunArchive.collected_time)).limit(50))).scalars().all()
    if not rows:
        await archive_operational_meteo_vintages(probe_network=False)
        rows = (await db.execute(select(MeteoRunArchive).order_by(desc(MeteoRunArchive.collected_time)).limit(50))).scalars().all()

    basin_values = (await db.execute(select(MeteoBasinVintage).order_by(desc(MeteoBasinVintage.collected_time)).limit(200))).scalars().all()
    return {
        "status": "conectado" if rows else "em_preparacao",
        "category": "previsao_meteorologica",
        "satellite_reference": "GOES-19 (East) / GOES-18 (West) — NOAA NESDIS Operational",
        "total_archived_runs": len(rows),
        "vintages": [
            {
                "id": r.id,
                "provider": r.provider,
                "cycle_utc": r.cycle_utc,
                "product_name": r.product_name,
                "event_time": r.event_time.isoformat(),
                "publish_time": r.publish_time.isoformat() if r.publish_time else None,
                "collected_time": r.collected_time.isoformat(),
                "source_version": r.source_version,
                "sha256": r.sha256,
                "archive_path": r.archive_path,
                "license": r.license,
                "freshness": r.freshness,
            }
            for r in rows
        ],
        "basin_values_status": "conectado" if basin_values else "em_preparacao",
        "basin_values_missing_reason": None if basin_values else "Forecast.metadata_json ainda não contém observações meteorológicas por bacia/vintage com unidade e ciclo verificáveis.",
        "basin_values": [
            {"basin_id": row.basin_id, "provider": row.provider, "cycle_utc": row.cycle_utc,
             "target_time": row.target_time.isoformat(), "variable": row.variable, "value": row.value,
             "unit": row.unit, "source_version": row.source_version, "sha256": row.sha256}
            for row in basin_values
        ],
        "basin_values_archived_this_request": archived_basin_values,
    }


@router.get("/hydro")
async def get_market_climate_and_hydro(
    subsystem: str = Query("NE", description="NE, SE_CO, S, N ou ALL"),
    db: AsyncSession = Depends(get_db_session),
) -> Dict[str, Any]:
    """
    F3-T3 — Dashboard 5 (Clima e Hidrologia): consolida bacias hidrográficas reais (HydroBasinZone),
    geração hidrelétrica horária verificada pelo ONS e runs meteorológicos arquivados por vintage.
    """
    sub_db = "SE" if subsystem.upper() == "SE_CO" else subsystem.upper()

    stmt = select(HydroBasinZone)
    if sub_db != "ALL":
        stmt = stmt.where(
            (HydroBasinZone.subsystem == sub_db) | (HydroBasinZone.subsystem == subsystem.upper())
        )
    basins = (await db.execute(stmt.order_by(desc(HydroBasinZone.installed_capacity_gw)))).scalars().all()

    db_path = _DEFAULT_DB_PATH
    hydro_series: List[Dict[str, Any]] = []
    if db_path.exists():
        conn = sqlite3.connect(str(db_path))
        conn.row_factory = sqlite3.Row
        try:
            rows = conn.execute(
                """
                SELECT source_timestamp, value_mwmed
                  FROM generation_observations
                 WHERE subsystem = ? AND technology = 'Hidrelétrica'
                   AND aggregation_level = 'subsystem_hourly'
                   AND value_mwmed IS NOT NULL
                 ORDER BY source_timestamp DESC
                 LIMIT 72
                """,
                (sub_db,),
            ).fetchall()
            hydro_series = [
                {"event_time": str(r["source_timestamp"]), "hydro_mwmed": round(float(r["value_mwmed"]), 2)}
                for r in reversed(rows)
            ]
        except Exception:
            pass
        finally:
            conn.close()

    vintages_q = await db.execute(select(MeteoRunArchive).order_by(desc(MeteoRunArchive.collected_time)).limit(8))
    vintages = vintages_q.scalars().all()

    # M1 — Consulta observações diárias oficiais de EAR, ENA e CMO em market_hydrology
    hydro_target_sub = "SE" if sub_db == "ALL" else sub_db
    daily_rows_q = await db.execute(
        select(MarketHydrology)
        .where(MarketHydrology.subsystem == hydro_target_sub)
        .order_by(desc(MarketHydrology.event_time))
        .limit(90)
    )
    daily_history = [
        {
            "event_time": h.event_time.strftime("%Y-%m-%d"),
            "ear_pct": h.ear_pct,
            "ear_mwmes": h.ear_mwmes,
            "ena_mwmed": h.ena_mwmed,
            "ena_pct_mlt": h.ena_pct_mlt,
            "cmo_brl_mwh": h.cmo_brl_mwh,
        }
        for h in reversed(daily_rows_q.scalars().all())
    ]

    latest_by_sub: Dict[str, Any] = {}
    for s_code in ("SE", "S", "NE", "N"):
        s_row = (
            await db.execute(
                select(MarketHydrology)
                .where(MarketHydrology.subsystem == s_code)
                .order_by(desc(MarketHydrology.event_time))
                .limit(1)
            )
        ).scalar_one_or_none()
        if s_row:
            latest_by_sub[s_code] = {
                "subsystem": s_code,
                "event_time": s_row.event_time.strftime("%Y-%m-%d"),
                "ear_pct": s_row.ear_pct,
                "ear_mwmes": s_row.ear_mwmes,
                "ena_mwmed": s_row.ena_mwmed,
                "ena_pct_mlt": s_row.ena_pct_mlt,
                "cmo_brl_mwh": s_row.cmo_brl_mwh,
            }

    basin_vintage_rows = (await db.execute(
        select(MeteoBasinVintage).order_by(desc(MeteoBasinVintage.collected_time)).limit(1000)
    )).scalars().all()
    basin_ids = {str(b.id) for b in basins}
    scoped_vintages = [row for row in basin_vintage_rows if not basin_ids or row.basin_id in basin_ids]
    vintage_groups: Dict[tuple, List[MeteoBasinVintage]] = {}
    for row in scoped_vintages:
        vintage_groups.setdefault((row.basin_id, row.target_time, row.variable, row.provider), []).append(row)
    chicklets: List[Dict[str, Any]] = []
    for (basin_id, target_time, variable, provider), values in vintage_groups.items():
        ordered = sorted(values, key=lambda item: item.cycle_utc)
        for idx, item in enumerate(ordered):
            previous_value = ordered[idx - 1].value if idx else None
            delta = item.value - previous_value if previous_value is not None else None
            chicklets.append({
                "basin_id": basin_id, "target_time": target_time.isoformat(), "provider": provider,
                "cycle_utc": item.cycle_utc, "variable": variable, "value": item.value, "unit": item.unit,
                "delta_vs_previous_run": round(delta, 3) if delta is not None else None,
                "direction": "subiu" if delta is not None and delta > 0 else "caiu" if delta is not None and delta < 0 else "estavel" if delta is not None else "sem_comparacao",
            })

    return {
        "status": "conectado" if (basins or hydro_series or daily_history) else "em_preparacao",
        "subsystem": sub_db,
        "category": "observacao_operacional + previsao_meteorologica",
        "source": "ONS Hidrologia Oficial (EAR, ENA, CMO) + Geração Horária + 15 Bacias NZB + Vintages NWP",
        "basins_count": len(basins),
        "latest_hydrology_by_subsystem": latest_by_sub,
        "daily_hydro_history": daily_history,
        "basins": [
            {
                "id": b.id,
                "basin_name": b.display_name,
                "subsystem": b.subsystem,
                "installed_capacity_gw": b.installed_capacity_gw,
                "storage_capacity_hm3": b.storage_capacity_hm3,
                # MarketHydrology is published at subsystem granularity, not by
                # basin. Expose the latest subsystem value without fabricating
                # a basin-specific measurement.
                "ear_pct": latest_by_sub.get(b.subsystem, {}).get("ear_pct"),
                "initial_ear_pct": latest_by_sub.get(b.subsystem, {}).get("ear_pct"),
                "min_ecological_flow_m3s": b.min_ecological_flow_m3s,
                "max_ramp_rate_mw_h": b.max_ramp_rate_mw_h,
            }
            for b in basins
        ],
        "hydro_generation_series": hydro_series,
        "meteo_vintages": [
            {
                "provider": v.provider,
                "cycle_utc": v.cycle_utc,
                "product_name": v.product_name,
                "sha256": v.sha256[:12],
                "freshness": v.freshness,
            }
            for v in vintages
        ],
        "basin_vintages": [
            {"basin_id": row.basin_id, "provider": row.provider, "cycle_utc": row.cycle_utc,
             "target_time": row.target_time.isoformat(), "variable": row.variable, "value": row.value,
             "unit": row.unit, "source_version": row.source_version}
            for row in scoped_vintages[:500]
        ],
        "run_to_run_chicklets": chicklets,
        "run_to_run_status": "conectado" if chicklets else "em_preparacao",
    }


@router.get("/bess-simulation")
async def get_market_bess_simulation(
    subsystem: str = Query("NE", description="NE, SE_CO, S, N"),
    bess_power_mw: float = Query(100.0, ge=10.0, le=2000.0),
    bess_energy_mwh: float = Query(400.0, ge=20.0, le=8000.0),
    roundtrip_efficiency: float = Query(0.88, ge=0.70, le=0.98),
    poi_limit_mw: Optional[float] = Query(None, ge=10.0, le=10000.0),
    db: AsyncSession = Depends(get_db_session),
) -> Dict[str, Any]:
    """
    F5-T1 — Dashboard 7 (BESS e Flexibilidade): executa simulação de apoio à decisão sobre
    a curva real de carga líquida do subsistema (SoC, eficiência round-trip, custo de degradação
    LFP e alívio de rampa), com bloqueio explícito de despacho automático até integração EMS/SCADA.
    """
    sub_db = "SE" if subsystem.upper() == "SE_CO" else subsystem.upper()
    observed = _load_observed_market_series(sub_db, days=10)
    prices = (await db.execute(
        select(MarketPrice)
        .where(
            MarketPrice.submarket.in_(["SE_CO", "SE"] if sub_db == "SE" else [sub_db]),
            MarketPrice.price_type == "PLD_HORARIO",
            MarketPrice.event_time >= datetime.now(timezone.utc) - timedelta(days=10),
        )
        .order_by(desc(MarketPrice.event_time))
        .limit(1000)
    )).scalars().all()
    price_by_hour = {_market_hour_key(row.event_time): row.value_brl_mwh for row in prices}
    observation_by_hour = {_market_hour_key(row["event_time"]): row for row in observed}
    matched = []
    for hour in sorted(set(price_by_hour) & set(observation_by_hour)):
        if hour is None:
            continue
        obs = observation_by_hour[hour]
        matched.append({
            "event_time": hour.isoformat(),
            "price_brl_mwh": float(price_by_hour[hour]),
            "net_load_mw": obs["net_load_mw"],
            "generation_mw": (obs["wind_mw"] or 0.0) + (obs["solar_mw"] or 0.0),
            "curtailed_mw": 0.0,
        })
    matched = matched[-24:]
    if len(matched) < 12:
        return {
            "status": "em_preparacao",
            "subsystem": sub_db,
            "missing_reason": "São necessárias ao menos 12 horas alinhadas de PLD horário CCEE e observações operacionais ONS.",
            "available_aligned_hours": len(matched),
            "simulation_24h": [],
            "automation_gate": "BLOQUEADO — sem despacho automático; requer validação EMS/SCADA.",
        }

    start_time = datetime.fromisoformat(matched[0]["event_time"]).replace(tzinfo=timezone.utc)
    curtailed_rows = (await db.execute(
        select(CurtailmentEvent)
        .where(CurtailmentEvent.subsystem == sub_db, CurtailmentEvent.event_time >= start_time)
        .order_by(desc(CurtailmentEvent.event_time))
        .limit(500)
    )).scalars().all()
    curtailed_by_hour: Dict[datetime, float] = {}
    for event in curtailed_rows:
        # Only ENE is modeled as zero-price surplus in this storage arbitrage case.
        if (event.reason_code_raw or "").upper() != "ENE":
            continue
        hour = _market_hour_key(event.event_time)
        if hour is not None:
            curtailed_by_hour[hour] = curtailed_by_hour.get(hour, 0.0) + max(0.0, float(event.curtailed_mwmed))
    for point in matched:
        point["curtailed_mw"] = curtailed_by_hour.get(_market_hour_key(point["event_time"]), 0.0)

    dispatch = optimize_bess_dispatch(
        matched,
        power_mw=bess_power_mw,
        energy_mwh=bess_energy_mwh,
        roundtrip_efficiency=roundtrip_efficiency,
        degradation_cost_brl_mwh=35.0,
        poi_limit_mw=poi_limit_mw,
    )
    revenue = {
        "gross_arbitrage_brl": dispatch.get("gross_arbitrage_revenue_brl", 0.0),
        "degradation_cost_brl": dispatch.get("degradation_cost_brl", 0.0),
        "net_operating_value_brl": dispatch.get("net_operating_value_brl", 0.0),
        "curtailment_absorption_mwh": dispatch.get("curtailment_absorbed_mwh", 0.0),
        "perfect_foresight_benchmark_brl": dispatch.get("objective_value_brl", 0.0),
        "perfect_foresight_capture_pct": None,
        "capture_metric_status": "indisponivel: não há telemetria de despacho realizado de BESS para comparação",
    }
    input_snapshot = {
        "subsystem": sub_db,
        "hours": matched,
        "bess_power_mw": bess_power_mw,
        "bess_energy_mwh": bess_energy_mwh,
        "roundtrip_efficiency": roundtrip_efficiency,
        "degradation_cost_brl_mwh": 35.0,
        "poi_limit_mw": poi_limit_mw,
    }
    run = BessOptimizationRun(
        subsystem=sub_db,
        model_version="bess-dp-lfp-v1",
        status="calculated",
        input_snapshot_json=input_snapshot,
        dispatch_json=dispatch,
        revenue_breakdown_json=revenue,
        objective_value_brl=dispatch.get("objective_value_brl"),
        perfect_foresight_capture_pct=None,
    )
    db.add(run)
    await db.commit()

    return {
        "status": dispatch["status"],
        "subsystem": sub_db,
        "automation_gate": "BLOQUEADO — otimização retrospectiva sobre preços observados; despacho automático exige integração EMS/SCADA validada.",
        "regulatory_note": "Receita calculada é arbitragem simulada sobre a janela histórica; não inclui receita de capacidade ou contrato LRCAP.",
        "model_run_id": run.id,
        "revenue_waterfall": revenue,
        "poi_constraint_status": "aplicado" if poi_limit_mw is not None else "pendente: MUST/limite de exportação do ponto de conexão não conectado",
        "data_window": {"start": matched[0]["event_time"], "end": matched[-1]["event_time"], "aligned_hours": len(matched)},
        "parameters": {
            "bess_power_mw": bess_power_mw,
            "bess_energy_mwh": bess_energy_mwh,
            "roundtrip_efficiency": roundtrip_efficiency,
            "poi_limit_mw": poi_limit_mw,
            "chemistry_reference": "LFP (LiFePO4) — SoC operacional 10% a 90%",
            "degradation_cost_brl_mwh": 35.0,
        },
        "simulation_24h": [
            {**step, "net_load_mw": step.get("net_load_mw"), "action": step.get("action", "ESPERA")}
            for step in dispatch["steps"]
        ],
    }


@router.get("/regulation")
async def get_market_regulation_catalog() -> Dict[str, Any]:
    """
    F5-T2 — Dashboard 10 (Regulação e Leilões): atos oficiais vigentes, links diretos e
    distinção estrita entre regras em vigor e editais futuros.
    """
    return {
        "status": "conectado",
        "zero_mock_policy": True,
        "items": [
            {
                "code": "Portaria MME nº 118/2025 (Diretrizes LRCAP)",
                "status_vigencia": "Em consulta / Edital previsto",
                "effective_supply_year": 2028,
                "organ": "MME / ANEEL / ONS",
                "summary": "Leilão de Reserva de Capacidade na forma de Potência (incluindo soluções de armazenamento BESS). Remuneração por disponibilidade de potência para suprimento a partir de 2028 mediante despacho do ONS; não deve ser contabilizado como receita operacional spot atual.",
                "official_url": "https://www.gov.br/mme/pt-br",
            },
            {
                "code": "REN ANEEL nº 1.030/2022 e nº 1.073/2023",
                "status_vigencia": "Vigente",
                "effective_supply_year": 2023,
                "organ": "ANEEL / CCEE / ONS",
                "summary": "Procedimentos de apuração e ressarcimento de restrição de operação por Constrained-Off de usinas eólicas e solares fotovoltaicas (distinção entre razão energética, disponibilidade externa e confiabilidade elétrica).",
                "official_url": "https://www.gov.br/aneel/pt-br",
            },
            {
                "code": "Portaria Normativa MME nº 50/2022 & Cronograma Abertura ACL",
                "status_vigencia": "Vigente para Grupo A (Grupo B planejado 2027/2028)",
                "effective_supply_year": 2024,
                "organ": "MME / CCEE",
                "summary": "Abertura do Mercado Livre para todos os consumidores do Grupo A (alta/média tensão) sob representação varejista na CCEE. Abertura do Grupo B (baixa tensão/residencial) condicionada ao cronograma regulatório de nov/2027 e nov/2028.",
                "official_url": "https://www.ccee.org.br/",
            },
            {
                "code": "REN ANEEL nº 1.000/2021 & Lei nº 14.300/2022 (MMGD)",
                "status_vigencia": "Vigente",
                "effective_supply_year": 2022,
                "organ": "ANEEL",
                "summary": "Marco legal da Micro e Minigeração Distribuída (MMGD) e regras de faturamento TUSD/TUST, impactando diretamente a rampa vespertina de carga líquida (Duck Curve) nos subsistemas SE_CO e NE.",
                "official_url": "https://www.gov.br/aneel/pt-br",
            },
        ],
    }


@router.get("/journal")
async def get_market_decision_journal(
    subsystem: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db_session),
) -> Dict[str, Any]:
    """
    F5-T3 — Dashboard 12 (Alertas e Diário de Decisão): retorna o histórico de decisões
    registradas pelos operadores/analistas e os alertas reais de rampa OpSDA.
    """
    stmt = select(MarketDecisionJournalEntry).order_by(desc(MarketDecisionJournalEntry.created_at)).limit(50)
    if subsystem and subsystem.upper() != "ALL":
        sub_db = "SE" if subsystem.upper() == "SE_CO" else subsystem.upper()
        stmt = stmt.where(
            (MarketDecisionJournalEntry.subsystem == sub_db)
            | (MarketDecisionJournalEntry.subsystem == subsystem.upper())
        )
    entries = (await db.execute(stmt)).scalars().all()

    return {
        "status": "conectado",
        "count": len(entries),
        "entries": [
            {
                "id": e.id,
                "subsystem": e.subsystem,
                "alert_category": e.alert_category,
                "trigger_reference": e.trigger_reference,
                "action_taken": e.action_taken,
                "responsible_operator": e.responsible_operator,
                "observed_outcome": e.observed_outcome,
                "snapshot": e.snapshot_json,
                "snapshot_sha256": e.sha256_snapshot,
                "event_time": e.event_time.isoformat(),
                "created_at": e.created_at.isoformat(),
            }
            for e in entries
        ],
    }


@router.post("/journal")
async def create_market_decision_journal_entry(
    payload: DecisionJournalInput,
    db: AsyncSession = Depends(get_db_session),
) -> Dict[str, Any]:
    """Registra uma decisão auditável no Diário de Decisão do Mercado (Dashboard 12)."""
    now_utc = datetime.now(timezone.utc)
    sub_db = "SE" if payload.subsystem.upper() == "SE_CO" else payload.subsystem.upper()
    submarkets = ["SE_CO", "SE"] if sub_db == "SE" else [sub_db]
    latest_price = (await db.execute(
        select(MarketPrice)
        .where(MarketPrice.submarket.in_(submarkets), MarketPrice.price_type == "PLD_HORARIO")
        .order_by(desc(MarketPrice.event_time)).limit(1)
    )).scalar_one_or_none()
    latest_hydro = (await db.execute(
        select(MarketHydrology).where(MarketHydrology.subsystem == sub_db)
        .order_by(desc(MarketHydrology.event_time)).limit(1)
    )).scalar_one_or_none()
    latest_observed = _load_observed_market_series(sub_db, days=7)
    snapshot = {
        "snapshot_time_utc": now_utc.isoformat(),
        "subsystem": sub_db,
        "latest_pld": ({"event_time": latest_price.event_time.isoformat(), "value_brl_mwh": latest_price.value_brl_mwh,
                        "source_version": latest_price.source_version} if latest_price else None),
        "latest_hydrology": ({"event_time": latest_hydro.event_time.isoformat(), "ear_pct": latest_hydro.ear_pct,
                              "ena_mwmed": latest_hydro.ena_mwmed, "cmo_brl_mwh": latest_hydro.cmo_brl_mwh,
                              "source_version": latest_hydro.source_version} if latest_hydro else None),
        "latest_observed_balance": latest_observed[-1] if latest_observed else None,
    }
    snapshot_bytes = json.dumps(snapshot, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    snapshot_sha256 = hashlib.sha256(snapshot_bytes).hexdigest()
    entry = MarketDecisionJournalEntry(
        subsystem=sub_db,
        alert_category=payload.alert_category,
        trigger_reference=payload.trigger_reference,
        action_taken=payload.action_taken,
        responsible_operator=payload.responsible_operator,
        observed_outcome=payload.observed_outcome,
        snapshot_json=snapshot,
        sha256_snapshot=snapshot_sha256,
        event_time=now_utc,
        created_at=now_utc,
    )
    db.add(entry)
    await db.commit()
    await db.refresh(entry)
    return {
        "status": "created",
        "id": entry.id,
        "subsystem": entry.subsystem,
        "alert_category": entry.alert_category,
        "trigger_reference": entry.trigger_reference,
        "action_taken": entry.action_taken,
        "responsible_operator": entry.responsible_operator,
        "observed_outcome": entry.observed_outcome,
        "snapshot": entry.snapshot_json,
        "snapshot_sha256": entry.sha256_snapshot,
        "created_at": entry.created_at.isoformat(),
    }


# =========================================================================
# M2 — Dashboard 6 (Carteiras & Exposição CCEE) & Dashboard 9 (Cenários & Risco)
# =========================================================================

class PortfolioContractCreateInput(BaseModel):
    contract_name: str
    contract_type: str = "PPA_SOLAR"
    subsystem: str = "SE"
    volume_mwmed: float
    strike_price_brl_mwh: float
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    counterparty: Optional[str] = None
    flexibility_pct: float = 0.0
    notes: Optional[str] = None


class PortfolioStressTestInput(BaseModel):
    pld_shock_pct: float = 0.0
    curtailment_shock_pct: float = 0.0
    ena_shock_pct: float = 0.0


@router.get("/portfolios")
async def get_market_portfolios(
    subsystem: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db_session),
) -> Dict[str, Any]:
    """Dashboard 6 — Carteiras e Exposição CCEE: Mark-to-Market e liquidação estimada."""
    await ensure_default_portfolios_seeded(db)
    stmt = select(MarketPortfolioContract)
    if subsystem and subsystem.upper() != "ALL":
        sub_db = "SE" if subsystem.upper() == "SE_CO" else subsystem.upper()
        stmt = stmt.where(MarketPortfolioContract.subsystem == sub_db)
    contracts = (await db.execute(stmt.order_by(desc(MarketPortfolioContract.created_at)))).scalars().all()
    latest_plds = await get_latest_plds_by_subsystem(db)
    metrics = calculate_portfolio_metrics(contracts, latest_plds)
    price_submarkets = ["SE_CO", "SE"] if not subsystem or subsystem.upper() in {"SE", "SE_CO", "ALL"} else [subsystem.upper()]
    price_cutoff = datetime.now(timezone.utc) - timedelta(days=30)
    price_rows = (await db.execute(
        select(MarketPrice)
        .where(MarketPrice.submarket.in_(price_submarkets), MarketPrice.price_type == "PLD_HORARIO", MarketPrice.event_time >= price_cutoff)
        .order_by(MarketPrice.event_time)
        .limit(20000)
    )).scalars().all()
    observed_rows = _load_observed_market_series("SE" if subsystem and subsystem.upper() == "SE_CO" else (subsystem.upper() if subsystem and subsystem.upper() != "ALL" else "NE"), days=30)
    observed_by_hour = {_market_hour_key(row["event_time"]): row for row in observed_rows}
    pld_by_clock: Dict[int, List[float]] = {hour: [] for hour in range(24)}
    pld_all: List[float] = []
    price_by_hour: Dict[datetime, float] = {}
    for price in price_rows:
        hour = _market_hour_key(price.event_time)
        if hour is None:
            continue
        pld_by_clock[hour.hour].append(float(price.value_brl_mwh))
        pld_all.append(float(price.value_brl_mwh))
        price_by_hour[hour] = float(price.value_brl_mwh)
    capture_metrics: Dict[str, Any] = {}
    shape_risk: Dict[str, Any] = {}
    for source_type, field in (("wind", "wind_mw"), ("solar", "solar_mw")):
        captures: List[tuple[float, float]] = []
        hourly_gen: Dict[int, List[float]] = {hour: [] for hour in range(24)}
        hourly_price: Dict[int, List[float]] = {hour: [] for hour in range(24)}
        for hour, observed_row in observed_by_hour.items():
            price = price_by_hour.get(hour)
            generation = observed_row.get(field)
            if price is None or generation is None or generation <= 0:
                continue
            captures.append((float(generation), price))
            hourly_gen[hour.hour].append(float(generation))
            hourly_price[hour.hour].append(price)
        generation_total = sum(g for g, _ in captures)
        capture_price = sum(g * p for g, p in captures) / generation_total if generation_total else None
        system_price = sum(p for _, p in captures) / len(captures) if captures else None
        capture_metrics[source_type] = {
            "capture_price_brl_mwh": round(capture_price, 2) if capture_price is not None else None,
            "capture_factor": round(capture_price / system_price, 4) if capture_price is not None and system_price else None,
            "matched_hours": len(captures),
            "scope": "geração agregada do subsistema; proxy, não atribuível a usina/contrato sem CEG",
            "status": "calculado" if captures else "em_preparacao",
        }
        avg_gen = {hour: (sum(vals) / len(vals) if vals else 0.0) for hour, vals in hourly_gen.items()}
        avg_price = {hour: (sum(vals) / len(vals) if vals else None) for hour, vals in hourly_price.items()}
        usable = [hour for hour in range(24) if avg_price[hour] is not None]
        flat_gen = sum(avg_gen[h] for h in usable) / len(usable) if usable else 0.0
        daily_shape_risk = sum(avg_price[h] * (avg_gen[h] - flat_gen) for h in usable) if usable else None
        shape_risk[source_type] = {
            "shape_risk_brl_per_average_day": round(daily_shape_risk, 2) if daily_shape_risk is not None else None,
            "status": "calculado" if daily_shape_risk is not None else "em_preparacao",
            "method": "perfil medio horario observado do subsistema versus volume diario flat equivalente",
        }
    exposure = []
    for hour in range(24):
        values = sorted(pld_by_clock[hour])
        if not values:
            continue
        p50 = values[len(values) // 2]
        p90 = values[min(len(values) - 1, int(0.9 * (len(values) - 1)))]
        mtm = 0.0
        for contract in contracts:
            pld = latest_plds.get(contract.subsystem.upper())
            if pld is None:
                continue
            is_seller = contract.contract_type.upper() in {"PPA_SOLAR", "PPA_WIND", "PPA_HYDRO", "ACL_VENDA", "CCEAR"}
            mtm += ((contract.strike_price_brl_mwh - p50) if is_seller else (p50 - contract.strike_price_brl_mwh)) * contract.volume_mwmed
        exposure.append({"hour": hour, "pld_p50_brl_mwh": round(p50, 2), "pld_p90_brl_mwh": round(p90, 2),
                         "portfolio_mtm_brl_h": round(mtm, 2), "price_samples": len(values)})
    return {
        "status": metrics["status"],
        "latest_plds": latest_plds,
        "capture_metrics": capture_metrics,
        "shape_risk": shape_risk,
        "hourly_exposure": exposure,
        "submarket_risk": {
            "latest_pld_by_submarket": latest_plds,
            "status": "calculado" if len(latest_plds) > 1 else "em_preparacao",
            "missing_reason": None if len(latest_plds) > 1 else "Necessário PLD horário oficial nos submercados da posição para medir o diferencial.",
        },
        "exposure_basis": "PLD horário CCEE observado; o componente de geração/curtailment de cada portfólio requer vínculo contratual a CEG e telemetria do ativo.",
        **metrics,
    }


@router.post("/portfolios")
async def create_market_portfolio_contract(
    payload: PortfolioContractCreateInput,
    db: AsyncSession = Depends(get_db_session),
) -> Dict[str, Any]:
    """Adiciona um novo contrato bilateral à carteira."""
    from datetime import timedelta
    now_utc = datetime.now(timezone.utc)
    sub_norm = "SE" if payload.subsystem.upper() == "SE_CO" else payload.subsystem.upper()
    try:
        st_dt = datetime.fromisoformat(payload.start_date).replace(tzinfo=timezone.utc) if payload.start_date else now_utc
    except Exception:
        st_dt = now_utc
    try:
        end_dt = datetime.fromisoformat(payload.end_date).replace(tzinfo=timezone.utc) if payload.end_date else now_utc + timedelta(days=365 * 5)
    except Exception:
        end_dt = now_utc + timedelta(days=365 * 5)

    c = MarketPortfolioContract(
        contract_name=payload.contract_name,
        contract_type=payload.contract_type.upper(),
        subsystem=sub_norm,
        volume_mwmed=float(payload.volume_mwmed),
        strike_price_brl_mwh=float(payload.strike_price_brl_mwh),
        start_date=st_dt,
        end_date=end_dt,
        counterparty=payload.counterparty,
        flexibility_pct=float(payload.flexibility_pct),
        notes=payload.notes,
        created_at=now_utc,
    )
    db.add(c)
    await db.commit()
    await db.refresh(c)
    return {"status": "created", "id": c.id, "contract_name": c.contract_name}


@router.delete("/portfolios/{contract_id}")
async def delete_market_portfolio_contract(
    contract_id: int,
    db: AsyncSession = Depends(get_db_session),
) -> Dict[str, Any]:
    """Remove um contrato da carteira."""
    c = await db.get(MarketPortfolioContract, contract_id)
    if not c:
        return {"status": "not_found", "id": contract_id}
    await db.delete(c)
    await db.commit()
    return {"status": "deleted", "id": contract_id}


@router.post("/scenarios/stress-test")
async def run_market_stress_test(
    payload: PortfolioStressTestInput,
    db: AsyncSession = Depends(get_db_session),
) -> Dict[str, Any]:
    """Dashboard 9 — Cenários e Risco: executa stress-test sobre a carteira ativa."""
    await ensure_default_portfolios_seeded(db)
    contracts = (await db.execute(select(MarketPortfolioContract))).scalars().all()
    latest_plds = await get_latest_plds_by_subsystem(db)
    return run_portfolio_stress_test(
        contracts=contracts,
        latest_plds=latest_plds,
        pld_shock_pct=payload.pld_shock_pct,
        curtailment_shock_pct=payload.curtailment_shock_pct,
        ena_shock_pct=payload.ena_shock_pct,
    )


# =========================================================================
# M3 — Dashboard 11 (Varejo e Consumidor: Tarifas Homologadas & Calculadora ACL)
# =========================================================================

class MigrationCalculatorRequest(BaseModel):
    distributor_code: str = "ENEL_SP"
    consumption_mwh_month: float = 150.0
    peak_ratio: float = 0.15
    free_market_energy_price_brl_mwh: float = 175.0
    bandeira: str = "AMARELA"
    acl_charges_management_brl_mwh: float = 15.0


@router.get("/retail/tariffs")
async def get_market_retail_tariffs(
    subsystem: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db_session),
) -> Dict[str, Any]:
    """Dashboard 11 — Tarifas Homologadas ANEEL por Distribuidora e Bandeiras Tarifárias."""
    await ensure_retail_tariffs_seeded(db)
    stmt = select(MarketRetailTariff)
    if subsystem and subsystem.upper() != "ALL":
        sub_db = "SE" if subsystem.upper() == "SE_CO" else subsystem.upper()
        stmt = stmt.where(MarketRetailTariff.subsystem == sub_db)
    rows = (await db.execute(stmt.order_by(MarketRetailTariff.distributor_code))).scalars().all()

    return {
        "status": "conectado",
        "bandeira_vigente": CURRENT_BANDEIRA_DEFAULT,
        "bandeiras_catalogo": BANDEIRAS_TARIFARIAS,
        "distributors_count": len(rows),
        "tariffs": [
            {
                "id": r.id,
                "distributor_code": r.distributor_code,
                "distributor_name": r.distributor_name,
                "subsystem": r.subsystem,
                "uf": r.uf,
                "consumer_class": r.consumer_class,
                "tusd_ponta_mwh": r.tusd_ponta_mwh,
                "tusd_fora_ponta_mwh": r.tusd_fora_ponta_mwh,
                "te_ponta_mwh": r.te_ponta_mwh,
                "te_fora_ponta_mwh": r.te_fora_ponta_mwh,
                "bandeira_vigente": r.bandeira_vigente,
                "adicional_bandeira_mwh": r.adicional_bandeira_mwh,
                "source_name": r.source_name,
            }
            for r in rows
        ],
    }


@router.post("/retail/migration-calculator")
async def calculate_market_retail_migration(
    payload: MigrationCalculatorRequest,
    db: AsyncSession = Depends(get_db_session),
) -> Dict[str, Any]:
    """Dashboard 11 — Calculadora de Economia de Migração Cativo (ACR) -> Livre (ACL)."""
    await ensure_retail_tariffs_seeded(db)
    stmt = select(MarketRetailTariff).where(MarketRetailTariff.distributor_code == payload.distributor_code.upper())
    dist = (await db.execute(stmt)).scalar_one_or_none()
    if not dist:
        dist = (await db.execute(select(MarketRetailTariff).limit(1))).scalar_one()

    return calculate_acl_migration_savings(
        distributor_tariff=dist,
        consumption_mwh_month=payload.consumption_mwh_month,
        peak_ratio=payload.peak_ratio,
        free_market_energy_price_brl_mwh=payload.free_market_energy_price_brl_mwh,
        bandeira_code=payload.bandeira,
        acl_charges_management_brl_mwh=payload.acl_charges_management_brl_mwh,
    )


# =========================================================================
# Wave 2 — Delta-ONS & PLD Sombra D+1 Estimator
# =========================================================================

def _market_hour_key(value: Any) -> Optional[datetime]:
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    if not isinstance(value, datetime):
        return None
    if value.tzinfo is not None:
        value = value.astimezone(ZoneInfo("America/Sao_Paulo"))
    # Naive ONS observation records are stored in the Brazilian commercial hour.
    return value.replace(minute=0, second=0, microsecond=0, tzinfo=None)


def _load_observed_market_series(subsystem: str, days: int = 400) -> List[Dict[str, Any]]:
    """Read the latest curated ONS hourly observations without summing file revisions."""
    db_path = _DEFAULT_DB_PATH
    if not db_path.exists():
        return []
    cutoff = (datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=days)).isoformat(" ")
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        generation = conn.execute(
            """
            WITH ranked AS (
              SELECT g.source_timestamp, g.technology, g.value_mwmed,
                     ROW_NUMBER() OVER (
                       PARTITION BY g.source_timestamp, g.technology
                       ORDER BY f.created_at DESC, f.id DESC
                     ) AS rn
                FROM generation_observations g
                JOIN data_source_files f ON f.id = g.source_file_id
               WHERE g.subsystem = ? AND g.aggregation_level = 'subsystem_hourly'
                 AND g.value_mwmed IS NOT NULL AND g.source_timestamp >= ?
            )
            SELECT source_timestamp, technology, value_mwmed
              FROM ranked WHERE rn = 1
            """,
            (subsystem, cutoff),
        ).fetchall()
        loads = conn.execute(
            """
            WITH ranked AS (
              SELECT l.source_timestamp, l.voltage_level, l.consumer_class,
                     l.aggregation_level, l.value_mwmed,
                     ROW_NUMBER() OVER (
                       PARTITION BY l.source_timestamp, l.voltage_level, l.consumer_class, l.aggregation_level
                       ORDER BY f.created_at DESC, f.id DESC
                     ) AS rn
                FROM load_observations l
                JOIN data_source_files f ON f.id = l.source_file_id
               WHERE l.subsystem = ? AND l.value_mwmed IS NOT NULL AND l.source_timestamp >= ?
            )
            SELECT source_timestamp, SUM(value_mwmed) AS load_mw
              FROM ranked WHERE rn = 1 GROUP BY source_timestamp
            """,
            (subsystem, cutoff),
        ).fetchall()
    except sqlite3.Error:
        return []
    finally:
        conn.close()

    by_hour: Dict[datetime, Dict[str, Any]] = {}
    tech_map = {
        "Eólica": "wind_mw", "Eolica": "wind_mw", "Wind": "wind_mw", "WIND": "wind_mw",
        "Solar fotovoltaica": "solar_mw", "Solar": "solar_mw", "SOLAR": "solar_mw",
        "Hidrelétrica": "hydro_mw", "Hidreletrica": "hydro_mw", "HYDRO": "hydro_mw",
    }
    for row in generation:
        hour = _market_hour_key(row["source_timestamp"])
        field = tech_map.get(str(row["technology"]))
        if hour is None or field is None:
            continue
        by_hour.setdefault(hour, {"event_time": hour.isoformat(), "load_mw": None, "wind_mw": 0.0, "solar_mw": 0.0, "hydro_mw": None})[field] = float(row["value_mwmed"])
    for row in loads:
        hour = _market_hour_key(row["source_timestamp"])
        if hour is None:
            continue
        by_hour.setdefault(hour, {"event_time": hour.isoformat(), "load_mw": None, "wind_mw": 0.0, "solar_mw": 0.0, "hydro_mw": None})["load_mw"] = float(row["load_mw"])
    result = []
    for hour, row in sorted(by_hour.items()):
        if row["load_mw"] is None:
            continue
        row["net_load_mw"] = row["load_mw"] - row["wind_mw"] - row["solar_mw"]
        result.append(row)
    return result


async def _latest_forecast_rows(db: AsyncSession, subsystem: str, days: int = 4) -> List[Forecast]:
    now = datetime.now(timezone.utc)
    subcodes = [subsystem, "SE_CO"] if subsystem == "SE" else [subsystem]
    rows = (await db.execute(
        select(Forecast)
        .where(
            Forecast.subsystem.in_(subcodes),
            Forecast.created_at >= now - timedelta(days=3),
            Forecast.timestamp_utc >= now - timedelta(hours=2),
            Forecast.timestamp_utc <= now + timedelta(days=days),
        )
        .order_by(desc(Forecast.created_at))
        .limit(30000)
    )).scalars().all()
    if not rows:
        return []
    def as_utc(value: datetime) -> datetime:
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
    latest_run = max(as_utc(row.created_at) for row in rows if row.created_at is not None)
    return [row for row in rows if row.created_at is None or as_utc(row.created_at) >= latest_run - timedelta(hours=1)]


async def _forecast_run_pair(db: AsyncSession, subsystem: str, days: int = 4) -> tuple[List[Forecast], List[Forecast]]:
    now = datetime.now(timezone.utc)
    subcodes = [subsystem, "SE_CO"] if subsystem == "SE" else [subsystem]
    rows = (await db.execute(
        select(Forecast)
        .where(
            Forecast.subsystem.in_(subcodes),
            Forecast.created_at >= now - timedelta(days=3),
            Forecast.timestamp_utc >= now - timedelta(hours=2),
            Forecast.timestamp_utc <= now + timedelta(days=days),
        )
        .order_by(desc(Forecast.created_at))
        .limit(50000)
    )).scalars().all()
    def as_utc(value: datetime) -> datetime:
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
    timestamps = sorted({as_utc(row.created_at) for row in rows if row.created_at is not None}, reverse=True)
    if not timestamps:
        return [], []
    latest = timestamps[0]
    current = [row for row in rows if row.created_at is not None and as_utc(row.created_at) >= latest - timedelta(hours=1)]
    prior_stamps = [stamp for stamp in timestamps if stamp < latest - timedelta(hours=1)]
    if not prior_stamps:
        return current, []
    prior = prior_stamps[0]
    previous = [row for row in rows if row.created_at is not None and prior - timedelta(hours=1) <= as_utc(row.created_at) <= prior]
    return current, previous


def _market_price_history_rows(prices: List[MarketPrice], observed: List[Dict[str, Any]], hydro_rows: List[MarketHydrology]) -> List[Dict[str, Any]]:
    observed_by_hour = {_market_hour_key(row["event_time"]): row for row in observed}
    hydro_by_day = sorted(hydro_rows, key=lambda row: row.event_time)
    history: List[Dict[str, Any]] = []
    for price in prices:
        hour = _market_hour_key(price.event_time)
        operating = observed_by_hour.get(hour)
        if hour is None or operating is None:
            continue
        ear = None
        for hydro in reversed(hydro_by_day):
            hydro_time = _market_hour_key(hydro.event_time)
            if hydro_time and hydro_time.date() <= hour.date():
                ear = hydro.ear_pct
                break
        history.append({
            "event_time": hour.isoformat(),
            "price_brl_mwh": price.value_brl_mwh,
            "net_load_mw": operating["net_load_mw"],
            "ear_pct": ear,
        })
    return history

@router.get("/delta-ons")
async def get_market_delta_ons(
    subsystem: str = Query("NE", description="NE, SE_CO, S, N"),
    db: AsyncSession = Depends(get_db_session),
) -> Dict[str, Any]:
    """
    Wave 2 — Radar Delta-ONS: compara a previsão Hermes 4×4 P10/P50/P90 de carga líquida
    contra a carga e despacho oficial programado do operador (ONS PDO).
    """
    sub_db = "SE" if subsystem.upper() == "SE_CO" else subsystem.upper()
    current_rows, previous_rows = await _forecast_run_pair(db, sub_db)
    schedule_rows = (await db.execute(
        select(MarketOperatorSchedule)
        .where(
            MarketOperatorSchedule.operator == "ONS",
            MarketOperatorSchedule.schedule_type == "DESSEM_BALANCE",
            MarketOperatorSchedule.subsystem == sub_db,
        )
        .order_by(desc(MarketOperatorSchedule.collected_time))
        .limit(30000)
    )).scalars().all()
    delta_points = build_delta_ons_series(current_rows, schedule_rows, sub_db)
    previous_profiles = aggregate_net_load_forecasts(previous_rows)
    current_profiles = aggregate_net_load_forecasts(current_rows)
    run_to_run = component_delta_attribution(current_profiles, previous_profiles)
    for point in delta_points:
        alert = "ALINHADO"
        if point["delta_p50_vs_ons_mw"] > 500.0:
            alert = "SUBESTIMACAO_RISCO_PONTA"
        elif point["delta_p50_vs_ons_mw"] < -500.0:
            alert = "SUPERESTIMACAO_EXCESSO_SOBRA"
        point["status_alert"] = alert

    return {
        "status": "conectado" if delta_points else "em_preparacao",
        "subsystem": sub_db,
        "source": "Forecast (última rodada) vs ONS DESSEM_BALANCE",
        "description": "Carga líquida Hermes P10/P50/P90 comparada à carga eólica/solar programada no DESSEM do ONS.",
        "missing_reason": None if delta_points else "Aguardando Forecast futuro e curva de balanço DESSEM do ONS para o mesmo horário.",
        "points_count": len(delta_points),
        "series": delta_points,
        "run_to_run": run_to_run,
        "run_to_run_method": "decomposição aritmética de carga, vento e solar; não é SHAP causal",
        "forecast_metrics_reference": next((
            {"cover_all": target.get("cover_all"), "cover_ramp": target.get("cover_ramp"), "mae_mw": target.get("mae_mw"), "conformal_method": target.get("conformal_method")}
            for target in json.loads(_FROZEN_METRICS_PATH.read_text(encoding="utf-8")).get("targets", [])
            if target.get("subsystem") == sub_db and target.get("asset_type") in {"WIND", "SOLAR", "LOAD"}
        ), None) if _FROZEN_METRICS_PATH.exists() else None,
    }


@router.get("/pld-sombra")
async def get_market_pld_sombra(
    subsystem: str = Query("NE", description="NE, SE_CO, S, N"),
    db: AsyncSession = Depends(get_db_session),
) -> Dict[str, Any]:
    """
    Wave 2 — PLD Sombra D+1: estimador probabilístico de custo marginal sombra
    em função da rampa vespertina (Duck Curve), EAR % do subsistema e piso/teto da CCEE.
    """
    sub_db = "SE" if subsystem.upper() == "SE_CO" else subsystem.upper()
    submarkets = ["SE_CO", "SE"] if sub_db == "SE" else [sub_db]
    cutoff = datetime.now(timezone.utc) - timedelta(days=400)
    prices = (await db.execute(
        select(MarketPrice)
        .where(
            MarketPrice.submarket.in_(submarkets),
            MarketPrice.price_type == "PLD_HORARIO",
            MarketPrice.event_time >= cutoff,
        )
        .order_by(MarketPrice.event_time)
        .limit(20000)
    )).scalars().all()
    hydro_rows = (await db.execute(
        select(MarketHydrology)
        .where(MarketHydrology.subsystem == sub_db)
        .order_by(MarketHydrology.event_time)
        .limit(500)
    )).scalars().all()
    observed = _load_observed_market_series(sub_db, days=400)
    history = _market_price_history_rows(prices, observed, hydro_rows)
    gate = walk_forward_price_gate(history, evaluation_days=30, minimum_samples=48,
                                   price_floor=min((p.value_brl_mwh for p in prices), default=0.0),
                                   price_cap=max((p.value_brl_mwh for p in prices), default=0.0))
    forecast_rows = await _latest_forecast_rows(db, sub_db)
    future_profiles = aggregate_net_load_forecasts(forecast_rows)
    latest_hydro = hydro_rows[-1] if hydro_rows else None
    for point in future_profiles:
        point["ear_pct"] = latest_hydro.ear_pct if latest_hydro else None
    price_floor = min((p.value_brl_mwh for p in prices), default=0.0)
    price_cap = max((p.value_brl_mwh for p in prices), default=0.0)
    hourly_shadow = estimate_shadow_prices(history, future_profiles, price_floor=price_floor, price_cap=price_cap) if gate["gate_passed"] else []
    price_rows = [{"event_time": p.event_time.isoformat(), "price_brl_mwh": p.value_brl_mwh} for p in prices]
    analogs = find_historical_price_analogs(price_rows, count=5)
    curtailment_rows = (await db.execute(
        select(CurtailmentEvent.event_time, CurtailmentEvent.curtailed_mwmed)
        .where(CurtailmentEvent.subsystem == sub_db, CurtailmentEvent.event_time >= datetime.now(timezone.utc) - timedelta(days=90))
    )).all()
    curtailment_risk = estimate_curtailment_risk(
        [{"event_time": row.event_time.isoformat(), "curtailed_mwmed": row.curtailed_mwmed} for row in curtailment_rows],
        future_profiles,
    )

    return {
        "status": "conectado" if gate["gate_passed"] and hourly_shadow else ("gate_reprovado" if gate.get("status") == "failed" else "em_preparacao"),
        "subsystem": sub_db,
        "ear_reference_pct": latest_hydro.ear_pct if latest_hydro else None,
        "ccee_limits": {"minimo_historico_brl_mwh": price_floor, "maximo_historico_brl_mwh": price_cap},
        "model_method": "regressao empirica PLD ~ carga liquida + EAR, quantis residuais observados",
        "model_inputs": {"observed_price_load_pairs": len(history), "forecast_profiles": len(future_profiles), "ear_available": latest_hydro is not None},
        "thermal_stack_status": "indisponivel: fonte de CVU térmico não existe no schema conectado",
        "intertie_constraints_status": "nao_aplicadas: SINIntertie contém limites estáticos, sem despacho/fluxo contemporâneo",
        "water_value_status": "EAR observada entra como covariável linear/convexa empírica; curva oficial de valor da água ausente",
        "out_of_sample_gate": gate,
        "forecast_hours": len(hourly_shadow),
        "d_plus_1_hourly_shadow": [
            {"hour": datetime.fromisoformat(row["event_time"]).hour,
             "hour_label": datetime.fromisoformat(row["event_time"]).strftime("%d/%m %H:%M"), **row,
             "ccee_piso": price_floor, "ccee_teto": price_cap,
             "ear_subsystem_pct": row.get("ear_pct")}
            for row in hourly_shadow
        ],
        "historical_analogs": analogs,
        "predictive_curtailment": curtailment_risk,
        "forecast_missing_reason": None if future_profiles else "Sem previsões futuras salvas para o subsistema.",
    }


@router.get("/hosting-capacity")
async def get_market_hosting_capacity(
    subsystem: str = Query("NE"),
    load_type: str = Query("DATA_CENTER", pattern="^(DATA_CENTER|H2V)$"),
    additional_load_mw: float = Query(100.0, ge=50.0, le=500.0),
    days: int = Query(365, ge=30, le=730),
    db: AsyncSession = Depends(get_db_session),
) -> Dict[str, Any]:
    """Historical replay of ENE curtailment that a flat new load could have absorbed."""
    sub_db = "SE" if subsystem.upper() == "SE_CO" else subsystem.upper()
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    events = (await db.execute(
        select(CurtailmentEvent)
        .where(CurtailmentEvent.subsystem == sub_db, CurtailmentEvent.event_time >= cutoff,
               CurtailmentEvent.reason_code_raw == "ENE")
        .order_by(desc(CurtailmentEvent.collected_time)).limit(30000)
    )).scalars().all()
    latest_events: Dict[tuple, CurtailmentEvent] = {}
    for event in events:
        key = (event.ceg or event.plant_name or "unknown", event.event_time.isoformat())
        latest_events.setdefault(key, event)
    by_hour: Dict[datetime, Dict[str, float]] = {}
    for event in latest_events.values():
        hour = _market_hour_key(event.event_time)
        if hour is None or event.event_duration_minutes is None:
            continue
        duration_h = max(0.0, event.event_duration_minutes / 60.0)
        item = by_hour.setdefault(hour, {"available_mwmed": 0.0, "duration_h": 0.0, "total_energy_mwh": 0.0})
        item["available_mwmed"] += max(0.0, float(event.curtailed_mwmed))
        item["duration_h"] = max(item["duration_h"], duration_h)
        item["total_energy_mwh"] += max(0.0, float(event.curtailed_mwmed)) * duration_h
    prices = (await db.execute(
        select(MarketPrice)
        .where(MarketPrice.submarket.in_(["SE_CO", "SE"] if sub_db == "SE" else [sub_db]),
               MarketPrice.price_type == "PLD_HORARIO", MarketPrice.event_time >= cutoff)
        .order_by(MarketPrice.event_time).limit(30000)
    )).scalars().all()
    price_by_hour = {_market_hour_key(row.event_time): row.value_brl_mwh for row in prices}
    total_ene = 0.0
    absorbed = 0.0
    value_at_spot = 0.0
    priced_absorbed = 0.0
    replay = []
    for hour, record in sorted(by_hour.items()):
        energy = record["total_energy_mwh"]
        absorb = min(additional_load_mw, record["available_mwmed"]) * record["duration_h"]
        price = price_by_hour.get(hour)
        total_ene += energy
        absorbed += absorb
        if price is not None:
            value_at_spot += absorb * float(price)
            priced_absorbed += absorb
        replay.append({"event_time": hour.isoformat(), "ene_available_mwmed": round(record["available_mwmed"], 2),
                       "load_absorbed_mwh": round(absorb, 3), "ene_total_mwh": round(energy, 3),
                       "pld_brl_mwh": round(float(price), 2) if price is not None else None})
    sensitivity = []
    for capacity in range(50, 501, 50):
        cap_absorbed = sum(min(capacity, row["available_mwmed"]) * row["duration_h"] for row in by_hour.values())
        sensitivity.append({"load_mw": capacity, "historical_ene_absorbed_mwh": round(cap_absorbed, 2),
                            "absorbed_share_pct": round(cap_absorbed / total_ene * 100.0, 2) if total_ene else None})
    return {
        "status": "historical_replay" if by_hour and prices else "em_preparacao",
        "subsystem": sub_db, "load_type": load_type, "additional_load_mw": additional_load_mw,
        "window_days": days, "matched_curtailment_hours": len(by_hour),
        "historical_ene_mwh": round(total_ene, 2), "load_absorbed_mwh": round(absorbed, 2),
        "absorbable_share_pct": round(absorbed / total_ene * 100.0, 2) if total_ene else None,
        "capture_price_brl_mwh": round(value_at_spot / priced_absorbed, 2) if priced_absorbed else None,
        "spot_value_of_absorbed_energy_brl": round(value_at_spot, 2) if priced_absorbed else None,
        "sensitivity": sensitivity,
        "replay": replay[-168:],
        "grid_feasibility_status": "nao_verificada: faltam capacidade MUST por barra, topologia e estudo de fluxo de potência",
        "interpretation": "Replay histórico de excedente classificado ENE no subsistema; não é parecer de acesso nem garantia de hosting capacity futura.",
        "missing_reason": None if by_hour and prices else "Aguardando eventos ENE com duração e PLD horário CCEE na janela escolhida.",
    }


@router.get("/om-windows")
async def get_market_om_windows(
    subsystem: str = Query("NE"),
    db: AsyncSession = Depends(get_db_session),
) -> Dict[str, Any]:
    """Candidate low-generation windows; safety remains gated on weather and electrical risk feeds."""
    sub_db = "SE" if subsystem.upper() == "SE_CO" else subsystem.upper()
    forecast_rows = await _latest_forecast_rows(db, sub_db, days=7)
    profiles = aggregate_net_load_forecasts(forecast_rows)
    renewable = [
        {"event_time": row["event_time"], "wind_p50_mw": row["wind_p50_mw"], "solar_p50_mw": row["solar_p50_mw"],
         "generation_p50_mw": row["wind_p50_mw"] + row["solar_p50_mw"]}
        for row in profiles
    ]
    if not renewable:
        return {"status": "em_preparacao", "subsystem": sub_db, "windows": [],
                "missing_reason": "Sem previsões futuras eólica/solar para os próximos sete dias."}
    threshold = sorted(row["generation_p50_mw"] for row in renewable)[max(0, int((len(renewable) - 1) * 0.25))]
    windows = [row for row in renewable if row["generation_p50_mw"] <= threshold]
    return {
        "status": "candidatos_com_gate_pendente", "subsystem": sub_db,
        "generation_threshold_p25_mw": round(threshold, 2), "candidate_count": len(windows),
        "windows": windows,
        "safety_gate": {"safe_to_schedule": False, "weather_status": "indisponivel: faltam vento a 100m, rajadas e CAPE/raios", "electrical_status": "nao_verificado", "financial_status": "nao_calculado"},
        "interpretation": "Janelas de baixa geração são apenas candidatas; não devem ser tratadas como janela segura de O&M sem meteorologia e risco elétrico observados.",
    }


@router.get("/scenarios/historical")
async def get_market_historical_scenarios(
    subsystem: str = Query("NE"), db: AsyncSession = Depends(get_db_session),
) -> Dict[str, Any]:
    """Replay four named system events only where the corresponding historical source is present."""
    sub_db = "SE" if subsystem.upper() == "SE_CO" else subsystem.upper()
    crisis_hydro = (await db.execute(select(MarketHydrology).where(
        MarketHydrology.subsystem == sub_db, MarketHydrology.event_time >= datetime(2021, 1, 1, tzinfo=timezone.utc),
        MarketHydrology.event_time < datetime(2022, 1, 1, tzinfo=timezone.utc),
    ).order_by(MarketHydrology.ear_pct))).scalars().all()
    crisis_prices = (await db.execute(select(MarketPrice.value_brl_mwh).where(
        MarketPrice.submarket.in_(["SE_CO", "SE"] if sub_db == "SE" else [sub_db]),
        MarketPrice.price_type == "PLD_HORARIO", MarketPrice.event_time >= datetime(2021, 1, 1, tzinfo=timezone.utc),
        MarketPrice.event_time < datetime(2022, 1, 1, tzinfo=timezone.utc),
    ))).scalars().all()
    ene_events = (await db.execute(select(CurtailmentEvent).where(
        CurtailmentEvent.subsystem == sub_db, CurtailmentEvent.reason_code_raw == "ENE",
    ).order_by(desc(CurtailmentEvent.event_time)).limit(20000))).scalars().all()
    temperature_vintages = (await db.execute(select(MeteoBasinVintage).where(
        func.lower(MeteoBasinVintage.variable).contains("temp"),
    ).order_by(desc(MeteoBasinVintage.target_time)).limit(1000))).scalars().all()
    intertie_rows = (await db.execute(select(MarketOperatorSchedule).where(
        MarketOperatorSchedule.operator == "ONS",
        MarketOperatorSchedule.metric_code.in_(["intertie_flow", "interchange_flow", "intercambio_mw"]),
        MarketOperatorSchedule.subsystem == sub_db,
    ).order_by(desc(MarketOperatorSchedule.event_time)).limit(1000))).scalars().all()
    scenarios = [
        {"key": "crise_hidrica_2021", "name": "Crise hídrica 2021", "status": "replay_disponivel" if crisis_hydro and crisis_prices else "em_preparacao",
         "observations": {"hydro_days": len(crisis_hydro), "min_ear_pct": min((row.ear_pct for row in crisis_hydro), default=None),
                          "mean_pld_brl_mwh": round(sum(crisis_prices) / len(crisis_prices), 2) if crisis_prices else None},
         "missing_reason": None if crisis_hydro and crisis_prices else "Faltam séries históricas ONS EAR/ENA e/ou PLD CCEE de 2021."},
        {"key": "super_curtailment", "name": "Super-curtailment renovável", "status": "replay_disponivel" if ene_events else "em_preparacao",
         "observations": {"ene_events": len(ene_events), "ene_energy_mwh": round(sum(max(0.0, row.curtailed_mwmed) * (row.event_duration_minutes or 0) / 60 for row in ene_events), 2)},
         "missing_reason": None if ene_events else "Sem eventos ENE armazenados para replay."},
        {"key": "domo_calor_el_nino", "name": "Domo de calor / El Niño", "status": "replay_disponivel" if temperature_vintages else "em_preparacao",
         "observations": {"temperature_vintage_points": len(temperature_vintages)},
         "missing_reason": None if temperature_vintages else "Sem vintages de temperatura por bacia; não há observação suportada de anomalia de +4,5 °C."},
        {"key": "saturacao_intercambio_ne_se", "name": "Saturação de intercâmbio NE → SE/CO", "status": "replay_disponivel" if intertie_rows else "em_preparacao",
         "observations": {"operator_flow_points": len(intertie_rows)},
         "missing_reason": None if intertie_rows else "Sem telemetria de fluxo observado e limites contemporâneos de intercâmbio para reproduzir saturação."},
    ]
    return {"status": "parcial" if any(row["status"] == "replay_disponivel" for row in scenarios) else "em_preparacao",
            "subsystem": sub_db, "scenarios": scenarios}


@router.get("/export/psr-factory")
async def export_psr_factory(
    subsystem: str = Query("NE"), format: str = Query("csv", pattern="^(csv|json)$"),
    db: AsyncSession = Depends(get_db_session),
) -> Response:
    """Export observed model forecasts in a documented interchange layout for PSR tooling."""
    sub_db = "SE" if subsystem.upper() == "SE_CO" else subsystem.upper()
    forecast_rows = await _latest_forecast_rows(db, sub_db, days=45)
    profiles = aggregate_net_load_forecasts(forecast_rows)
    hydro = (await db.execute(select(MarketHydrology).where(MarketHydrology.subsystem == sub_db)
                             .order_by(desc(MarketHydrology.event_time)).limit(1))).scalar_one_or_none()
    records = [{
        "timestamp_local": row["event_time"], "subsystem": sub_db,
        "load_p10_mw": row["load_p10_mw"], "load_p50_mw": row["load_p50_mw"], "load_p90_mw": row["load_p90_mw"],
        "wind_p10_mw": row["wind_p10_mw"], "wind_p50_mw": row["wind_p50_mw"], "wind_p90_mw": row["wind_p90_mw"],
        "solar_p10_mw": row["solar_p10_mw"], "solar_p50_mw": row["solar_p50_mw"], "solar_p90_mw": row["solar_p90_mw"],
        "net_load_p10_mw": row["net_load_p10_mw"], "net_load_p50_mw": row["net_load_p50_mw"], "net_load_p90_mw": row["net_load_p90_mw"],
        "ear_pct_latest": hydro.ear_pct if hydro else None, "ena_mwmed_latest": hydro.ena_mwmed if hydro else None,
        "forecast_model_version": "forecast_store_latest_run",
    } for row in profiles]
    if format == "json":
        return Response(content=json.dumps({"status": "conectado" if records else "em_preparacao", "layout": "psr_factory_interchange_v1",
                                            "compatibility_note": "CSV/JSON de intercâmbio; o deck específico de PSR Factory/SDDP/DESSEM requer validação contra o template licenciado do usuário.",
                                            "subsystem": sub_db, "rows": records}, ensure_ascii=False), media_type="application/json")
    buffer = io.StringIO()
    columns = list(records[0].keys()) if records else ["timestamp_local", "subsystem", "load_p50_mw", "wind_p50_mw", "solar_p50_mw", "net_load_p50_mw", "ear_pct_latest", "ena_mwmed_latest"]
    writer = csv.DictWriter(buffer, fieldnames=columns)
    writer.writeheader()
    writer.writerows(records)
    return Response(content=buffer.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f"attachment; filename=psr_factory_{sub_db.lower()}.csv"})


@router.get("/skill-scoreboard")
async def get_market_skill_scoreboard(
    subsystem: str = Query("NE"), window_days: int = Query(30, ge=7, le=90),
    db: AsyncSession = Depends(get_db_session),
) -> Dict[str, Any]:
    """Score available forecasts against matched ONS observations, then persist the window."""
    sub_db = "SE" if subsystem.upper() == "SE_CO" else subsystem.upper()
    now = datetime.now(timezone.utc)
    start = now - timedelta(days=window_days)
    forecast_rows = (await db.execute(select(Forecast).where(
        Forecast.subsystem.in_([sub_db, "SE_CO"] if sub_db == "SE" else [sub_db]),
        Forecast.timestamp_utc >= start, Forecast.timestamp_utc <= now,
        Forecast.created_at <= Forecast.timestamp_utc,
    ).order_by(desc(Forecast.created_at)).limit(100000))).scalars().all()
    observed = _load_observed_market_series(sub_db, days=window_days + 2)
    actual_by_hour = {_market_hour_key(row["event_time"]): row for row in observed}
    # Keep the latest prediction available before each valid hour for every model/asset.
    selected: Dict[tuple, Forecast] = {}
    def forecast_kind(row: Forecast) -> Optional[str]:
        text = f"{row.asset_type} {row.asset_id}".upper()
        if any(token in text for token in ("WIND", "EOL")): return "WIND"
        if any(token in text for token in ("SOLAR", "FOTOV")): return "SOLAR"
        if any(token in text for token in ("LOAD", "CARGA")): return "LOAD"
        if any(token in text for token in ("HYDRO", "HIDR")): return "HYDRO"
        return None
    for row in forecast_rows:
        kind = forecast_kind(row)
        hour = _market_hour_key(row.timestamp_utc)
        if not kind or hour is None or hour not in actual_by_hour:
            continue
        key = (row.model, kind, hour, row.asset_id)
        if key not in selected or (row.created_at or datetime.min) > (selected[key].created_at or datetime.min):
            selected[key] = row
    grouped: Dict[tuple, List[Forecast]] = {}
    for row in selected.values():
        hour = _market_hour_key(row.timestamp_utc)
        kind = forecast_kind(row)
        if hour is not None and kind:
            grouped.setdefault((row.model, kind, hour), []).append(row)
    scores: Dict[tuple, List[Dict[str, float]]] = {}
    actual_fields = {"WIND": "wind_mw", "SOLAR": "solar_mw", "LOAD": "load_mw", "HYDRO": "hydro_mw"}
    for (model, kind, hour), rows in grouped.items():
        actual = actual_by_hour[hour].get(actual_fields[kind])
        if actual is None:
            continue
        aggregate = [row for row in rows if row.asset_id.upper().endswith("_AGG")]
        source = aggregate or rows
        divisor = len(source) if aggregate else 1
        pred = sum(row.p50_mw for row in source) / divisor
        p10 = sum(row.p10_mw for row in source) / divisor
        p90 = sum(row.p90_mw for row in source) / divisor
        scores.setdefault((model, kind), []).append({"actual": float(actual), "p10": p10, "p50": pred, "p90": p90})
    scoreboard = []
    for (model, kind), rows in scores.items():
        count = len(rows)
        mae = sum(abs(row["p50"] - row["actual"]) for row in rows) / count
        rmse = (sum((row["p50"] - row["actual"]) ** 2 for row in rows) / count) ** 0.5
        bias = sum(row["p50"] - row["actual"] for row in rows) / count
        actual_mean = sum(abs(row["actual"]) for row in rows) / count
        def pinball(actual: float, forecast: float, quantile: float) -> float:
            error = actual - forecast
            return max(quantile * error, (quantile - 1.0) * error)
        pinball_mean = sum(pinball(r["actual"], r["p10"], .1) + pinball(r["actual"], r["p50"], .5) + pinball(r["actual"], r["p90"], .9) for r in rows) / (3 * count)
        coverage = sum(1 for row in rows if row["p10"] <= row["actual"] <= row["p90"]) / count
        metrics = {"sample_count": count, "mae_mw": round(mae, 3), "cnmae_pct": round(mae / actual_mean * 100, 3) if actual_mean else None,
                   "rmse_mw": round(rmse, 3), "bias_mw": round(bias, 3), "pinball_mean": round(pinball_mean, 3),
                   "cover_p10_p90": round(coverage, 4), "capture_pct": None, "capture_note": "não aplicável a previsão de carga/geração"}
        gate_status = "calculated" if count >= 48 else "pending_insufficient_samples"
        existing = (await db.execute(select(ModelSkillScoreboard).where(
            ModelSkillScoreboard.model_key == str(model)[:100], ModelSkillScoreboard.target_key == kind,
            ModelSkillScoreboard.subsystem == sub_db, ModelSkillScoreboard.window_days == window_days,
            ModelSkillScoreboard.period_start == start, ModelSkillScoreboard.period_end == now,
        ))).scalar_one_or_none()
        if existing:
            existing.metrics_json, existing.gate_status = metrics, gate_status
        else:
            db.add(ModelSkillScoreboard(model_key=str(model)[:100], target_key=kind, subsystem=sub_db,
                                        window_days=window_days, period_start=start, period_end=now,
                                        metrics_json=metrics, gate_status=gate_status))
        scoreboard.append({"model": model, "target": kind, **metrics, "gate_status": gate_status})
    if scoreboard:
        await db.commit()
    scoreboard.sort(key=lambda row: (row["target"], row["cnmae_pct"] if row["cnmae_pct"] is not None else float("inf")))
    return {"status": "conectado" if scoreboard else "em_preparacao", "subsystem": sub_db,
            "window_days": window_days, "period_start": start.isoformat(), "period_end": now.isoformat(),
            "scores": scoreboard, "missing_reason": None if scoreboard else "Sem previsões históricas e observações ONS alinhadas e emitidas antes do horário válido."}
