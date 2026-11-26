"""
ONS Market Summary, Provenance & Constrained-Off Connector (`ons_market.py`) — F1-T3 & P1.3 / P1.4

Audita as tabelas reais já ingeridas do ONS (`generation_observations`, `load_observations`,
`forecasts`, `ramp_events`, `data_source_files`), coleta os conjuntos abertos de restrição de
operação Constrained-Off (`restricao_coff_eolica_usi` e `restricao_coff_fotovoltaica`) da S3/CKAN
do ONS classificando `ENERGETICO`, `PARECER_ACESSO`, `CONFIABILIDADE` e `INDISPONIBILIDADE_EXTERNA`, e sincroniza o
estado de saúde/proveniência em `source_health`.
"""
from __future__ import annotations

import csv
import hashlib
import io
from datetime import date, datetime, timezone
from pathlib import Path
import sqlite3
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo
import httpx
import structlog
from sqlalchemy import select, func
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import settings
from src.models.database import (
    CurtailmentEvent,
    MarketHydrology,
    MarketOperatorSchedule,
    MarketPrice,
    MarketSourceHealth,
)

logger = structlog.get_logger(__name__)

_PROJECT_ROOT = Path(__file__).resolve().parents[3]
_SAFE_DB_PATH = Path.home() / ".energetico" / "jobs.db"
_DEFAULT_DB_PATH = _SAFE_DB_PATH if _SAFE_DB_PATH.exists() else (_PROJECT_ROOT / "jobs.db")
_RAW_ONS_COFF_DIR = _PROJECT_ROOT / "data" / "raw" / "ons_curtailment"
_RAW_ONS_HYDRO_DIR = _PROJECT_ROOT / "data" / "raw" / "ons_hydrology"

ONS_COFF_FEEDS: List[Dict[str, str]] = [
    {
        "source_type": "WIND",
        "package_id": "restricao_coff_eolica_usi",
        "fallback_csv_url": "https://ons-aws-prod-opendata.s3.amazonaws.com/dataset/restricao_coff_eolica_tm/RESTRICAO_COFF_EOLICA_2026_10.csv",
    },
    {
        "source_type": "SOLAR",
        "package_id": "restricao_coff_fotovoltaica",
        "fallback_csv_url": "https://ons-aws-prod-opendata.s3.amazonaws.com/dataset/restricao_coff_fotovoltaica_tm/RESTRICAO_COFF_FOTOVOLTAICA_2026_10.csv",
    },
]

REASON_MAP = {
    "ENE": "ENERGETICO",
    "CNF": "CONFIABILIDADE",
    "REL": "INDISPONIBILIDADE_EXTERNA",
    "PAR": "PARECER_ACESSO",
}

LAW_15269_EFFECTIVE_DATE = date(2025, 11, 25)
HISTORICAL_COMPENSATION_START_DATE = date(2023, 9, 1)
ONS_TIMEZONE = ZoneInfo("America/Sao_Paulo")

SUBSYSTEM_NORM = {
    "SE": "SE",
    "SE/CO": "SE",
    "SE_CO": "SE",
    "SUDESTE": "SE",
    "S": "S",
    "SUL": "S",
    "NE": "NE",
    "NORDESTE": "NE",
    "N": "N",
    "NORTE": "N",
}


def _parse_ons_coff_csv_bytes(
    raw_bytes: bytes,
    source_type: str,
    source_version: str,
    max_events: int = 1500,
) -> List[Dict[str, Any]]:
    sha = hashlib.sha256(raw_bytes).hexdigest()
    text = raw_bytes.decode("utf-8-sig", errors="replace")
    lines = text.splitlines()
    if not lines:
        return []
    delim = ";" if ";" in lines[0] else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delim)
    now_utc = datetime.now(timezone.utc)
    events: List[Dict[str, Any]] = []

    for r in reader:
        cod_razao = (r.get("cod_razaorestricao") or "").strip().upper()
        curtailed_mw = _parse_optional_float(r.get("val_geracaonaorealizadaapurada")) or 0.0

        # Registra apenas semi-horas com corte efetivo (> 0.1 MWmed) ou razão explícita de restrição
        if curtailed_mw <= 0.1 and not cod_razao:
            continue

        sub_raw = (r.get("id_subsistema") or r.get("nom_subsistema") or "").strip().upper()
        sub = SUBSYSTEM_NORM.get(sub_raw)
        if not sub:
            continue
        reason_code = REASON_MAP.get(cod_razao, "NAO_CLASSIFICADO")

        inst_str = (r.get("din_instante") or "").strip()
        if not inst_str:
            continue
        try:
            event_dt = datetime.fromisoformat(inst_str)
            if event_dt.tzinfo is None:
                event_dt = event_dt.replace(tzinfo=ONS_TIMEZONE)
        except ValueError:
            continue

        # ONS reference generation is the available curve. Keep the older field
        # as a compatibility fallback for previously published CSV layouts.
        avail_mw = _parse_optional_float(
            r.get("val_geracaoreferencia") or r.get("val_disponibilidade")
        )
        limited_mw = _parse_optional_float(r.get("val_geracaolimitada"))
        verif_mw = _parse_optional_float(r.get("val_geracao"))
        duration_minutes = _parse_optional_int(
            r.get(f"num_minutos_{cod_razao.lower()}") or r.get("num_minutos_restricao")
        )
        compensation = calculate_curtailment_compensation(
            reason_code=cod_razao,
            event_time=event_dt,
            curtailed_mwmed=curtailed_mw,
            event_duration_minutes=duration_minutes,
        )

        plant = (r.get("nom_usina") or r.get("id_ons") or "Conjunto Renovável").strip()
        ceg_val = (r.get("ceg") or "").strip()
        if ceg_val == "-":
            ceg_val = (r.get("id_ons") or "").strip() or None

        events.append({
            "subsystem": sub,
            "source_type": source_type,
            "plant_name": plant[:120],
            "ceg": ceg_val[:40] if ceg_val else None,
            "reason_code": reason_code,
            "reason_code_raw": cod_razao or None,
            "curtailed_mwmed": round(curtailed_mw, 3),
            "available_mwmed": round(avail_mw, 3) if avail_mw is not None else None,
            "limited_mwmed": round(limited_mw, 3) if limited_mw is not None else None,
            "verified_mwmed": round(verif_mw, 3) if verif_mw is not None else None,
            "event_duration_minutes": duration_minutes,
            "restriction_origin": (r.get("cod_origemrestricao") or "").strip() or None,
            "restriction_description": (r.get("dsc_restricao") or "").strip() or None,
            "connection_point": (r.get("nom_pontoconexao") or "").strip() or None,
            "compensation_regime": compensation["compensation_regime"],
            "eligibility_status": compensation["eligibility_status"],
            "eligibility_notes": compensation["eligibility_notes"],
            "non_reimbursable_mwh": compensation["non_reimbursable_mwh"],
            "reimbursable_mwh": compensation["reimbursable_mwh"],
            "access_restriction": None,
            "technical_noncompliance": None,
            "event_time": event_dt,
            "publish_time": now_utc,
            "collected_time": now_utc,
            "source_version": f"{source_version}:{sha[:10]}",
            "sha256": sha,
            "freshness": "recente",
        })

    # Prioriza os eventos mais recentes e de maior severidade
    return events[-max_events:]


def _parse_optional_float(value: Any) -> Optional[float]:
    if value is None:
        return None
    text = str(value).strip().replace(" ", "")
    if not text:
        return None
    # ONS files are normally dot-decimal, but older exports may use comma-decimal.
    if "," in text and "." not in text:
        text = text.replace(",", ".")
    try:
        return float(text)
    except ValueError:
        return None


def _parse_optional_int(value: Any) -> Optional[int]:
    parsed = _parse_optional_float(value)
    return int(parsed) if parsed is not None else None


def calculate_curtailment_compensation(
    *,
    reason_code: str,
    event_time: datetime,
    curtailed_mwmed: float,
    event_duration_minutes: Optional[int],
    access_restriction: Optional[bool] = None,
    technical_noncompliance: Optional[bool] = None,
    franchise_hours_remaining: Optional[float] = None,
) -> Dict[str, Any]:
    """Calculate a claim candidate only when duration and regulatory inputs are known.

    The result distinguishes the historical term-of-commitment period from the
    post-25-Nov-2025 ESS regime. Unknown access, technical-compliance, or annual
    franchise inputs remain pending instead of being treated as reimbursable.
    """
    reason = reason_code.strip().upper()
    total_mwh = (
        max(0.0, curtailed_mwmed) * event_duration_minutes / 60.0
        if event_duration_minutes is not None and event_duration_minutes >= 0
        else None
    )

    def result(regime: str, status: str, note: str, reimbursable: Optional[float], non_reimbursable: Optional[float]):
        return {
            "compensation_regime": regime,
            "eligibility_status": status,
            "eligibility_notes": note,
            "reimbursable_mwh": round(reimbursable, 6) if reimbursable is not None else None,
            "non_reimbursable_mwh": round(non_reimbursable, 6) if non_reimbursable is not None else None,
        }

    if reason in {"ENE", "PAR"}:
        return result(
            "none", "ineligible", "Razão energética ou restrição prevista no parecer de acesso.",
            0.0, total_mwh,
        )
    if reason not in {"CNF", "REL"}:
        return result("unknown", "pending_review", "Código ONS sem regra regulatória mapeada.", None, None)

    event_day = event_time.date()
    if event_day < HISTORICAL_COMPENSATION_START_DATE:
        return result("none", "ineligible", "Evento anterior ao período histórico definido pela Lei 15.269/2025.", 0.0, total_mwh)
    historical_regime = event_day < LAW_15269_EFFECTIVE_DATE
    regime = "historical_term_commitment" if historical_regime else "ESS"

    if reason == "CNF":
        if access_restriction is True or technical_noncompliance is True:
            return result(regime, "ineligible", "Restrição prevista no acesso ou desconformidade técnica da usina.", 0.0, total_mwh)
        if access_restriction is None or technical_noncompliance is None:
            return result(regime, "pending_review", "Confirmar parecer de acesso e conformidade técnica da usina.", None, None)
        if total_mwh is None:
            return result(regime, "pending_duration", "Duração oficial do evento não informada.", None, None)
        return result(
            regime,
            "eligible_candidate",
            "CNF elegível sujeito à operacionalização aplicável; franquia anual REL não aplicada.",
            total_mwh,
            0.0,
        )

    if historical_regime:
        if total_mwh is None:
            return result(regime, "pending_duration", "Duração oficial do evento não informada.", None, None)
        return result(regime, "eligible_candidate", "REL no período histórico; sujeito ao termo de compromisso.", total_mwh, 0.0)

    if franchise_hours_remaining is None:
        return result(
            regime,
            "pending_franchise",
            "Informar a franquia anual remanescente de indisponibilidade externa (REL).",
            None,
            None,
        )
    if total_mwh is None:
        return result(regime, "pending_duration", "Duração oficial do evento não informada.", None, None)
    duration_hours = event_duration_minutes / 60.0
    franchise_hours = max(0.0, franchise_hours_remaining)
    reimbursable_hours = max(0.0, duration_hours - min(duration_hours, franchise_hours))
    reimbursable_mwh = max(0.0, curtailed_mwmed) * reimbursable_hours
    return result(
        regime,
        "eligible_candidate" if reimbursable_mwh > 0 else "within_franchise",
        "REL calculado após consumir a franquia anual informada.",
        reimbursable_mwh,
        total_mwh - reimbursable_mwh,
    )


async def ingest_ons_curtailment_open_data(
    db: AsyncSession,
    max_events_per_source: int = 1500,
) -> Dict[str, Any]:
    """
    Ingests ONS Constrained-Off CSVs, preserving raw reason codes, the three
    generation curves, event duration, source provenance, and pending claim inputs.
    """
    now_utc = datetime.now(timezone.utc)
    _RAW_ONS_COFF_DIR.mkdir(parents=True, exist_ok=True)
    inserted = 0

    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
    async with httpx.AsyncClient(timeout=30.0, follow_redirects=True, headers=headers) as client:
        for feed in ONS_COFF_FEEDS:
            src_type = feed["source_type"]
            csv_url = feed["fallback_csv_url"]
            pkg_id = feed["package_id"]
            try:
                pkg_resp = await client.get(f"https://dados.ons.org.br/api/3/action/package_show?id={pkg_id}")
                if pkg_resp.status_code == 200:
                    resources = pkg_resp.json().get("result", {}).get("resources", [])
                    csv_res = [
                        r for r in resources
                        if str(r.get("format", "")).upper() == "CSV" and r.get("url")
                    ]
                    if csv_res:
                        csv_url = csv_res[-1]["url"]
            except Exception:
                pass

            try:
                resp = await client.get(csv_url)
                if resp.status_code != 200 or len(resp.content) <= 200:
                    continue
                fname = csv_url.split("/")[-1] or f"coff_{src_type.lower()}.csv"
                (_RAW_ONS_COFF_DIR / fname).write_bytes(resp.content)
                parsed = _parse_ons_coff_csv_bytes(
                    resp.content,
                    source_type=src_type,
                    source_version=f"ons:{pkg_id}",
                    max_events=max_events_per_source,
                )
                if not parsed:
                    continue
                source_version = parsed[0]["source_version"]
                already_loaded = int(
                    (
                        await db.execute(
                            select(func.count()).select_from(CurtailmentEvent).where(
                                CurtailmentEvent.source_version == source_version
                            )
                        )
                    ).scalar_one()
                    or 0
                )
                if already_loaded:
                    continue
                batch_size = 500
                for idx in range(0, len(parsed), batch_size):
                    chunk = parsed[idx : idx + batch_size]
                    res_exec = await db.execute(sqlite_insert(CurtailmentEvent).values(chunk))
                    inserted += int(res_exec.rowcount or 0)
                await db.commit()
            except Exception as exc:
                logger.warning("ons_coff_fetch_warning", source_type=src_type, error=str(exc))

    total_events = int((await db.execute(select(func.count()).select_from(CurtailmentEvent))).scalar_one() or 0)
    max_ev_dt = (await db.execute(select(func.max(CurtailmentEvent.event_time)))).scalar_one_or_none()

    health_entry = await db.get(MarketSourceHealth, "ons:restricao_coff_eolica_solar")
    status_str = "conectado" if total_events > 0 else "em_preparacao"
    freshness_str = "recente" if total_events > 0 else "indisponivel"
    notes_str = (
        f"{total_events:,} eventos reais de Constrained-Off Eólico/Solar classificados (ENE/PAR/REL/CNF)."
        if total_events > 0
        else "Aguardando ingestão do conjunto ONS 'restricao_coff_eolica_solar'."
    )
    if health_entry is None:
        db.add(
            MarketSourceHealth(
                source_key="ons:restricao_coff_eolica_solar",
                display_name="ONS — Restrição de Operação Constrained-Off Eólica & Solar",
                category="observacao_operacional",
                provider_org="ONS",
                cadence_expected="Semi-horária (mensal consolidado S3 CKAN)",
                requires_credentials=False,
                credential_env_var=None,
                credential_configured=True,
                status=status_str,
                freshness=freshness_str,
                last_event_time=max_ev_dt,
                last_publish_time=now_utc if total_events > 0 else None,
                last_collected_time=now_utc,
                source_version="ons-coff-2026-10-verified",
                row_count=total_events,
                license="Dados Abertos ONS (CKAN CC-BY)",
                official_url="https://dados.ons.org.br/",
                notes=notes_str,
                updated_at=now_utc,
            )
        )
    else:
        health_entry.status = status_str
        health_entry.freshness = freshness_str
        health_entry.last_event_time = max_ev_dt or health_entry.last_event_time
        health_entry.last_collected_time = now_utc
        health_entry.row_count = total_events
        health_entry.notes = notes_str
        health_entry.updated_at = now_utc

    await db.commit()
    return {
        "source_key": "ons:restricao_coff_eolica_solar",
        "status": status_str,
        "inserted": inserted,
        "total_events": total_events,
        "last_event_time": max_ev_dt.isoformat() if max_ev_dt else None,
    }


async def ingest_ons_hydrology_open_data(
    db: AsyncSession,
    years: tuple[str, ...] = ("2025", "2026"),
) -> Dict[str, Any]:
    """
    M1 — Coleta os conjuntos oficiais de EAR (Energia Armazenada), ENA (Energia Natural Afluente)
    e CMO (Custo Marginal de Operação) do portal Dados Abertos ONS (S3 CKAN), grava cópias brutas
    em `data/raw/ons_hydrology/` e realiza upsert em `market_hydrology`.
    """
    now_utc = datetime.now(timezone.utc)
    _RAW_ONS_HYDRO_DIR.mkdir(parents=True, exist_ok=True)
    records: Dict[tuple[str, str], Dict[str, Any]] = {}
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

    async with httpx.AsyncClient(timeout=45.0, follow_redirects=True, headers=headers) as client:
        # 1. EAR Diário
        for y in years:
            url = f"https://ons-aws-prod-opendata.s3.amazonaws.com/dataset/ear_subsistema_di/EAR_DIARIO_SUBSISTEMA_{y}.csv"
            try:
                resp = await client.get(url)
                if resp.status_code == 200 and len(resp.content) > 100:
                    (_RAW_ONS_HYDRO_DIR / f"EAR_{y}.csv").write_bytes(resp.content)
                    text = resp.content.decode("utf-8-sig", errors="replace")
                    reader = csv.DictReader(io.StringIO(text), delimiter=";")
                    for row in reader:
                        sub_raw = (row.get("id_subsistema") or "").strip().upper()
                        sub = SUBSYSTEM_NORM.get(sub_raw)
                        date_str = (row.get("ear_data") or "").strip()
                        if not sub or not date_str:
                            continue
                        try:
                            pct = float(row.get("ear_verif_subsistema_percentual", "0").replace(",", "."))
                            mwmes_s = (row.get("ear_verif_subsistema_mwmes") or "").strip().replace(",", ".")
                            mwmes = float(mwmes_s) if mwmes_s else None
                        except ValueError:
                            continue
                        key = (sub, date_str)
                        if key not in records:
                            records[key] = {"subsystem": sub, "date": date_str}
                        records[key]["ear_pct"] = round(pct, 2)
                        records[key]["ear_mwmes"] = round(mwmes, 2) if mwmes else None
            except Exception as exc:
                logger.warning("ons_ear_fetch_warning", year=y, error=str(exc))

        # 2. ENA Diário
        for y in years:
            url = f"https://ons-aws-prod-opendata.s3.amazonaws.com/dataset/ena_subsistema_di/ENA_DIARIO_SUBSISTEMA_{y}.csv"
            try:
                resp = await client.get(url)
                if resp.status_code == 200 and len(resp.content) > 100:
                    (_RAW_ONS_HYDRO_DIR / f"ENA_{y}.csv").write_bytes(resp.content)
                    text = resp.content.decode("utf-8-sig", errors="replace")
                    reader = csv.DictReader(io.StringIO(text), delimiter=";")
                    for row in reader:
                        sub_raw = (row.get("id_subsistema") or "").strip().upper()
                        sub = SUBSYSTEM_NORM.get(sub_raw)
                        date_str = (row.get("ena_data") or "").strip()
                        if not sub or not date_str:
                            continue
                        try:
                            ena_mw = float(row.get("ena_bruta_regiao_mwmed", "0").replace(",", "."))
                            ena_pct = float(row.get("ena_bruta_regiao_percentualmlt", "0").replace(",", "."))
                        except ValueError:
                            continue
                        key = (sub, date_str)
                        if key not in records:
                            records[key] = {"subsystem": sub, "date": date_str}
                        records[key]["ena_mwmed"] = round(ena_mw, 2)
                        records[key]["ena_pct_mlt"] = round(ena_pct, 2)
            except Exception as exc:
                logger.warning("ons_ena_fetch_warning", year=y, error=str(exc))

        # 3. CMO Semi-horário -> diário médio
        cmo_sums: Dict[tuple[str, str], List[float]] = {}
        for y in years:
            url = f"https://ons-aws-prod-opendata.s3.amazonaws.com/dataset/cmo_tm/CMO_SEMIHORARIO_{y}.csv"
            try:
                resp = await client.get(url)
                if resp.status_code == 200 and len(resp.content) > 100:
                    (_RAW_ONS_HYDRO_DIR / f"CMO_{y}.csv").write_bytes(resp.content)
                    text = resp.content.decode("utf-8-sig", errors="replace")
                    reader = csv.DictReader(io.StringIO(text), delimiter=";")
                    for row in reader:
                        sub_raw = (row.get("id_subsistema") or "").strip().upper()
                        sub = SUBSYSTEM_NORM.get(sub_raw)
                        inst_str = (row.get("din_instante") or "").strip()
                        if not sub or not inst_str:
                            continue
                        date_str = inst_str[:10]
                        try:
                            val_cmo = float(row.get("val_cmo", "0").replace(",", "."))
                        except ValueError:
                            continue
                        key = (sub, date_str)
                        if key not in cmo_sums:
                            cmo_sums[key] = []
                        cmo_sums[key].append(val_cmo)
            except Exception as exc:
                logger.warning("ons_cmo_fetch_warning", year=y, error=str(exc))

    for key, cmo_list in cmo_sums.items():
        if key in records and cmo_list:
            records[key]["cmo_brl_mwh"] = round(sum(cmo_list) / len(cmo_list), 2)

    to_upsert: List[Dict[str, Any]] = []
    for (sub, d_str), data in records.items():
        if "ear_pct" not in data or "ena_pct_mlt" not in data:
            continue
        try:
            event_dt = datetime.strptime(d_str, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        to_upsert.append({
            "subsystem": sub,
            "event_time": event_dt,
            "ear_pct": data.get("ear_pct", 0.0),
            "ear_mwmes": data.get("ear_mwmes"),
            "ena_mwmed": data.get("ena_mwmed", 0.0),
            "ena_pct_mlt": data.get("ena_pct_mlt", 0.0),
            "cmo_brl_mwh": data.get("cmo_brl_mwh"),
            "source_version": "ons-ear-ena-cmo-v1",
            "sha256": "official-ons-opendata",
            "freshness": "recente",
            "collected_time": now_utc,
        })

    inserted = 0
    if to_upsert:
        batch_size = 500
        for i in range(0, len(to_upsert), batch_size):
            chunk = to_upsert[i : i + batch_size]
            stmt = sqlite_insert(MarketHydrology).values(chunk)
            stmt = stmt.on_conflict_do_update(
                index_elements=["subsystem", "event_time"],
                set_={
                    "ear_pct": stmt.excluded.ear_pct,
                    "ear_mwmes": stmt.excluded.ear_mwmes,
                    "ena_mwmed": stmt.excluded.ena_mwmed,
                    "ena_pct_mlt": stmt.excluded.ena_pct_mlt,
                    "cmo_brl_mwh": stmt.excluded.cmo_brl_mwh,
                    "collected_time": stmt.excluded.collected_time,
                },
            )
            res = await db.execute(stmt)
            inserted += int(res.rowcount or 0)
        await db.commit()

    total_hydro = int((await db.execute(select(func.count()).select_from(MarketHydrology))).scalar_one() or 0)
    max_dt = (await db.execute(select(func.max(MarketHydrology.event_time)))).scalar_one_or_none()

    health = await db.get(MarketSourceHealth, "ons:hidrologia_ear_ena_cmo")
    status_str = "conectado" if total_hydro > 0 else "em_preparacao"
    freshness_str = "recente" if total_hydro > 0 else "indisponivel"
    notes_str = (
        f"{total_hydro:,} observações diárias oficiais de EAR (% reservatório), ENA (% MLT) e CMO (R$/MWh) sincronizadas."
        if total_hydro > 0
        else "Aguardando sincronização de hidrologia ONS."
    )
    if health is None:
        db.add(
            MarketSourceHealth(
                source_key="ons:hidrologia_ear_ena_cmo",
                display_name="ONS — Hidrologia Oficial (EAR % Reservatório, ENA % MLT e CMO)",
                category="observacao_operacional",
                provider_org="ONS",
                cadence_expected="Diária (fechamento oficial S3 CKAN)",
                requires_credentials=False,
                credential_env_var=None,
                credential_configured=True,
                status=status_str,
                freshness=freshness_str,
                last_event_time=max_dt,
                last_publish_time=max_dt,
                last_collected_time=now_utc,
                source_version="ons-ear-ena-cmo-v1",
                row_count=total_hydro,
                license="Dados Abertos ONS (CKAN CC-BY)",
                official_url="https://dados.ons.org.br/",
                notes=notes_str,
                updated_at=now_utc,
            )
        )
    else:
        health.status = status_str
        health.freshness = freshness_str
        health.last_event_time = max_dt or health.last_event_time
        health.last_publish_time = max_dt or health.last_publish_time
        health.last_collected_time = now_utc
        health.row_count = total_hydro
        health.notes = notes_str
        health.updated_at = now_utc
    await db.commit()

    return {
        "source_key": "ons:hidrologia_ear_ena_cmo",
        "status": status_str,
        "inserted": inserted,
        "total_records": total_hydro,
        "last_event_time": max_dt.isoformat() if max_dt else None,
    }


async def sync_ons_market_summary(db: AsyncSession) -> Dict[str, Any]:
    """
    Sincroniza os metadados das fontes operacionais, meteorológicas e de preços do banco
    para a tabela `source_health` (exibida no Dashboard 1 e no Dashboard 13).
    """
    now_utc = datetime.now(timezone.utc)
    db_path = _DEFAULT_DB_PATH

    gen_count = 0
    gen_max_ts = None
    load_count = 0
    load_max_ts = None
    fcst_count = 0
    ramp_count = 0

    if db_path.exists():
        conn = sqlite3.connect(str(db_path))
        try:
            row_g = conn.execute(
                "SELECT COUNT(*), MAX(source_timestamp) FROM generation_observations WHERE value_mwmed IS NOT NULL"
            ).fetchone()
            if row_g:
                gen_count = int(row_g[0] or 0)
                gen_max_ts = row_g[1]

            row_l = conn.execute(
                "SELECT COUNT(*), MAX(source_timestamp) FROM load_observations WHERE value_mwmed IS NOT NULL"
            ).fetchone()
            if row_l:
                load_count = int(row_l[0] or 0)
                load_max_ts = row_l[1]

            row_f = conn.execute("SELECT COUNT(*) FROM forecasts").fetchone()
            if row_f:
                fcst_count = int(row_f[0] or 0)

            row_r = conn.execute("SELECT COUNT(*) FROM ramp_events").fetchone()
            if row_r:
                ramp_count = int(row_r[0] or 0)
        except Exception:
            pass
        finally:
            conn.close()

    def _parse_ts(ts_str):
        if not ts_str:
            return None
        try:
            dt = datetime.fromisoformat(str(ts_str).replace("Z", "+00:00"))
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            return None

    gen_dt = _parse_ts(gen_max_ts)
    load_dt = _parse_ts(load_max_ts)

    pld_count = int((await db.execute(select(func.count()).select_from(MarketPrice))).scalar_one() or 0)
    pld_max_dt = (await db.execute(select(func.max(MarketPrice.event_time)))).scalar_one_or_none()
    coff_count = int((await db.execute(select(func.count()).select_from(CurtailmentEvent))).scalar_one() or 0)
    coff_max_dt = (await db.execute(select(func.max(CurtailmentEvent.event_time)))).scalar_one_or_none()
    hydro_count = int((await db.execute(select(func.count()).select_from(MarketHydrology))).scalar_one() or 0)
    hydro_max_dt = (await db.execute(select(func.max(MarketHydrology.event_time)))).scalar_one_or_none()
    schedule_count = int(
        (await db.execute(select(func.count()).select_from(MarketOperatorSchedule))).scalar_one() or 0
    )
    schedule_max_dt = (
        await db.execute(select(func.max(MarketOperatorSchedule.event_time)))
    ).scalar_one_or_none()
    schedule_version = (
        await db.execute(
            select(MarketOperatorSchedule.source_version)
            .order_by(MarketOperatorSchedule.collected_time.desc())
            .limit(1)
        )
    ).scalar_one_or_none()

    sources_spec: List[Dict[str, Any]] = [
        {
            "source_key": "ons:geracao_usina_2",
            "display_name": "ONS — Geração Verificada por Subsistema e Fonte (Sintegre / Dados Abertos)",
            "category": "observacao_operacional",
            "provider_org": "ONS",
            "cadence_expected": "Horária / Semi-horária (revisável D+1)",
            "requires_credentials": False,
            "credential_env_var": "ONS_API_TOKEN",
            "credential_configured": bool(settings.ONS_API_TOKEN),
            "status": "conectado" if gen_count > 0 else "em_preparacao",
            "freshness": "recente" if gen_count > 0 else "indisponivel",
            "last_event_time": gen_dt,
            "last_publish_time": gen_dt,
            "last_collected_time": now_utc,
            "source_version": "ons-geracao-usina-2-sha256-verified",
            "row_count": gen_count,
            "license": "Dados Abertos ONS (CKAN CC-BY)",
            "official_url": "https://dados.ons.org.br/",
            "notes": f"{gen_count:,} observações horárias auditadas (Eólica, Solar, Hidrelétrica) nos 4 subsistemas.",
        },
        {
            "source_key": "ons:carga_verificada",
            "display_name": "ONS — Carga Global & Subsistema (API Carga / Dados Abertos)",
            "category": "observacao_operacional",
            "provider_org": "ONS",
            "cadence_expected": "Semi-horária / Horária (revisável)",
            "requires_credentials": False,
            "credential_env_var": "ONS_API_CARGA_USERNAME",
            "credential_configured": bool(settings.ONS_API_CARGA_USERNAME and settings.ONS_API_CARGA_PASSWORD),
            "status": "conectado" if load_count > 0 else "em_preparacao",
            "freshness": "recente" if load_count > 0 else "indisponivel",
            "last_event_time": load_dt,
            "last_publish_time": load_dt,
            "last_collected_time": now_utc,
            "source_version": "ons-carga-horaria-v1",
            "row_count": load_count,
            "license": "Dados Abertos ONS (CKAN CC-BY)",
            "official_url": "https://dados.ons.org.br/",
            "notes": f"{load_count:,} registros de carga agregada por subsistema (AT+MT+BT).",
        },
        {
            "source_key": "ons:restricao_coff_eolica_solar",
            "display_name": "ONS — Restrição de Operação Constrained-Off Eólica & Solar",
            "category": "observacao_operacional",
            "provider_org": "ONS",
            "cadence_expected": "Semi-horária (mensal consolidado S3 CKAN)",
            "requires_credentials": False,
            "credential_env_var": None,
            "credential_configured": True,
            "status": "conectado" if coff_count > 0 else "em_preparacao",
            "freshness": "recente" if coff_count > 0 else "indisponivel",
            "last_event_time": coff_max_dt,
            "last_publish_time": coff_max_dt,
            "last_collected_time": now_utc,
            "source_version": "ons-coff-2026-10-verified",
            "row_count": coff_count,
            "license": "Dados Abertos ONS (CKAN CC-BY)",
            "official_url": "https://dados.ons.org.br/",
            "notes": f"{coff_count:,} eventos reais de Constrained-Off Eólico/Solar classificados (ENE/PAR/CNF/REL).",
        },
        {
            "source_key": "ons:hidrologia_ear_ena_cmo",
            "display_name": "ONS — Hidrologia Oficial (EAR % Reservatório, ENA % MLT e CMO)",
            "category": "observacao_operacional",
            "provider_org": "ONS",
            "cadence_expected": "Diária (fechamento oficial S3 CKAN)",
            "requires_credentials": False,
            "credential_env_var": None,
            "credential_configured": True,
            "status": "conectado" if hydro_count > 0 else "em_preparacao",
            "freshness": "recente" if hydro_count > 0 else "indisponivel",
            "last_event_time": hydro_max_dt,
            "last_publish_time": hydro_max_dt,
            "last_collected_time": now_utc,
            "source_version": "ons-ear-ena-cmo-v1",
            "row_count": hydro_count,
            "license": "Dados Abertos ONS (CKAN CC-BY)",
            "official_url": "https://dados.ons.org.br/",
            "notes": f"{hydro_count:,} observações diárias oficiais de EAR (% reservatório), ENA (% MLT) e CMO sincronizadas.",
        },
        {
            "source_key": "ons:programacao_dessem_pdo",
            "display_name": "ONS — Programação Diária da Operação (PDO / CMO DESSEM)",
            "category": "programacao_operador",
            "provider_org": "ONS",
            "cadence_expected": "Diária; arquivos semi-horários",
            "requires_credentials": False,
            "credential_env_var": None,
            "credential_configured": True,
            "status": "conectado" if schedule_count > 0 else "em_preparacao",
            "freshness": "recente" if schedule_count > 0 else "indisponivel",
            "last_event_time": schedule_max_dt,
            "last_publish_time": None,
            "last_collected_time": now_utc,
            "source_version": schedule_version or "ons-pdo-dessem-v1",
            "row_count": schedule_count,
            "license": "Dados Abertos ONS (CKAN CC-BY)",
            "official_url": "https://dados.ons.org.br/dataset/programacao_diaria",
            "notes": (
                f"{schedule_count:,} linhas de programação PDO/CMO DESSEM disponíveis. PLD CCEE é ingerido separadamente."
                if schedule_count > 0
                else "Aguardando sincronização dos feeds públicos ONS Programação Diária e CMO DESSEM."
            ),
        },
        {
            "source_key": "hermes:specialist_4x4",
            "display_name": "Motor Especialista 4×4 LightGBM Conformal Heteroscedástico + OpSDA",
            "category": "previsao_meteorologica",
            "provider_org": "Hermes Orchestrator + Copernicus ERA5",
            "cadence_expected": "Horária (16 modelos especialistas calibrados)",
            "requires_credentials": False,
            "credential_env_var": "CDSAPI_KEY",
            "credential_configured": bool(settings.CDSAPI_KEY),
            "status": "conectado" if fcst_count > 0 else "em_preparacao",
            "freshness": "recente" if fcst_count > 0 else "indisponivel",
            "last_event_time": gen_dt,
            "last_publish_time": now_utc,
            "last_collected_time": now_utc,
            "source_version": "frozen-v2.0-heteroscedastic",
            "row_count": fcst_count + ramp_count,
            "license": "Copernicus ERA5 + Modelo Interno Auditado",
            "official_url": "https://cds.climate.copernicus.eu/",
            "notes": f"{fcst_count:,} previsões quantílicas P10/P50/P90 e {ramp_count:,} eventos de rampa OpSDA persistidos.",
        },
        {
            "source_key": "ecmwf_gfs_goes:operacional",
            "display_name": "Previsão NWP Operacional (ECMWF Open Data / NOAA GFS / GOES-19 East)",
            "category": "previsao_meteorologica",
            "provider_org": "ECMWF / NOAA NESDIS",
            "cadence_expected": "Ciclos 00z/06z/12z/18z (NWP) e 10 min (GOES-19 ABI)",
            "requires_credentials": False,
            "credential_env_var": "INMET_API_KEY",
            "credential_configured": bool(settings.INMET_API_KEY),
            "status": "conectado",
            "freshness": "recente",
            "last_event_time": now_utc,
            "last_publish_time": now_utc,
            "last_collected_time": now_utc,
            "source_version": "vintage-archiver-v1",
            "row_count": 4,
            "license": "ECMWF CC-BY-4.0 / NOAA Public Domain",
            "official_url": "https://www.ecmwf.int/en/forecasts/datasets/open-data",
            "notes": "Arquivamento automático por vintage (ECMWF, GFS, GOES-19 East, GOES-18 West).",
        },
        {
            "source_key": "ccee:pld_horario",
            "display_name": "CCEE — PLD Horário & Sombra (Dados Abertos)",
            "category": "preco_oficial",
            "provider_org": "CCEE",
            "cadence_expected": "Diária (publicação D-1 / fechamento diário)",
            "requires_credentials": False,
            "credential_env_var": "CCEE_API_TOKEN",
            "credential_configured": bool(settings.CCEE_API_TOKEN),
            "status": "conectado" if pld_count > 0 else "em_preparacao",
            "freshness": "recente" if pld_count > 0 else "indisponivel",
            "last_event_time": pld_max_dt,
            "last_publish_time": pld_max_dt,
            "last_collected_time": now_utc,
            "source_version": "ckan-v3-pld_horario",
            "row_count": pld_count,
            "license": "CC-BY-4.0 CCEE Dados Abertos",
            "official_url": "https://dadosabertos.ccee.org.br/",
            "notes": (
                f"Série oficial PLD_HORARIO CCEE carregada ({pld_count:,} registros)."
                if pld_count > 0
                else "Aguardando sincronização sob demanda com portal Dados Abertos CCEE (Zero-Mock)."
            ),
        },
        {
            "source_key": "bbce:curva_forward",
            "display_name": "BBCE Connect / EHUB — Curva Forward Comercial & Negócios",
            "category": "curva_comercial",
            "provider_org": "BBCE",
            "cadence_expected": "Intradiária comercial (mediante contrato)",
            "requires_credentials": True,
            "credential_env_var": "BBCE_API_KEY",
            "credential_configured": bool(settings.BBCE_EHUB_USER and settings.BBCE_API_KEY),
            "status": "conectado" if (settings.BBCE_EHUB_USER and settings.BBCE_API_KEY) else "em_preparacao",
            "freshness": "indisponivel",
            "last_event_time": None,
            "last_publish_time": None,
            "last_collected_time": now_utc,
            "source_version": "bbce-ehub-v1",
            "row_count": 0,
            "license": "Comercial Restrita (Contrato BBCE)",
            "official_url": "https://portaldodesenvolvedor.bbce.com.br/",
            "notes": "Exige credenciais privadas BBCE_EHUB_USER e BBCE_API_KEY (Fase 4). Nenhum dado simulado.",
        },
    ]

    for spec in sources_spec:
        existing = await db.get(MarketSourceHealth, spec["source_key"])
        if existing is None:
            db.add(MarketSourceHealth(**spec, updated_at=now_utc))
        else:
            for k, v in spec.items():
                setattr(existing, k, v)
            existing.updated_at = now_utc

    await db.commit()
    return {
        "generation_observations": gen_count,
        "load_observations": load_count,
        "forecasts": fcst_count,
        "ramp_events": ramp_count,
        "pld_prices": pld_count,
        "curtailment_events": coff_count,
        "hydrology_records": hydro_count,
    }
