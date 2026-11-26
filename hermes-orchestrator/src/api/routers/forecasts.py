from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.deps import get_db_session
from src.models.database import Forecast, RampEvent, Recommendation, MPCRecommendation, GridBottleneck

router = APIRouter(tags=["forecasts"])


@router.get("/forecasts")
async def get_forecasts(
    subsystem: Optional[str] = Query(None),
    asset_id: Optional[str] = Query(None),
    asset_type: Optional[str] = Query(None),
    model: Optional[str] = Query(None),
    horizon: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=1000),
    db: AsyncSession = Depends(get_db_session),
):
    stmt = select(Forecast).order_by(Forecast.timestamp_utc.desc()).limit(limit)

    if subsystem:
        stmt = stmt.where(Forecast.subsystem == subsystem)
    if asset_id:
        stmt = stmt.where(Forecast.asset_id == asset_id)
    if asset_type:
        stmt = stmt.where(Forecast.asset_type == asset_type.upper())
    if model:
        stmt = stmt.where(Forecast.model == model)
    if horizon:
        stmt = stmt.where(Forecast.horizon == horizon)

    result = await db.execute(stmt)
    forecasts = result.scalars().all()

    return [
        {
            "id": f.id,
            "timestamp_utc": f.timestamp_utc.isoformat(),
            "asset_id": f.asset_id,
            "subsystem": f.subsystem,
            "asset_type": f.asset_type,
            "model": f.model,
            "horizon": f.horizon,
            "p10_mw": f.p10_mw,
            "p50_mw": f.p50_mw,
            "p90_mw": f.p90_mw,
            "quantile_loss": f.quantile_loss,
        }
        for f in forecasts
    ]


@router.get("/ramp-events")
async def get_ramp_events(
    subsystem: Optional[str] = Query(None),
    asset_id: Optional[str] = Query(None),
    asset_type: Optional[str] = Query(None),
    severity: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=1000),
    db: AsyncSession = Depends(get_db_session),
):
    stmt = select(RampEvent).order_by(RampEvent.start_time_utc.desc()).limit(limit)

    if subsystem:
        stmt = stmt.where(RampEvent.subsystem == subsystem)
    if asset_id:
        stmt = stmt.where(RampEvent.asset_id == asset_id)
    if asset_type:
        stmt = stmt.where(RampEvent.asset_id.like(f"%_{asset_type.upper()}_%"))
    if severity:
        stmt = stmt.where(RampEvent.severity == severity)

    result = await db.execute(stmt)
    events = result.scalars().all()

    return [
        {
            "id": e.id,
            "event_id": e.id,
            "subsystem": e.subsystem,
            "asset_id": e.asset_id,
            "start_time_utc": e.start_time_utc.isoformat(),
            "end_time_utc": e.end_time_utc.isoformat(),
            "ramp_mw": e.delta_power_mw,
            "ramp_rate_mw_min": e.ramp_rate_mw_min,
            "direction": "UP" if e.event_type in ("RAMP_UP", "UP") else "DOWN",
            "severity": e.severity,
            "detected_by": e.primary_driver or "sda",
        }
        for e in events
    ]


@router.get("/recommendations")
async def get_recommendations(
    ramp_event_id: Optional[str] = Query(None),
    asset_id: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=1000),
    db: AsyncSession = Depends(get_db_session),
):
    stmt = select(Recommendation).order_by(Recommendation.created_at.desc()).limit(limit)

    if ramp_event_id:
        stmt = stmt.where(Recommendation.ramp_event_id == ramp_event_id)
    if asset_id:
        stmt = stmt.where(Recommendation.asset_id == asset_id)

    result = await db.execute(stmt)
    recs = result.scalars().all()

    return [
        {
            "id": r.id,
            "ramp_event_id": r.ramp_event_id,
            "asset_id": r.asset_id,
            "action": r.action,
            "mw": r.mw,
            "response_time_min": r.response_time_min,
            "cost_estimate": r.cost_estimate,
            "confidence": r.confidence,
            "solver_status": r.status,
        }
        for r in recs
    ]


@router.get("/mpc/recommendations")
@router.get("/recommendations/mpc")
async def get_mpc_recommendations(
    limit: int = Query(100, ge=1, le=1000),
    db: AsyncSession = Depends(get_db_session),
):
    stmt = select(MPCRecommendation).order_by(MPCRecommendation.created_at.desc()).limit(limit)
    result = await db.execute(stmt)
    recs = result.scalars().all()

    return [
        {
            "id": r.id,
            "timestamp": r.timestamp.isoformat(),
            "horizon": r.horizon,
            "source": r.source,
            "battery_charge_kw": r.battery_charge_kw,
            "battery_charge_kw_p10": r.battery_charge_kw_p10,
            "battery_charge_kw_p90": r.battery_charge_kw_p90,
            "battery_discharge_kw": r.battery_discharge_kw,
            "hydro_turbine_flow_lps": r.hydro_turbine_flow_lps,
            "hydro_pump_power_kw": r.hydro_pump_power_kw,
            "grid_import_kw": r.grid_import_kw,
            "grid_import_kw_p10": r.grid_import_kw_p10,
            "grid_import_kw_p90": r.grid_import_kw_p90,
            "grid_export_kw": r.grid_export_kw,
            "expected_cost": r.expected_cost,
            "cost_cvar_95": r.cost_cvar_95,
            "cost_std": r.cost_std,
            "deterministic_cost": r.deterministic_cost,
            "savings_vs_baseline": r.savings_vs_baseline,
            "savings_vs_conventional": r.savings_vs_conventional,
            "savings_percent_vs_baseline": r.savings_percent_vs_baseline,
            "prediction_horizon_hours": r.prediction_horizon_hours,
            "num_scenarios": r.num_scenarios,
            "risk_aversion": r.risk_aversion,
            "confidence": r.confidence,
            "num_scenarios_used": r.num_scenarios_used,
            "computation_time_seconds": r.computation_time_seconds,
            "actions_json": r.actions_json,
            "created_at": r.created_at.isoformat(),
        }
        for r in recs
    ]


@router.get("/bottlenecks")
async def get_bottlenecks(
    subsystem: Optional[str] = Query(None),
    severity: Optional[str] = Query(None),
    scenario: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=1000),
    db: AsyncSession = Depends(get_db_session),
):
    stmt = select(GridBottleneck).order_by(GridBottleneck.created_at.desc()).limit(limit)

    if subsystem:
        stmt = stmt.where(GridBottleneck.subsystem == subsystem)
    if severity:
        stmt = stmt.where(GridBottleneck.severity == severity)
    if scenario:
        stmt = stmt.where(GridBottleneck.scenario == scenario)

    result = await db.execute(stmt)
    bottlenecks = result.scalars().all()

    return [
        {
            "id": b.id,
            "element_id": b.element_id,
            "element_type": b.element_type,
            "voltage_kv": b.voltage_kv,
            "loading_pct": b.loading_pct,
            "contingency_element": b.contingency_element,
            "severity": b.severity,
            "subsystem": b.subsystem,
            "forecast_timestamp": b.forecast_timestamp.isoformat(),
            "scenario": b.scenario,
        }
        for b in bottlenecks
    ]
