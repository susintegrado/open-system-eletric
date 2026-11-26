"""
Hermes Orchestrator — NZB & Multi-Scale SIN Planning Router (Plano Fase 2 v4.0 Sec. 3E)

Endpoints (prefix /api/v1):
- GET  /nzb/scenarios
- GET  /nzb/scenarios/{scenario_id}/parameters
- GET  /nzb/scenarios/{scenario_id}/capacity
- GET  /nzb/scenarios/{scenario_id}/net-ramp
- POST /nzb/scenarios/{scenario_id}/stress
- GET  /nzb/scenarios/{scenario_id}/tdr-comparison
- GET  /nzb/topology/7zones
"""
from __future__ import annotations

from typing import Any, Dict, Optional
from fastapi import APIRouter, Body, Depends, HTTPException, Path, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.deps import get_db_session
from src.models.database import (
    HydroBasinZone,
    NZBCapacitySeries,
    NZBCrosswalkZone,
    NZBNetRamp,
    NZBScenario,
    SINIntertie,
    SINZone,
)
from src.services.dispatch_sin import (
    NE_EXPORT_TRANSIENT_STABILITY_LIMIT_MW,
    get_7zones_flows_fast,
    run_sin_dispatch,
)
from src.services.nzb_catalog import (
    AUDIT_NOTE_ID3_OMITTED,
    HYDRO_BASINS_AUDIT_META,
    format_scenario_metadata,
    get_curated_scenarios_catalog,
    get_scenario_parameters_with_catalog,
    resolve_scenario_identifier,
)
from src.services.tdr_bridge_service import compare_tdr_methods_for_scenario

router = APIRouter(tags=["nzb"])


@router.get("/nzb/scenarios")
async def list_nzb_scenarios(
    include_exploratory: bool = Query(
        False,
        description="Se False (padrão), retorna apenas os 13 cenários curados (10 NZB10 + H2 + Conferência) sem rascunhos",
    ),
    db: AsyncSession = Depends(get_db_session),
):
    """
    Catálogo curado de cenários NetZero Brasil (NZB10 / H2 / Conferência) com capacidades
    instaladas 2025–2050 (GW), emissões acumuladas (GtCO2e) e metadados de auditoria.
    """
    catalog = await get_curated_scenarios_catalog(db, include_exploratory=include_exploratory)
    return {
        "count": len(catalog),
        "include_exploratory": include_exploratory,
        "audit_metadata": {
            "parameter_id3_omission": AUDIT_NOTE_ID3_OMITTED,
            "hydro_basins_discrepancy": HYDRO_BASINS_AUDIT_META,
        },
        "scenarios": catalog,
    }


@router.get("/nzb/scenarios/{scenario_id}/parameters")
async def get_nzb_scenario_parameters(
    scenario_id: str = Path(..., description="UUID ou código canônico (ex: NZB10_EP, NZ40, BE, PV, H2)"),
    parameter_id: Optional[str] = Query(None, description="Filtro opcional de parâmetro ('1'..'39')"),
    db: AsyncSession = Depends(get_db_session),
):
    """
    Retorna as 38 variáveis efetivas do cenário em `nzb_scenario_selections` + nota de auditoria
    explícita do ID 3 omitido (E002) e desdobramento dos sliders nas chaves '40' e '41'.
    """
    result = await get_scenario_parameters_with_catalog(
        db=db,
        scenario_id=scenario_id,
        parameter_id=parameter_id,
    )
    return result


@router.get("/nzb/scenarios/{scenario_id}/capacity")
async def get_nzb_scenario_capacity(
    scenario_id: str = Path(..., description="UUID ou código canônico (ex: NZB10_EP, NZ40, BE, PV, H2)"),
    db: AsyncSession = Depends(get_db_session),
):
    """
    Retorna a série histórica/projetada de capacidade instalada (`nzb_capacity_series`)
    entre 2025 e 2050 para o cenário selecionado.
    """
    resolved_id = resolve_scenario_identifier(scenario_id)
    scen_obj = (
        await db.execute(select(NZBScenario).where(NZBScenario.scenario_id == resolved_id))
    ).scalar_one_or_none()
    if scen_obj is None:
        raise HTTPException(status_code=404, detail=f"Cenário NZB não encontrado: {scenario_id}")

    rows = (
        await db.execute(
            select(NZBCapacitySeries)
            .where(NZBCapacitySeries.scenario_id == resolved_id)
            .order_by(NZBCapacitySeries.year, NZBCapacitySeries.technology)
        )
    ).scalars().all()

    by_year: Dict[int, Dict[str, float]] = {}
    series = []
    for r in rows:
        gw = round((r.installed_capacity_mw or 0.0) / 1000.0, 2)
        by_year.setdefault(r.year, {})[r.technology] = gw
        series.append(
            {
                "year": r.year,
                "technology": r.technology,
                "subsystem": r.subsystem,
                "installed_capacity_mw": round(float(r.installed_capacity_mw or 0.0), 1),
                "installed_capacity_gw": gw,
                "generation_mwh": r.generation_mwh,
                "capacity_additions_mw": r.capacity_additions_mw,
            }
        )

    return {
        "scenario": format_scenario_metadata(resolved_id, scen_obj.scenario_name),
        "by_year_gw": by_year,
        "series": series,
    }


@router.get("/nzb/scenarios/{scenario_id}/net-ramp")
async def get_nzb_scenario_net_ramp(
    scenario_id: str = Path(..., description="UUID ou código canônico (ex: NZB10_EP, NZ40, BE, PV, H2)"),
    year: int = Query(2050, ge=2025, le=2050, description="Ano do horizonte (2025–2050)"),
    subsystem: str = Query("NE", description="Subsistema SIN (padrão NE)"),
    db: AsyncSession = Depends(get_db_session),
):
    """
    Retorna a curva intradiária horária (0–23h) de `nzb_net_ramp` para o cenário e ano.
    """
    resolved_id = resolve_scenario_identifier(scenario_id)
    scen_obj = (
        await db.execute(select(NZBScenario).where(NZBScenario.scenario_id == resolved_id))
    ).scalar_one_or_none()
    if scen_obj is None:
        raise HTTPException(status_code=404, detail=f"Cenário NZB não encontrado: {scenario_id}")

    rows = (
        await db.execute(
            select(NZBNetRamp)
            .where(
                NZBNetRamp.scenario_id == resolved_id,
                NZBNetRamp.horizon_year == year,
                NZBNetRamp.subsystem == subsystem,
            )
            .order_by(NZBNetRamp.hour_of_day)
        )
    ).scalars().all()

    if not rows:
        # Fallback para 2035 caso o ano específico não esteja materializado em nzb_net_ramp
        rows = (
            await db.execute(
                select(NZBNetRamp)
                .where(
                    NZBNetRamp.scenario_id == resolved_id,
                    NZBNetRamp.subsystem == subsystem,
                )
                .order_by(NZBNetRamp.horizon_year.desc(), NZBNetRamp.hour_of_day)
                .limit(24)
            )
        ).scalars().all()
        rows = sorted(rows, key=lambda x: x.hour_of_day)

    data = [
        {
            "hour": r.hour_of_day,
            "label": f"{r.hour_of_day:02d}:00",
            "year": r.horizon_year,
            "subsystem": r.subsystem,
            "g_solar_mw": round(float(r.g_solar_mw or 0.0), 2),
            "g_wind_mw": round(float(r.g_wind_mw or 0.0), 2),
            "demand_mw": round(float(r.carga_mw or 0.0), 2),
            "net_ramp_mw": round(float(r.net_ramp_mw or 0.0), 2),
        }
        for r in rows
    ]

    return {
        "scenario": format_scenario_metadata(resolved_id, scen_obj.scenario_name),
        "year": year,
        "subsystem": subsystem,
        "hours_count": len(data),
        "data": data,
    }


@router.post("/nzb/scenarios/{scenario_id}/stress")
async def run_nzb_scenario_stress_dispatch(
    scenario_id: str = Path(..., description="UUID ou código canônico (ex: NZB10_EP, NZ40, BE, PV, H2)"),
    payload: Optional[Dict[str, Any]] = Body(default=None),
    db: AsyncSession = Depends(get_db_session),
):
    """
    Executa o despacho nacional SIN 7 zonas (`dispatch_sin.run_sin_dispatch`) com restrição
    de reserva dinâmica conformal (Q=3.00027) e limites PTDF em Imperatriz (IMP) / Belo Monte (BM).
    """
    body = payload or {}
    year = int(body.get("year", 2050))
    subsystem = str(body.get("subsystem", "NE"))
    reserve_source = str(body.get("reserve_source", "conformal"))
    q_score = float(body.get("q_score", 3.00027))

    report = await run_sin_dispatch(
        scenario_id=scenario_id,
        reserve_source=reserve_source,
        year=year,
        subsystem=subsystem,
        q_score=q_score,
        db=db,
    )
    return report.to_dict()


@router.get("/nzb/scenarios/{scenario_id}/tdr-comparison")
async def get_nzb_scenario_tdr_comparison(
    scenario_id: str = Path(..., description="UUID ou código canônico (ex: NZB10_EP, NZ40, BE, PV, H2)"),
    year: int = Query(2050, ge=2025, le=2050),
    subsystem: str = Query("NE"),
    db: AsyncSession = Depends(get_db_session),
):
    """
    Compara a amostragem TDR K-means padrão (12 semanas) vs. TDR Híbrido OpSDA
    (8 semanas K-means + 4 semanas críticas de rampa |ΔP| ≥ 2.000 MW/h, Equações 1–2 do Mass Report).
    """
    return await compare_tdr_methods_for_scenario(
        db=db,
        scenario_id=scenario_id,
        year=year,
        subsystem=subsystem,
    )


@router.get("/nzb/topology/7zones/flows")
async def get_sin_7zones_flows_endpoint(
    subsystem: Optional[str] = Query("NE", description="Filtro opcional de subsistema (N, NE, SE, S, IMP, ITA, BM)"),
    db: AsyncSession = Depends(get_db_session),
):
    """
    Endpoint leve (< 20 ms) para consulta direta dos fluxos nos 8 corredores e 7 zonas do SIN,
    lendo apenas `sin_interties`, `sin_zones` e `grid_bottlenecks` sem resolver o solver HiGHS LP.
    """
    return await get_7zones_flows_fast(db=db, subsistema=subsystem)


@router.get("/nzb/topology/7zones")
async def get_sin_7zones_topology(
    scenario_id: str = Query("NZB10_EP", description="Cenário NZB de referência para simulação de fluxo"),
    subsystem: Optional[str] = Query(None, description="Filtro opcional de subsistema (N, NE, SE, S, IMP, ITA, BM)"),
    db: AsyncSession = Depends(get_db_session),
):
    """
    Retorna a topologia completa de 7 zonas (`sin_zones`), 8 corredores de intercâmbio
    (`sin_interties`, Tabela 47 do Mass Report), 15 bacias hidrográficas (`hydro_basin_zones`),
    27 zonas administrativas (`nzb_crosswalk_zone`) e o KPI de Margem de Intercâmbio NE–SE.
    """
    zones = (await db.execute(select(SINZone))).scalars().all()
    interties = (await db.execute(select(SINIntertie))).scalars().all()
    basins = (await db.execute(select(HydroBasinZone))).scalars().all()
    crosswalk = (await db.execute(select(NZBCrosswalkZone))).scalars().all()

    report = await run_sin_dispatch(
        scenario_id=scenario_id,
        reserve_source="conformal",
        year=2050,
        subsystem="NE",
        db=db,
    )

    intertie_flows = report.intertie_flows
    if subsystem:
        sub_up = subsystem.upper()
        intertie_flows = [
            it for it in intertie_flows if it["from_zone"] == sub_up or it["to_zone"] == sub_up
        ]

    # Calcula KPI específico para o tronco NE–SE (FNESE 9.911 MW + FNEN 6.089 MW / limite transitório 12.000 MW)
    fnese = next((it for it in report.intertie_flows if it["id"] == "FNESE"), None)
    fnen = next((it for it in report.intertie_flows if it["id"] == "FNEN"), None)
    ne_se_flow_mw = float(report.summary["imperatriz_peak_export_mw"])
    ne_se_margin_mw = float(report.summary["ne_se_remaining_margin_mw"])
    ne_se_loading_pct = float(report.summary["ne_se_corridor_utilization_pct"])

    return {
        "scenario": {
            "scenario_id": report.scenario_id,
            "code": report.scenario_code,
            "name": report.scenario_name,
        },
        "kpi_ne_se_interchange": {
            "corridor_label": "Tronco 500 kV NE–SE / Nó Imperatriz (IMP)",
            "transient_stability_limit_mw": NE_EXPORT_TRANSIENT_STABILITY_LIMIT_MW,
            "fnese_nominal_capacity_mw": fnese["capacity_mw"] if fnese else 9911.0,
            "fnen_nominal_capacity_mw": fnen["capacity_mw"] if fnen else 6089.0,
            "current_flow_mw": ne_se_flow_mw,
            "remaining_margin_mw": ne_se_margin_mw,
            "loading_pct": ne_se_loading_pct,
            "bottleneck_alert": report.summary["bottleneck_alert"],
            "status_message": report.summary["bottleneck_message"],
        },
        "zones": [
            {
                "id": z.id,
                "name": z.name,
                "zone_type": z.zone_type,
                "inertia_constant_h": z.inertia_constant_h,
                "max_export_mw": z.max_export_mw,
                "max_import_mw": z.max_import_mw,
            }
            for z in zones
        ],
        "interties": intertie_flows,
        "hydro_basins": [
            {
                "id": b.id,
                "display_name": b.display_name,
                "subsystem": b.subsystem,
                "installed_capacity_gw": b.installed_capacity_gw,
                "storage_capacity_hm3": b.storage_capacity_hm3,
                "min_ecological_flow_m3s": b.min_ecological_flow_m3s,
                "max_ramp_rate_mw_h": b.max_ramp_rate_mw_h,
            }
            for b in basins
        ],
        "hydro_basins_audit": HYDRO_BASINS_AUDIT_META,
        "crosswalk_27_admin_zones_count": len(crosswalk),
    }
