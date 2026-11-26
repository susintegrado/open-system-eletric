"""
Hermes Orchestrator - Massive Meteo Ingestion (NASA POWER + INMET fallback)
Coleta vento/solar/T2M histórico via NASA POWER (sem chave, ilimitado) + tenta INMET BDMEP zip.
Salva em data/raw/nasa_power/ e data/raw/inmet/ como parquet/JSON.
"""
import asyncio
import json
import logging
import os
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_POWER = PROJECT_ROOT / "data" / "raw" / "nasa_power"
RAW_INMET = PROJECT_ROOT / "data" / "raw" / "inmet"

# Área dos ativos (mockGeoAssets)
ASSET_BBOX = {
    "lat_min": -25.41, "lat_max": -3.83,
    "lon_min": -54.59, "lon_max": -37.79,
}
# Pontos de amostra dentro da área (grid ~2 graus para reduzir volume e cobrir NE/SE/S/N)
SAMPLE_POINTS = [
    {"lat": -9.62, "lon": -37.79, "name": "XINGO"},      # NE hydro
    {"lat": -13.25, "lon": -43.44, "name": "SOLAR_NE"},   # NE solar
    {"lat": -9.38, "lon": -40.50, "name": "EOLICO_NE"},   # NE wind
    {"lat": -24.49, "lon": -47.84, "name": "BESS_SE"},    # SE/CO BESS
    {"lat": -25.41, "lon": -54.59, "name": "ITAIPU_S"},   # S hydro
    {"lat": -3.83, "lon": -49.68, "name": "TUCURUI_N"},   # N hydro
]

NASA_DAILY_VARS = "WS10M,WS50M,WD10M,WD50M,T2M,RH2M,ALLSKY_SFC_SW_DWN,CLRSKY_SFC_SW_DWN,PRECTOTCORR,PS"
NASA_HOURLY_VARS = "WS10M,WS50M,WD10M,WD50M,T2M,RH2M,ALLSKY_SFC_SW_DWN,CLRSKY_SFC_SW_DWN,PS"

BASE_DAILY = "https://power.larc.nasa.gov/api/temporal/daily/point"
BASE_HOURLY = "https://power.larc.nasa.gov/api/temporal/hourly/point"

async def fetch_url(session_sem, url: str, params: Dict[str, str], out_path: Path, max_retries: int = 3) -> bool:
    """Fetch with semaphore, retry, timeout."""
    async with session_sem:
        full_url = url + "?" + urllib.parse.urlencode(params)
        for attempt in range(max_retries):
            try:
                req = urllib.request.Request(full_url, headers={"User-Agent": "Hermes-Orchestrator/1.0"})
                with urllib.request.urlopen(req, timeout=120) as r:
                    data = r.read()
                out_path.parent.mkdir(parents=True, exist_ok=True)
                out_path.write_bytes(data)
                return True
            except urllib.error.HTTPError as e:
                if e.code == 429:
                    wait = 2 ** attempt * 5
                    logger.warning(f"Rate limited {url}, wait {wait}s")
                    await asyncio.sleep(wait)
                elif e.code >= 500:
                    await asyncio.sleep(2 ** attempt)
                else:
                    logger.error(f"HTTP {e.code} {url}: {e.read()[:200]}")
                    return False
            except Exception as e:
                logger.warning(f"Attempt {attempt+1} failed {url}: {e}")
                await asyncio.sleep(2 ** attempt)
        return False

def parse_nasa_json(json_bytes: bytes, point_name: str, temporal: str) -> List[Dict[str, Any]]:
    """Parse NASA POWER JSON to flat records."""
    data = json.loads(json_bytes)
    props = data.get("properties", {})
    params = props.get("parameter", {})
    records = []
    # each param has dict date_str -> value
    dates = set()
    for pname, pvals in params.items():
        dates.update(pvals.keys())
    for d in sorted(dates):
        rec = {
            "point": point_name,
            "datetime": d if temporal == "hourly" else d + "00",  # daily at 00:00
            "temporal": temporal,
        }
        for pname, pvals in params.items():
            val = pvals.get(d)
            if val is not None and val != -999:
                rec[pname.lower()] = val
        if len(rec) > 3:
            records.append(rec)
    return records

async def collect_nasa_power():
    logger.info("=== NASA POWER collection ===")
    sem = asyncio.Semaphore(3)  # NASA POWER não tem rate limit público, mas seja gentil

    # 1) DAILY 1998-2026 (28 years) — single request per point covers all
    logger.info("Daily 1998-2026...")
    daily_tasks = []
    for pt in SAMPLE_POINTS:
        params = {
            "parameters": NASA_DAILY_VARS,
            "community": "RE",
            "longitude": str(pt["lon"]),
            "latitude": str(pt["lat"]),
            "start": "19980101",
            "end": datetime.utcnow().strftime("%Y%m%d"),
            "format": "JSON",
        }
        out = RAW_POWER / f"daily_{pt['name']}_{pt['lat']}_{pt['lon']}.json"
        daily_tasks.append(fetch_url(sem, BASE_DAILY, params, out))

    results = await asyncio.gather(*daily_tasks)
    ok = sum(results)
    logger.info(f"Daily: {ok}/{len(daily_tasks)} points OK")

    # Parse and consolidate daily
    all_daily = []
    for pt in SAMPLE_POINTS:
        f = RAW_POWER / f"daily_{pt['name']}_{pt['lat']}_{pt['lon']}.json"
        if f.exists():
            recs = parse_nasa_json(f.read_bytes(), pt["name"], "daily")
            all_daily.extend(recs)
            logger.info(f"  {pt['name']}: {len(recs)} daily records")
    if all_daily:
        df = pd.DataFrame(all_daily)
        df["datetime"] = pd.to_datetime(df["datetime"], format="%Y%m%d%H")
        outp = RAW_POWER / f"nasa_power_daily_1998_{datetime.utcnow().year}.parquet"
        df.to_parquet(outp, index=False, compression="snappy")
        logger.info(f"Consolidated daily -> {outp} ({len(df)} rows)")

    # 2) HOURLY 2023-2026 (4 years) — split per year per point to avoid huge requests
    logger.info("Hourly 2023-2026...")
    hourly_tasks = []
    for year in [2023, 2024, 2025, 2026]:
        for pt in SAMPLE_POINTS:
            params = {
                "parameters": NASA_HOURLY_VARS,
                "community": "RE",
                "longitude": str(pt["lon"]),
                "latitude": str(pt["lat"]),
                "start": f"{year}0101",
                "end": f"{year}1231",
                "format": "JSON",
            }
            out = RAW_POWER / f"hourly_{year}_{pt['name']}_{pt['lat']}_{pt['lon']}.json"
            hourly_tasks.append(fetch_url(sem, BASE_HOURLY, params, out))

    results = await asyncio.gather(*hourly_tasks)
    ok = sum(results)
    logger.info(f"Hourly: {ok}/{len(hourly_tasks)} requests OK")

    # Parse and consolidate hourly
    all_hourly = []
    for year in [2023, 2024, 2025, 2026]:
        for pt in SAMPLE_POINTS:
            f = RAW_POWER / f"hourly_{year}_{pt['name']}_{pt['lat']}_{pt['lon']}.json"
            if f.exists():
                recs = parse_nasa_json(f.read_bytes(), pt["name"], "hourly")
                all_hourly.extend(recs)
    if all_hourly:
        df = pd.DataFrame(all_hourly)
        df["datetime"] = pd.to_datetime(df["datetime"], format="%Y%m%d%H")
        outp = RAW_POWER / f"nasa_power_hourly_2023_2026.parquet"
        df.to_parquet(outp, index=False, compression="snappy")
        logger.info(f"Consolidated hourly -> {outp} ({len(df)} rows)")

async def collect_inmet_bdmep():
    """Try INMET BDMEP annual zip files (more reliable than API)."""
    logger.info("=== INMET BDMEP collection ===")
    RAW_INMET.mkdir(parents=True, exist_ok=True)
    # BDMEP provides annual zip per year for all automatic stations
    # URL pattern: https://portal.inmet.gov.br/dadoshistoricos/2023.zip (example)
    base = "https://portal.inmet.gov.br/dadoshistoricos"
    sem = asyncio.Semaphore(2)
    tasks = []
    for year in range(2007, datetime.utcnow().year + 1):
        url = f"{base}/{year}.zip"
        out = RAW_INMET / f"inmet_bdmep_{year}.zip"
        if out.exists() and out.stat().st_size > 1000:
            logger.info(f"  {year}: exists")
            continue
        tasks.append(fetch_url(sem, url, {}, out, max_retries=2))
    if tasks:
        results = await asyncio.gather(*tasks)
        ok = sum(results)
        logger.info(f"INMET BDMEP: {ok}/{len(tasks)} years downloaded")
    else:
        logger.info("INMET BDMEP: all years already present")

async def main():
    start = datetime.utcnow()
    await collect_nasa_power()
    await collect_inmet_bdmep()
    logger.info(f"=== METEO INGESTION COMPLETE in {datetime.utcnow() - start} ===")

if __name__ == "__main__":
    asyncio.run(main())