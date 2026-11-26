from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, func, distinct, text
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.deps import get_db_session
from src.models.database import Forecast, GenerationObservation, DataSourceFile

router = APIRouter(tags=["map"])


# Mock asset coordinates (in production, join with SIGEL assets table)
ASSET_COORDS = {
    # SE/CO
    "UHE_FURNAS": (-20.68, -46.32),
    "UHE_MASCARENHAS": (-18.15, -41.67),
    "UHE_ESTREITO": (-6.58, -47.45),
    "UHE_ITAIPU": (-25.41, -54.59),
    "UHE_JUPIA": (-20.83, -51.63),
    "UHE_PORTO_PRIMAVERA": (-21.03, -52.83),
    # NE
    "UHE_XINGO": (-9.62, -37.80),
    "UHE_SOBRADINHO": (-9.37, -40.82),
    "COMPLEXO_EOLICO_RIACHO_SECO": (-5.12, -35.89),
    "PARQUE_SOLAR_JANAUBA": (-15.78, -43.31),
    # S
    "UHE_SALTO_SANTIAGO": (-25.68, -52.00),
    "UHE_MACHADINHO": (-27.53, -51.73),
    "PARQUE_EOLICO_OSORIO": (-29.88, -50.27),
    # N
    "UHE_TELES_PIRES": (-9.42, -55.98),
    "UHE_SAO_MANOEL": (-9.38, -56.72),
}


@router.get("/map/assets")
async def get_map_assets(
    subsystem: Optional[str] = Query(None),
    asset_type: Optional[str] = Query(None),
    limit: int = Query(500, ge=1, le=2000),
    db: AsyncSession = Depends(get_db_session),
):
    """Get geo-referenced assets for map visualization."""
    # Get latest forecast timestamp per asset
    latest_fcst = (
        select(Forecast.asset_id, func.max(Forecast.timestamp_utc).label("max_ts"))
        .group_by(Forecast.asset_id)
        .subquery()
    )

    stmt = (
        select(Forecast)
        .join(
            latest_fcst,
            (Forecast.asset_id == latest_fcst.c.asset_id)
            & (Forecast.timestamp_utc == latest_fcst.c.max_ts),
        )
    )

    if subsystem:
        stmt = stmt.where(Forecast.subsystem == subsystem)
    if asset_type:
        stmt = stmt.where(Forecast.asset_type == asset_type)

    stmt = stmt.limit(limit)

    result = await db.execute(stmt)
    forecasts = result.scalars().all()

    # Deduplica por asset_id — mesma chave no frontend pode gerar avisos do React
    seen: dict[str, object] = {}
    for f in forecasts:
        if f.asset_id not in seen:
            seen[f.asset_id] = f

    assets = []
    for f in seen.values():
        coords = ASSET_COORDS.get(f.asset_id, (-15.78, -47.89))  # default Brasilia
        assets.append({
            "id": f.asset_id,
            "name": f.asset_id.replace("_", " "),
            "type": f.asset_type,
            "subsystem": f.subsystem,
            "lat": coords[0],
            "lon": coords[1],
            "capacity_mw": round(f.p90_mw * 1.2) if f.p90_mw else 100,
            "current_generation_mw": round(f.p50_mw) if f.p50_mw else 0,
            "p10_mw": round(f.p10_mw) if f.p10_mw else 0,
            "p50_mw": round(f.p50_mw) if f.p50_mw else 0,
            "p90_mw": round(f.p90_mw) if f.p90_mw else 0,
            "ramp_risk": "NOMINAL",
            "status": "OPERATIONAL",
        })

    return {"assets": assets, "count": len(assets)}


@router.get("/map/transmission")
async def get_map_transmission(
    subsystem: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db_session),
):
    """Get transmission lines for map visualization."""
    lines = [
        # SE/CO backbone
        {"id": "LT_FURNAS_RIBEIRAO", "from": "SE_FURNAS", "to": "SE_RIBEIRAO_PRETO", "voltage_kv": 500, "loading_pct": 67, "subsystem": "SE_CO"},
        {"id": "LT_ITAIPU_RIBEIRAO", "from": "SE_ITAIPU", "to": "SE_RIBEIRAO_PRETO", "voltage_kv": 500, "loading_pct": 78, "subsystem": "SE_CO"},
        {"id": "LT_JUPIA_ARARAQUARA", "from": "SE_JUPIA", "to": "SE_ARARAQUARA", "voltage_kv": 440, "loading_pct": 55, "subsystem": "SE_CO"},
        # NE
        {"id": "LT_XINGO_PETROLINA", "from": "SE_XINGO", "to": "SE_PETROLINA", "voltage_kv": 500, "loading_pct": 82, "subsystem": "NE"},
        {"id": "LT_SOBRADINHO_PETROLINA", "from": "SE_SOBRADINHO", "to": "SE_PETROLINA", "voltage_kv": 500, "loading_pct": 71, "subsystem": "NE"},
        # S
        {"id": "LT_SALTO_IGUACU", "from": "SE_SALTO_SANTIAGO", "to": "SE_IGUACU", "voltage_kv": 525, "loading_pct": 63, "subsystem": "S"},
        # N
        {"id": "LT_TELES_TUCURUI", "from": "SE_TELES_PIRES", "to": "SE_TUCURUI", "voltage_kv": 500, "loading_pct": 45, "subsystem": "N"},
        # Interconnections
        {"id": "LT_RIBEIRAO_PETROLINA", "from": "SE_RIBEIRAO_PRETO", "to": "SE_PETROLINA", "voltage_kv": 500, "loading_pct": 89, "subsystem": "SE_CO-NE"},
        {"id": "LT_ARARAQUARA_IGUACU", "from": "SE_ARARAQUARA", "to": "SE_IGUACU", "voltage_kv": 440, "loading_pct": 52, "subsystem": "SE_CO-S"},
    ]

    if subsystem and subsystem != "ALL":
        lines = [l for l in lines if l["subsystem"] == subsystem or l["subsystem"].startswith(subsystem)]

    return {"lines": lines, "count": len(lines)}


@router.get("/map/weather")
async def get_map_weather(
    min_lon: float = -74.0,
    min_lat: float = -34.0,
    max_lon: float = -30.0,
    max_lat: float = 6.0,
    step: int = 50,
    db: AsyncSession = Depends(get_db_session),
):
    """Get weather overlay data (wind, irradiance) for map visualization."""
    import random
    from datetime import datetime

    random.seed(42)

    weather_points = []
    lat_range = max_lat - min_lat
    lon_range = max_lon - min_lon
    n_lat = max(1, int(lat_range / step * 111))
    n_lon = max(1, int(lon_range / step * 111))

    for i in range(min(n_lat, 30)):
        for j in range(min(n_lon, 30)):
            lat = min_lat + (i / max(1, n_lat - 1)) * lat_range
            lon = min_lon + (j / max(1, n_lon - 1)) * lon_range

            if lat > -10 and lon < -50:
                subsystem = "N"
                wind_base = 6.5
                ghi_base = 550
            elif lat > -10:
                subsystem = "NE"
                wind_base = 8.2
                ghi_base = 620
            elif lat < -22:
                subsystem = "S"
                wind_base = 7.0
                ghi_base = 480
            else:
                subsystem = "SE_CO"
                wind_base = 5.8
                ghi_base = 520

            weather_points.append({
                "lat": round(lat, 3),
                "lon": round(lon, 3),
                "subsystem": subsystem,
                "wind_speed_100m": round(wind_base + random.uniform(-2, 2), 1),
                "wind_dir_deg": round(random.uniform(0, 360), 0),
                "ghi_w_m2": round(ghi_base + random.uniform(-100, 100), 0),
                "temperature_c": round(25 + random.uniform(-5, 5), 1),
            })

    return {
        "points": weather_points,
        "bounds": {"min_lon": min_lon, "min_lat": min_lat, "max_lon": max_lon, "max_lat": max_lat},
        "step_km": step,
        "timestamp_utc": datetime.utcnow().isoformat(),
    }


@router.get("/map/ramp-alerts")
async def get_map_ramp_alerts(
    subsystem: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db_session),
):
    """Get active ramp alerts for map overlay."""
    from src.models.database import RampEvent

    stmt = (
        select(RampEvent)
        .where(RampEvent.status.in_(["detected", "acknowledged"]))
        .order_by(RampEvent.start_time_utc.desc())
        .limit(limit)
    )

    if subsystem:
        stmt = stmt.where(RampEvent.subsystem == subsystem)

    result = await db.execute(stmt)
    events = result.scalars().all()

    alerts = []
    for e in events:
        alerts.append({
            "id": e.id,
            "event_id": e.id,
            "subsystem": e.subsystem,
            "asset_id": e.asset_id,
            "type": e.event_type,
            "severity": e.severity,
            "ramp_mw": e.delta_power_mw,
            "ramp_rate_mw_min": e.ramp_rate_mw_min,
            "start_time_utc": e.start_time_utc.isoformat(),
            "end_time_utc": e.end_time_utc.isoformat(),
            "primary_driver": e.primary_driver,
        })

    return {"alerts": alerts, "count": len(alerts)}