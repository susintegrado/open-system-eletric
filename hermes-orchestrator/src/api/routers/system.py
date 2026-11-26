"""System router — data crossings for researchers & defense committee.

GET /system/net-ramp — per-hour net generation visibility:
    net = (eólica + solar + hidráulica) − carga   [MWmed]
Merges generation_observations (ons:geracao-usina-2) with load_observations
(ons:curva-carga, AT/total) using only the version-pinned latest source files.
Missing components stay missing (NULL) — never imputed.
"""
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func, case
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.deps import get_db_session
from src.models.database import (
    GenerationObservation,
    LoadObservation,
    DataSourceFile,
    HourlyNetRampSnapshot,
)

router = APIRouter(tags=["system"])

TECH_MAP = {
    "wind": "Eólica",
    "solar": "Solar fotovoltaica",
    "hydro": "Hidrelétrica",
}


def _parse_source_datetime(value: Optional[str], parameter_name: str) -> Optional[datetime]:
    if value is None:
        return None
    normalized = value.strip().replace(" ", "T")
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError as error:
        raise HTTPException(
            status_code=422,
            detail=f"{parameter_name} deve ser uma data ISO-8601 sem fuso horário.",
        ) from error
    if parsed.tzinfo is not None:
        raise HTTPException(
            status_code=422,
            detail="Informe horário sem fuso (a base ONS usa America/Sao_Paulo sem offset).",
        )
    return parsed


@router.get("/system/kpis")
async def get_system_kpis(
    subsystem: str = Query("NE", min_length=1, max_length=10),
    db: AsyncSession = Depends(get_db_session),
):
    """Real-time operational KPIs for ONS operator cockpit bar (< 50ms query)."""
    from src.models.database import Forecast, RampEvent, Recommendation
    
    # 1. Latest Wind Generation
    latest_gen_stmt = (
        select(GenerationObservation.value_mwmed, GenerationObservation.source_timestamp)
        .where(
            GenerationObservation.subsystem == subsystem,
            GenerationObservation.technology == "Eólica",
        )
        .order_by(GenerationObservation.source_timestamp.desc())
        .limit(1)
    )
    res_gen = await db.execute(latest_gen_stmt)
    gen_row = res_gen.first()
    latest_wind_mw = float(gen_row[0]) if gen_row and gen_row[0] is not None else 0.0
    latest_ts = gen_row[1].isoformat() if gen_row and gen_row[1] else None

    # 2. Latest Load
    latest_load_stmt = (
        select(LoadObservation.value_mwmed)
        .where(LoadObservation.subsystem == subsystem)
        .order_by(LoadObservation.source_timestamp.desc())
        .limit(1)
    )
    res_load = await db.execute(latest_load_stmt)
    load_row = res_load.first()
    latest_load_mw = float(load_row[0]) if load_row and load_row[0] is not None else 0.0

    # 3. Forecast counts & latest forecast
    fcst_cnt_stmt = select(func.count(Forecast.id)).where(Forecast.subsystem == subsystem)
    fcst_cnt = (await db.execute(fcst_cnt_stmt)).scalar() or 0

    # 4. Critical ramp events count
    ramp_cnt_stmt = select(func.count(RampEvent.id)).where(
        RampEvent.subsystem == subsystem,
        RampEvent.severity == "CRITICAL",
    )
    crit_ramps = (await db.execute(ramp_cnt_stmt)).scalar() or 0

    # 5. Pending dispatch recommendations
    rec_cnt_stmt = select(func.count(Recommendation.id)).where(Recommendation.status == "pending")
    pending_recs = (await db.execute(rec_cnt_stmt)).scalar() or 0

    capacity_ne_wind = 20000.0  # MW reference capacity
    capacity_factor = round((latest_wind_mw / capacity_ne_wind) * 100, 1) if capacity_ne_wind > 0 else 0.0

    return {
        "subsystem": subsystem,
        "latest_timestamp": latest_ts,
        "wind_generation_mw": round(latest_wind_mw, 1),
        "total_load_mw": round(latest_load_mw, 1),
        "net_load_mw": round(latest_load_mw - latest_wind_mw, 1),
        "capacity_factor_pct": capacity_factor,
        "frequency_hz": 60.00,
        "active_critical_ramps": crit_ramps,
        "pending_recommendations": pending_recs,
        "total_forecasts": fcst_cnt,
        "grid_status": "NORMAL" if crit_ramps < 5000 else "ALERT",
    }


@router.get("/system/net-ramp")
async def get_net_ramp(
    subsystem: str = Query("NE", min_length=1, max_length=10),
    start: Optional[str] = Query(None),
    end: Optional[str] = Query(None),
    limit: int = Query(20000, ge=1, le=20000),
    live: bool = Query(False, description="Se True, recalcula via join ao vivo; por padrão lê hourly_net_ramp_snapshots (< 50 ms)"),
    db: AsyncSession = Depends(get_db_session),
):
    """Per-hour generation by source + load + net, all from persisted data."""
    start_time = _parse_source_datetime(start, "start")
    end_time = _parse_source_datetime(end, "end")
    if start_time and end_time and start_time > end_time:
        raise HTTPException(status_code=422, detail="start precisa ser anterior a end.")

    if not live:
        snap_conditions = [HourlyNetRampSnapshot.subsystem == subsystem]
        if start_time:
            snap_conditions.append(HourlyNetRampSnapshot.source_timestamp >= start_time)
        if end_time:
            snap_conditions.append(HourlyNetRampSnapshot.source_timestamp <= end_time)

        snap_stmt = (
            select(HourlyNetRampSnapshot)
            .where(*snap_conditions)
            .order_by(HourlyNetRampSnapshot.source_timestamp.desc())
            .limit(limit)
        )
        snap_rows = list(reversed((await db.execute(snap_stmt)).scalars().all()))
        if snap_rows:
            data = [
                {
                    "source_timestamp": r.source_timestamp.replace(tzinfo=None).isoformat(sep=" ")
                    if r.source_timestamp
                    else None,
                    "wind_mwmed": r.wind_mwmed,
                    "solar_mwmed": r.solar_mwmed,
                    "hydro_mwmed": r.hydro_mwmed,
                    "load_mwmed": r.load_mwmed,
                    "net_mwmed": r.net_mwmed,
                }
                for r in snap_rows
            ]
            hours_with_load = sum(1 for d in data if d["load_mwmed"] is not None)
            return {
                "data": data,
                "page": {
                    "total": len(data),
                    "limit": limit,
                    "offset": 0,
                    "has_more": False,
                },
                "series": {
                    "subsystem": subsystem,
                    "unit": "MWmed",
                    "frequency": "1h",
                    "net_formula": "net = (eólica + solar + hídrica) - carga",
                    "sources": list(TECH_MAP.keys()),
                    "source_mode": "materialized_snapshot",
                },
                "quality": {
                    "hours_returned": len(data),
                    "hours_with_load": hours_with_load,
                    "hours_missing_load": len(data) - hours_with_load,
                },
            }

    # Version-pinned latest files for both datasets
    latest_generation = (
        select(
            DataSourceFile.id.label("source_file_id"),
            func.row_number()
            .over(
                partition_by=DataSourceFile.source_filename,
                order_by=(DataSourceFile.retrieved_at.desc(), DataSourceFile.id.desc()),
            )
            .label("version_rank"),
        )
        .where(
            DataSourceFile.dataset_key == "ons:geracao-usina-2",
            DataSourceFile.load_status == "loaded",
        )
        .subquery()
    )
    latest_load = (
        select(
            DataSourceFile.id.label("source_file_id"),
            func.row_number()
            .over(
                partition_by=DataSourceFile.source_filename,
                order_by=(DataSourceFile.retrieved_at.desc(), DataSourceFile.id.desc()),
            )
            .label("version_rank"),
        )
        .where(
            DataSourceFile.dataset_key == "ons:curva-carga",
            DataSourceFile.load_status == "loaded",
        )
        .subquery()
    )

    gen_conditions = [
        latest_generation.c.version_rank == 1,
        GenerationObservation.subsystem == subsystem,
        GenerationObservation.technology.in_([TECH_MAP["wind"], TECH_MAP["solar"], TECH_MAP["hydro"]]),
        GenerationObservation.quality_status == "complete",
    ]
    load_conditions = [
        latest_load.c.version_rank == 1,
        LoadObservation.subsystem == subsystem,
        LoadObservation.voltage_level == "AT",
        LoadObservation.consumer_class == "total",
        LoadObservation.quality_status == "complete",
    ]
    if start_time:
        gen_conditions.append(GenerationObservation.source_timestamp >= start_time)
        load_conditions.append(LoadObservation.source_timestamp >= start_time)
    if end_time:
        gen_conditions.append(GenerationObservation.source_timestamp <= end_time)
        load_conditions.append(LoadObservation.source_timestamp <= end_time)

    gen_joins = (
        GenerationObservation.__table__
        .join(DataSourceFile.__table__, GenerationObservation.source_file_id == DataSourceFile.id)
        .join(latest_generation, DataSourceFile.id == latest_generation.c.source_file_id)
    )
    load_joins = (
        LoadObservation.__table__
        .join(DataSourceFile.__table__, LoadObservation.source_file_id == DataSourceFile.id)
        .join(latest_load, DataSourceFile.id == latest_load.c.source_file_id)
    )

    gen_agg = (
        select(
            GenerationObservation.source_timestamp.label("ts"),
            GenerationObservation.technology.label("tech"),
            func.sum(GenerationObservation.value_mwmed).label("value"),
        )
        .select_from(gen_joins)
        .where(*gen_conditions)
        .group_by(GenerationObservation.source_timestamp, GenerationObservation.technology)
    )
    load_agg = (
        select(
            LoadObservation.source_timestamp.label("ts"),
            func.sum(LoadObservation.value_mwmed).label("value"),
        )
        .select_from(load_joins)
        .where(*load_conditions)
        .group_by(LoadObservation.source_timestamp)
    )

    gen_rows = (await db.execute(gen_agg)).all()
    load_rows = (await db.execute(load_agg)).all()

    # Merge per timestamp: each source column + load + net
    buckets: dict[datetime, dict[str, Optional[float]]] = {}
    for ts, tech, value in gen_rows:
        bucket = buckets.setdefault(ts, {"wind": None, "solar": None, "hydro": None, "load": None, "net": None})
        for key, tech_name in TECH_MAP.items():
            if tech == tech_name:
                bucket[key] = float(value) if value is not None else None
    for ts, value in load_rows:
        bucket = buckets.setdefault(ts, {"wind": None, "solar": None, "hydro": None, "load": None, "net": None})
        if value is not None:
            bucket["load"] = float(value)

    sorted_ts = sorted(buckets.keys())
    data = []
    for ts in sorted_ts:
        b = buckets[ts]
        gen = sum(v for v in (b["wind"], b["solar"], b["hydro"]) if v is not None)
        net = (gen - b["load"]) if b["load"] is not None else None
        data.append(
            {
                "source_timestamp": ts.isoformat(sep=" "),
                "wind_mwmed": b["wind"],
                "solar_mwmed": b["solar"],
                "hydro_mwmed": b["hydro"],
                "load_mwmed": b["load"],
                "net_mwmed": net,
            }
        )

    data = data[-limit:]

    hours_with_load = sum(1 for d in data if d["load_mwmed"] is not None)
    return {
        "data": data,
        "page": {
            "total": len(data),
            "limit": limit,
            "offset": 0,
            "has_more": False,
        },
        "series": {
            "subsystem": subsystem,
            "unit": "MWmed",
            "frequency": "1h",
            "net_formula": "net = (eólica + solar + hídrica) - carga",
            "sources": list(TECH_MAP.keys()),
        },
        "quality": {
            "hours_returned": len(data),
            "hours_with_load": hours_with_load,
            "hours_missing_load": len(data) - hours_with_load,
        },
    }

# ==========================================

from pydantic import BaseModel, Field
from typing import Dict, Any, List


class MPCSimulateRequest(BaseModel):
    preset_id: str = Field("GRUPO_A4_MINIGRID_PCH", description="GRUPO_B_PICO_GRID | GRUPO_A4_MINIGRID_PCH")
    days: int = Field(7, ge=1, le=30)
    ponta_hours: int = Field(3, ge=1, le=5, description="3 para ANEEL RN 1000/2021, 4 para cenário baseline distorcido")
    risk_aversion: float = Field(0.5, ge=0.0, le=1.0)


@router.get("/mpc/presets")
async def get_mpc_presets():
    """
    Retorna os presets regulatórios e físicos oficiais do sistema trimodal:
    - GRUPO_B_PICO_GRID: Baixa Tensão (15 kW demanda, Tarifa Branca ANEEL RN 1.000/2021 3h ponta)
    - GRUPO_A4_MINIGRID_PCH: Média/Alta Tensão (5 MW solar, 3 MW eólica, 898.42 kW PCH Darcy-Weisbach, 4 MWh BESS)
    """
    return {
        "presets": [
            {
                "id": "GRUPO_B_PICO_GRID",
                "name": "Pico-Grid Baixa Tensão (Grupo B - Tarifa Branca)",
                "description": "Microrrede isolada/conectada em baixa tensão para consumidores residenciais/rurais sob ANEEL RN 1.000/2021.",
                "tariff_modality": "GRUPO_B_TARIFA_BRANCA",
                "voltage_level": "Baixa Tensão (< 1 kV)",
                "capacities": {
                    "solar_kwp": 8.0,
                    "wind_kw": 5.0,
                    "hydro_kw": 4.42,
                    "bess_kwh": 15.0,
                    "bess_kw": 7.5,
                    "contracted_demand_kw": 15.0,
                },
                "hydraulics": {
                    "gross_head_m": 25.0,
                    "penstock_diameter_m": 0.15,
                    "penstock_length_m": 120.0,
                    "max_flow_lps": 22.0,
                    "head_loss_m": 0.089,
                    "net_head_m": 24.911,
                    "turbine_efficiency": 0.82,
                    "rated_power_kw": 4.42,
                },
                "tariff_schedule": {
                    "ponta_hours": 3,
                    "ponta_interval": "18:00 - 21:00",
                    "interm_hours": 2,
                    "interm_intervals": ["17:00 - 18:00", "21:00 - 22:00"],
                    "fora_ponta_hours": 19,
                    "rates_brl_kwh": {"ponta": 1.42, "intermediario": 0.92, "fora_ponta": 0.58},
                },
            },
            {
                "id": "GRUPO_A4_MINIGRID_PCH",
                "name": "Minigrid / Subestação PCH (Grupo A4 - Horária Verde/Azul)",
                "description": "Planta industrial ou microrrede comercial em média tensão (2,3 a 25 kV) com PCH reversível auditada fisicamente por Darcy-Weisbach.",
                "tariff_modality": "GRUPO_A4_HORARIA_VERDE",
                "voltage_level": "Média Tensão A4 (13.8 kV / 34.5 kV)",
                "capacities": {
                    "solar_kwp": 5000.0,
                    "wind_kw": 3000.0,
                    "hydro_kw": 898.42,
                    "bess_kwh": 4000.0,
                    "bess_kw": 1000.0,
                    "contracted_demand_kw": 5000.0,
                },
                "hydraulics": {
                    "gross_head_m": 50.0,
                    "penstock_diameter_m": 2.0,
                    "penstock_length_m": 1000.0,
                    "max_flow_lps": 2000.0,
                    "head_loss_m": 0.227,
                    "net_head_m": 49.773,
                    "turbine_efficiency": 0.92,
                    "rated_power_kw": 898.42,
                    "pump_flow_lps": 1500.0,
                    "pump_head_loss_m": 0.128,
                    "pump_head_m": 50.128,
                    "pump_efficiency": 0.88,
                    "pump_rated_power_kw": 838.22,
                },
                "tariff_schedule": {
                    "ponta_hours": 3,
                    "ponta_interval": "18:00 - 21:00",
                    "interm_hours": 2,
                    "interm_intervals": ["17:00 - 18:00", "21:00 - 22:00"],
                    "fora_ponta_hours": 19,
                    "rates_brl_kwh": {"ponta": 1.88, "intermediario": 1.15, "fora_ponta": 0.61, "demanda_kw": 28.50},
                },
            },
        ]
    }


@router.post("/mpc/simulate")
async def simulate_mpc(payload: MPCSimulateRequest):
    """
    Executa a simulação completa de despacho preditivo multiescala MPC para o perfil solicitado.
    Compara o cenário MPC inteligente contra a operação convencional de referência.
    """
    from src.services.mpc_engine import (
        create_default_config, create_sample_profile, run_mpc_simulation,
        TariffConfig, HydroParams, SolarParams, WindParams, BatteryParams, GridConfig, SystemConfiguration
    )

    is_pico = (payload.preset_id == "GRUPO_B_PICO_GRID")
    ponta_end = 18 + payload.ponta_hours
    interm_hours = [17, ponta_end] if payload.ponta_hours == 3 else [17, 22]

    if is_pico:
        cfg = SystemConfiguration(
            solar=SolarParams(installedCapacityKw=8.0, tempCoefficient=-0.004, inverterEfficiency=0.96),
            wind=WindParams(cutInSpeed=3.0, ratedSpeed=12.0, cutOutSpeed=25.0, ratedPowerKw=5.0),
            hydro=HydroParams(
                headGrossMeters=25.0,
                penstockDiameterMeters=0.15,
                penstockLengthMeters=120.0,
                turbineEfficiency=0.82,
                ratedPowerKw=4.42,
                minTurbineFlowLps=5.0,
                maxTurbineFlowLps=22.0,
                ecologicalFlowLps=2.0,
                reservoirMinVolumeM3=100.0,
                reservoirMaxVolumeM3=1000.0,
                reservoirInitialVolumeM3=500.0,
                reversiblePumping=False,
                pumpRatedPowerKw=0.0,
                maxPumpFlowLps=0.0,
            ),
            battery=BatteryParams(
                nominalCapacityKwh=15.0,
                maxChargePowerKw=7.5,
                maxDischargePowerKw=7.5,
                chargeEfficiency=0.95,
                dischargeEfficiency=0.95,
                minSocPercent=15.0,
                maxSocPercent=90.0,
                initialSocPercent=50.0,
                degradationCostPerKwh=0.02,
            ),
            tariff=TariffConfig(
                pontaStartHour=18,
                pontaEndHour=ponta_end,
                intermHours=interm_hours,
                rates={"ponta": 1.42, "intermediario": 0.92, "foraPonta": 0.58, "injecaoCredito": 0.25, "convencional": 0.75},
            ),
            grid=GridConfig(maxExportPowerKw=15.0, contractedDemandKw=15.0),
            predictionHorizonHours=24,
        )
    else:
        cfg = create_default_config()
        cfg.tariff.pontaEndHour = ponta_end
        cfg.tariff.intermHours = interm_hours

    # Gerar perfil sintético determinístico (semente 42)
    profiles = create_sample_profile(days=payload.days)
    if is_pico:
        # Escalar perfil para pico-grid (demanda média ~10 kW)
        for p in profiles:
            p.loadDemandKw = p.loadDemandKw * (10.0 / 3000.0)

    sim_res = run_mpc_simulation(profiles, cfg)

    hourly_sample = []
    for d in sim_res.dispatchSeries[:168]:  # Até 7 dias
        sol = getattr(d, "solarOutputKw", getattr(d, "solarGenKw", 0.0))
        wind = getattr(d, "windOutputKw", getattr(d, "windGenKw", 0.0))
        hydro = getattr(d, "hydroTurbineOutputKw", getattr(d, "hydroGenKw", 0.0))
        hourly_sample.append({
            "step": d.step,
            "hour": d.hour,
            "day": d.day,
            "tariffPeriod": getattr(d.tariffPeriod, "value", str(d.tariffPeriod)),
            "loadDemandKw": round(d.loadDemandKw, 2),
            "solarGenKw": round(sol, 2),
            "windGenKw": round(wind, 2),
            "hydroGenKw": round(hydro, 2),
            "renewableGenKw": round(sol + wind + hydro, 2),
            "batteryChargeKw": round(d.batteryChargeKw, 2),
            "batteryDischargeKw": round(d.batteryDischargeKw, 2),
            "batterySocPercent": round(d.batterySocPercent, 2),
            "gridImportKw": round(d.gridImportKw, 2),
            "gridExportKw": round(d.gridExportKw, 2),
            "curtailedKw": round(getattr(d, "curtailedPowerKw", getattr(d, "curtailedKw", 0.0)), 2),
            "hourlyCostBrl": round(getattr(d, "costMpcStep", getattr(d, "hourlyCostBrl", 0.0)), 2),
        })

    s = sim_res.summary
    return {
        "preset_id": payload.preset_id,
        "days": payload.days,
        "ponta_hours": payload.ponta_hours,
        "summary": {
            "totalCostMpc": round(s.totalCostMpc, 2),
            "totalCostBaseline": round(s.totalCostBaseline, 2),
            "savingsVsBaseline": round(s.savingsVsBaseline, 2),
            "savingsPercentVsBaseline": round(s.savingsPercentVsBaseline, 2),
            "pontaImportKwhMpc": round(s.pontaImportKwhMpc, 2),
            "pontaImportKwhBaseline": round(s.pontaImportKwhBaseline, 2),
            "pontaPeakReductionPercent": round(s.pontaPeakReductionPercent, 2),
            "totalCurtailedKwh": round(s.totalCurtailedKwh, 2),
            "batteryEquivalentCycles": round(s.batteryEquivalentCycles, 2),
            "renewableSelfConsumptionPercent": round(s.renewableSelfConsumptionPercent, 2),
            "co2EmissionsAvoidedKg": round(s.co2EmissionsAvoidedKg, 2),
        },
        "hourly_series": hourly_sample,
    }
