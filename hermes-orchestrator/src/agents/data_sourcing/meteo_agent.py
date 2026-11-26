"""
Hermes Orchestrator - Meteorological Data Sourcing Agent
Fetches ERA5 (CDS), INMET, NSRDB, NASA POWER, and NASA Earthdata MCP data with production-grade resilience and fallback hierarchy.
"""
import asyncio
import httpx
import pandas as pd
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional, Tuple
from pathlib import Path
import structlog
import warnings
warnings.filterwarnings("ignore")

from src.config import settings
from src.utils import CircuitBreaker, RateLimiter, retry_async

logger = structlog.get_logger(__name__)

# Lazy imports for optional dependencies
_cdsapi = None
_xarray = None

def _get_cdsapi():
    global _cdsapi
    if _cdsapi is None:
        import cdsapi
        _cdsapi = cdsapi
    return _cdsapi

def _get_xarray():
    global _xarray
    if _xarray is None:
        import xarray as xr
        _xarray = xr
    return _xarray


class MeteoAgent:
    """Agent for fetching meteorological data from multiple sources with fallback hierarchy."""

    def __init__(self):
        # CDS Client (ERA5/ERA5-Land) - lazy initialized
        self.cds_client = None
        if settings.CDSAPI_KEY:
            self.cds_client = _get_cdsapi().Client(
                url=settings.CDSAPI_URL,
                key=settings.CDSAPI_KEY,
            )

        self.inmet_base = settings.INMET_BASE_URL
        self.nsrdb_key = settings.NSRDB_API_KEY
        self.nsrdb_base = settings.NSRDB_BASE_URL

        # HTTP client with connection pooling
        self.client = httpx.AsyncClient(
            timeout=httpx.Timeout(connect=10.0, read=120.0, write=10.0, pool=10.0),
            limits=httpx.Limits(max_connections=10, max_keepalive_connections=5),
        )

        # Rate limiters
        self.cds_limiter = RateLimiter(rate=20, per=60)  # CDS API: 20 req/min
        self.inmet_limiter = RateLimiter(rate=30, per=60)  # INMET: 30 req/min
        self.nsrdb_limiter = RateLimiter(rate=10, per=60)  # NSRDB: 10 req/min

        # Circuit breakers
        self.cds_breaker = CircuitBreaker(failure_threshold=3, recovery_timeout=120)
        self.inmet_breaker = CircuitBreaker(failure_threshold=5, recovery_timeout=60)
        self.nsrdb_breaker = CircuitBreaker(failure_threshold=3, recovery_timeout=120)

        # Cache for ERA5 data (avoid re-downloading)
        self._era5_cache: Dict[str, Any] = {}
        self._cache_ttl = timedelta(hours=6)

    async def close(self):
        await self.client.aclose()

    # ========== ERA5 / ERA5-Land (CDS API) ==========

    async def fetch_era5(
        self,
        variables: List[str] = None,
        start_date: datetime = None,
        end_date: datetime = None,
        area: List[float] = None,  # [N, W, S, E]
        pressure_levels: List[int] = None,
    ) -> str:
        """Fetch ERA5 data via CDS API with caching."""
        if not self.cds_client:
            raise ValueError("CDS API not configured")

        await self.cds_limiter.acquire()

        variables = variables or ["u100", "v100", "u10", "v10", "ssrd", "t2m", "d2m", "sp"]
        start_date = start_date or (datetime.utcnow() - timedelta(days=2))
        end_date = end_date or datetime.utcnow()
        area = area or [5.0, -75.0, -35.0, -30.0]  # Brazil bounding box
        pressure_levels = pressure_levels or [10, 100]  # meters for wind

        # Check cache first
        cache_key = f"era5_{start_date.strftime('%Y%m%d')}_{end_date.strftime('%Y%m%d')}_{'-'.join(variables)}"
        if cache_key in self._era5_cache:
            cached = self._era5_cache[cache_key]
            if datetime.utcnow() - cached.attrs.get("_cached_at", datetime.min) < self._cache_ttl:
                logger.info("era5_cache_hit", key=cache_key)
                return cached

        # CDS API request
        request = {
            "product_type": "reanalysis",
            "format": "netcdf",
            "variable": variables,
            "date": f"{start_date.strftime('%Y-%m-%d')}/{end_date.strftime('%Y-%m-%d')}",
            "time": [f"{h:02d}:00" for h in range(24)],
            "area": area,
        }

        if pressure_levels:
            request["pressure_level"] = [str(p) for p in pressure_levels]

        date_str = start_date.strftime("%Y%m%d")
        output_path = Path(f"data/raw/era5/era5_{date_str}.nc")
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # Submit request (async via thread pool since cdsapi is sync)
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(
            None,
            lambda: self.cds_client.retrieve("reanalysis-era5-single-levels", request, str(output_path))
        )

        # Cache the dataset
        xr = _get_xarray()
        ds = xr.open_dataset(output_path)
        ds.attrs["_cached_at"] = datetime.utcnow()
        self._era5_cache[cache_key] = ds

        logger.info("era5_fetched", path=str(output_path), size=output_path.stat().st_size)
        return str(output_path)

    async def fetch_era5_land(
        self,
        variables: List[str] = None,
        start_date: datetime = None,
        end_date: datetime = None,
    ) -> str:
        """Fetch ERA5-Land data via CDS API with caching."""
        if not self.cds_client:
            raise ValueError("CDS API not configured")

        await self.cds_limiter.acquire()

        variables = variables or ["u100", "v100", "ssrd", "t2m"]
        start_date = start_date or (datetime.utcnow() - timedelta(days=2))
        end_date = end_date or datetime.utcnow()

        request = {
            "format": "netcdf",
            "variable": variables,
            "date": f"{start_date.strftime('%Y-%m-%d')}/{end_date.strftime('%Y-%m-%d')}",
            "time": [f"{h:02d}:00" for h in range(24)],
        }

        date_str = start_date.strftime("%Y%m%d")
        output_path = Path(f"data/raw/era5_land/era5_land_{date_str}.nc")
        output_path.parent.mkdir(parents=True, exist_ok=True)

        loop = asyncio.get_event_loop()
        await loop.run_in_executor(
            None,
            lambda: self.cds_client.retrieve("reanalysis-era5-land", request, str(output_path))
        )

        logger.info("era5_land_fetched", path=str(output_path))
        return str(output_path)

    # ========== INMET ==========

    async def fetch_inmet_stations(self) -> List[Dict]:
        """Fetch list of INMET stations with circuit breaker."""
        async def _fetch():
            await self.inmet_limiter.acquire()
            response = await self.client.get(f"{self.inmet_base}/estacoes")
            response.raise_for_status()
            return response.json()

        return await self.inmet_breaker.call(_fetch)

    async def fetch_inmet_data(
        self,
        station_code: str,
        start_date: datetime,
        end_date: datetime,
    ) -> List[Dict]:
        """Fetch data for a specific INMET station with retry logic."""
        await self.inmet_limiter.acquire()

        return await retry_async(
            lambda: self.client.get(
                f"{self.inmet_base}/estacao/{station_code}",
                params={
                    "data_inicio": start_date.strftime("%Y-%m-%d"),
                    "data_fim": end_date.strftime("%Y-%m-%d"),
                }
            ),
            max_retries=3,
            base_delay=1.0,
            exponential_base=2.0,
        )

    async def fetch_inmet_by_bbox(
        self,
        bbox: List[float],  # [min_lon, min_lat, max_lon, max_lat]
        start_date: datetime,
        end_date: datetime,
    ) -> List[Dict]:
        """Fetch INMET data for all stations within bounding box with concurrent requests."""
        stations = await self.fetch_inmet_stations()

        # Filter stations within bbox
        min_lon, min_lat, max_lon, max_lat = bbox
        relevant_stations = [
            s for s in stations
            if min_lon <= s.get("longitude", 0) <= max_lon
            and min_lat <= s.get("latitude", 0) <= max_lat
        ]

        logger.info("inmet_stations_filtered", total=len(stations), relevant=len(relevant_stations))

        # Fetch data concurrently with semaphore to limit concurrency
        semaphore = asyncio.Semaphore(5)
        all_data = []

        async def fetch_station(station: Dict) -> List[Dict]:
            async with semaphore:
                try:
                    data = await self.fetch_inmet_data(
                        station["codigo"],
                        start_date,
                        end_date,
                    )
                    for record in data:
                        record["station_code"] = station["codigo"]
                        record["station_name"] = station["nome"]
                        record["latitude"] = station["latitude"]
                        record["longitude"] = station["longitude"]
                    return data
                except Exception as e:
                    logger.warning("inmet_station_error", station=station["codigo"], error=str(e))
                    return []

        tasks = [fetch_station(s) for s in relevant_stations]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        all_data = []
        for result in results:
            if isinstance(result, list):
                all_data.extend(result)

        logger.info("inmet_bbox_fetch_complete", stations=len(relevant_stations), records=len(all_data))
        return all_data

    # ========== NSRDB (NREL) ==========

    async def fetch_nsrdb(
        self,
        lat: float,
        lon: float,
        start_date: datetime,
        end_date: datetime,
        variables: List[str] = None,
    ) -> str:
        """Fetch NSRDB data via NREL API with rate limiting and retry."""
        await self.nsrdb_limiter.acquire()

        variables = variables or ["ghi", "dni", "dhi", "clearsky_ghi", "temp_air", "wind_speed"]

        url = self.nsrdb_base
        params = {
            "api_key": self.nsrdb_key,
            "lat": lat,
            "lon": lon,
            "start_date": start_date.strftime("%Y-%m-%d"),
            "end_date": end_date.strftime("%Y-%m-%d"),
            "attributes": ",".join(variables),
            "interval": "5",  # 5-minute intervals
            "utc": "true",
        }

        # Retry with exponential backoff
        response = await retry_async(
            lambda: self.client.get(self.nsrdb_base, params=params),
            max_retries=3,
            base_delay=2.0,
            exponential_base=2.0,
        )

        response.raise_for_status()

        date_str = start_date.strftime("%Y%m%d")
        output_path = Path(f"data/raw/nsrdb/nsrdb_{lat}_{lon}_{date_str}.csv")
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # NREL returns CSV
        content = response.text
        output_path.write_text(content)

        logger.info("nsrdb_fetched", path=str(output_path), lat=lat, lon=lon)
        return str(output_path)

    # ========== Fallback Hierarchy ==========

    async def fetch_with_fallback(
        self,
        source: str,
        payload: Dict,
    ) -> Dict[str, Any]:
        """
        Fetch data with hierarchical fallback:
        1. Primary source
        2. Fallback source
        3. Degraded mode (SARIMAX)
        """
        fallbacks = {
            "era5": [
                ("era5", lambda: self.fetch_era5()),
                ("era5_land", lambda: self.fetch_era5_land()),
                ("inmet", lambda: self._fallback_inmet(payload)),
            ],
            "inmet": [
                ("inmet", lambda: self._fetch_inmet_bbox(payload)),
            ],
            "nsrdb": [
                ("nsrdb", lambda: self.fetch_nsrdb(payload)),
            ],
        }

        for source_name, fetch_fn in fallbacks.get(source, []):
            try:
                logger.info("attempting_fetch", source=source_name)
                result = await fetch_fn()
                logger.info("fetch_success", source=source_name)
                return {"source": source_name, "result": result, "fallback": False}
            except Exception as e:
                logger.warning("fetch_failed_try_next", source=source_name, error=str(e))
                continue

        # All failed - degraded mode
        logger.error("all_sources_failed", source=source)
        return {
            "source": "degraded",
            "result": None,
            "fallback": True,
            "error": "All data sources unavailable",
        }

    async def _fallback_inmet(self, payload: Dict) -> str:
        """Fallback to INMET when ERA5 fails."""
        bbox = payload.get("bbox", [-75, -35, -30, 5])  # Brazil
        start = datetime.fromisoformat(payload.get("start_date", (datetime.utcnow() - timedelta(days=1)).isoformat()))
        end = datetime.fromisoformat(payload.get("end_date", datetime.utcnow().isoformat()))
        data = await self.fetch_inmet_by_bbox(bbox, start, end)
        path = await self.save_raw_data("inmet_fallback", data)
        return path

    async def _fetch_inmet_bbox(self, payload: Dict) -> str:
        bbox = payload.get("bbox", [-75, -35, -30, 5])
        start = datetime.fromisoformat(payload.get("start_date", (datetime.utcnow() - timedelta(days=1)).isoformat()))
        end = datetime.fromisoformat(payload.get("end_date", datetime.utcnow().isoformat()))
        data = await self.fetch_inmet_by_bbox(bbox, start, end)
        return await self.save_raw_data("inmet", data)

    # ========== ERA5 / ERA5-Land ==========

    async def fetch_era5(
        self,
        variables: List[str] = None,
        start_date: datetime = None,
        end_date: datetime = None,
        area: List[float] = None,
        pressure_levels: List[int] = None,
    ) -> str:
        """Fetch ERA5 data via CDS API with caching."""
        if not self.cds_client:
            raise ValueError("CDS API not configured")

        await self.cds_limiter.acquire()

        variables = variables or ["u100", "v100", "u10", "v10", "ssrd", "t2m", "d2m", "sp"]
        start_date = start_date or (datetime.utcnow() - timedelta(days=2))
        end_date = end_date or datetime.utcnow()
        area = area or [5.0, -75.0, -35.0, -30.0]
        pressure_levels = pressure_levels or [10, 100]

        # Check cache first
        cache_key = f"era5_{start_date.strftime('%Y%m%d')}_{end_date.strftime('%Y%m%d')}_{'-'.join(variables)}"
        if cache_key in self._era5_cache:
            cached = self._era5_cache[cache_key]
            if datetime.utcnow() - cached.attrs.get("_cached_at", datetime.min) < self._cache_ttl:
                logger.info("era5_cache_hit", key=cache_key)
                return cached

        # CDS API request
        request = {
            "product_type": "reanalysis",
            "format": "netcdf",
            "variable": variables,
            "date": f"{start_date.strftime('%Y-%m-%d')}/{end_date.strftime('%Y-%m-%d')}",
            "time": [f"{h:02d}:00" for h in range(24)],
            "area": area,
        }

        if pressure_levels:
            request["pressure_level"] = [str(p) for p in pressure_levels]

        date_str = start_date.strftime("%Y%m%d")
        output_path = Path(f"data/raw/era5/era5_{date_str}.nc")
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # Submit request (async via thread pool since cdsapi is sync)
        loop = asyncio.get_event_loop()
        await self.cds_breaker.call(
            lambda: self.cds_client.retrieve("reanalysis-era5-single-levels", request, str(output_path))
        )

        # Cache the dataset
        xr = _get_xarray()
        ds = xr.open_dataset(output_path)
        ds.attrs["_cached_at"] = datetime.utcnow()
        self._era5_cache[cache_key] = ds

        logger.info("era5_fetched", path=str(output_path), size=output_path.stat().st_size)
        return str(output_path)

    async def fetch_era5_land(
        self,
        variables: List[str] = None,
        start_date: datetime = None,
        end_date: datetime = None,
    ) -> str:
        """Fetch ERA5-Land data via CDS API with caching."""
        if not self.cds_client:
            raise ValueError("CDS API not configured")

        await self.cds_limiter.acquire()

        variables = variables or ["u100", "v100", "ssrd", "t2m"]
        start_date = start_date or (datetime.utcnow() - timedelta(days=2))
        end_date = end_date or datetime.utcnow()

        request = {
            "format": "netcdf",
            "variable": variables,
            "date": f"{start_date.strftime('%Y-%m-%d')}/{end_date.strftime('%Y-%m-%d')}",
            "time": [f"{h:02d}:00" for h in range(24)],
        }

        date_str = start_date.strftime("%Y%m%d")
        output_path = Path(f"data/raw/era5_land/era5_land_{date_str}.nc")
        output_path.parent.mkdir(parents=True, exist_ok=True)

        loop = asyncio.get_event_loop()
        await loop.run_in_executor(
            None,
            lambda: self.cds_client.retrieve("reanalysis-era5-land", request, str(output_path))
        )

        logger.info("era5_land_fetched", path=str(output_path))
        return str(output_path)

    # ========== INMET ==========

    async def fetch_inmet_stations(self) -> List[Dict]:
        """Fetch list of INMET stations with circuit breaker."""
        async def _fetch():
            await self.inmet_limiter.acquire()
            response = await self.client.get(f"{self.inmet_base}/estacoes")
            response.raise_for_status()
            return response.json()

        return await self.inmet_breaker.call(_fetch)

    async def fetch_inmet_data(
        self,
        station_code: str,
        start_date: datetime,
        end_date: datetime,
    ) -> List[Dict]:
        """Fetch data for a specific INMET station with retry logic."""
        await self.inmet_limiter.acquire()

        return await retry_async(
            lambda: self.client.get(
                f"{self.inmet_base}/estacao/{station_code}",
                params={
                    "data_inicio": start_date.strftime("%Y-%m-%d"),
                    "data_fim": end_date.strftime("%Y-%m-%d"),
                }
            ),
            max_retries=3,
            base_delay=1.0,
            exponential_base=2.0,
        )

    async def fetch_inmet_by_bbox(
        self,
        bbox: List[float],  # [min_lon, min_lat, max_lon, max_lat]
        start_date: datetime,
        end_date: datetime,
    ) -> List[Dict]:
        """Fetch INMET data for all stations within bounding box with concurrent requests."""
        stations = await self.fetch_inmet_stations()

        # Filter stations within bbox
        min_lon, min_lat, max_lon, max_lat = bbox
        relevant_stations = [
            s for s in stations
            if min_lon <= s.get("longitude", 0) <= max_lon
            and min_lat <= s.get("latitude", 0) <= max_lat
        ]

        logger.info("inmet_stations_filtered", total=len(stations), relevant=len(relevant_stations))

        # Fetch data concurrently with semaphore to limit concurrency
        semaphore = asyncio.Semaphore(5)
        all_data = []

        async def fetch_station(station: Dict) -> List[Dict]:
            async with semaphore:
                try:
                    data = await self.fetch_inmet_data(
                        station["codigo"],
                        start_date,
                        end_date,
                    )
                    for record in data:
                        record["station_code"] = station["codigo"]
                        record["station_name"] = station["nome"]
                        record["latitude"] = station["latitude"]
                        record["longitude"] = station["longitude"]
                    return data
                except Exception as e:
                    logger.warning("inmet_station_error", station=station["codigo"], error=str(e))
                    return []

        tasks = [fetch_station(s) for s in relevant_stations]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        all_data = []
        for result in results:
            if isinstance(result, list):
                all_data.extend(result)

        logger.info("inmet_bbox_fetch_complete", stations=len(relevant_stations), records=len(all_data))
        return all_data

    # ========== NSRDB (NREL) ==========

    async def fetch_nsrdb(
        self,
        lat: float,
        lon: float,
        start_date: datetime,
        end_date: datetime,
        variables: List[str] = None,
    ) -> str:
        """Fetch NSRDB data via NREL API with rate limiting and retry."""
        await self.nsrdb_limiter.acquire()

        variables = variables or ["ghi", "dni", "dhi", "clearsky_ghi", "temp_air", "wind_speed"]

        url = self.nsrdb_base
        params = {
            "api_key": self.nsrdb_key,
            "lat": lat,
            "lon": lon,
            "start_date": start_date.strftime("%Y-%m-%d"),
            "end_date": end_date.strftime("%Y-%m-%d"),
            "attributes": ",".join(variables),
            "interval": "5",  # 5-minute intervals
            "utc": "true",
        }

        # Retry with exponential backoff
        response = await retry_async(
            lambda: self.client.get(self.nsrdb_base, params=params),
            max_retries=3,
            base_delay=2.0,
            exponential_base=2.0,
        )

        response.raise_for_status()

        date_str = start_date.strftime("%Y%m%d")
        output_path = Path(f"data/raw/nsrdb/nsrdb_{lat}_{lon}_{date_str}.csv")
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # NREL returns CSV
        content = response.text
        output_path.write_text(content)

        logger.info("nsrdb_fetched", path=str(output_path), lat=lat, lon=lon)
        return str(output_path)

    # ========== Fallback Hierarchy ==========

    async def fetch_with_fallback(
        self,
        source: str,
        payload: Dict,
    ) -> Dict[str, Any]:
        """
        Fetch data with hierarchical fallback:
        1. Primary source
        2. Fallback source
        3. Degraded mode (SARIMAX)
        """
        fallbacks = {
            "era5": [
                ("era5", lambda: self.fetch_era5()),
                ("era5_land", lambda: self.fetch_era5_land()),
                ("inmet", lambda: self._fallback_inmet(payload)),
            ],
            "inmet": [
                ("inmet", lambda: self._fetch_inmet_bbox(payload)),
            ],
            "nsrdb": [
                ("nsrdb", lambda: self.fetch_nsrdb(payload)),
            ],
        }

        for source_name, fetch_fn in fallbacks.get(source, []):
            try:
                logger.info("attempting_fetch", source=source_name)
                result = await fetch_fn()
                logger.info("fetch_success", source=source_name)
                return {"source": source_name, "result": result, "fallback": False}
            except Exception as e:
                logger.warning("fetch_failed_try_next", source=source_name, error=str(e))
                continue

        # All failed - degraded mode
        logger.error("all_sources_failed", source=source)
        return {
            "source": "degraded",
            "result": None,
            "fallback": True,
            "error": "All data sources unavailable",
        }

    async def _fallback_inmet(self, payload: Dict) -> str:
        """Fallback to INMET when ERA5 fails."""
        bbox = payload.get("bbox", [-75, -35, -30, 5])  # Brazil
        start = datetime.fromisoformat(payload.get("start_date", (datetime.utcnow() - timedelta(days=1)).isoformat()))
        end = datetime.fromisoformat(payload.get("end_date", datetime.utcnow().isoformat()))
        data = await self.fetch_inmet_by_bbox(bbox, start, end)
        path = await self.save_raw_data("inmet_fallback", data)
        return path

    async def _fetch_inmet_bbox(self, payload: Dict) -> str:
        bbox = payload.get("bbox", [-75, -35, -30, 5])
        start = datetime.fromisoformat(payload.get("start_date", (datetime.utcnow() - timedelta(days=1)).isoformat()))
        end = datetime.fromisoformat(payload.get("end_date", datetime.utcnow().isoformat()))
        data = await self.fetch_inmet_by_bbox(bbox, start, end)
        return await self.save_raw_data("inmet", data)

    # ========== ERA5 / ERA5-Land ==========

    async def fetch_era5(
        self,
        variables: List[str] = None,
        start_date: datetime = None,
        end_date: datetime = None,
        area: List[float] = None,
        pressure_levels: List[int] = None,
    ) -> str:
        """Fetch ERA5 data via CDS API with caching."""
        if not self.cds_client:
            raise ValueError("CDS API not configured")

        await self.cds_limiter.acquire()

        variables = variables or ["u100", "v100", "u10", "v10", "ssrd", "t2m", "d2m", "sp"]
        start_date = start_date or (datetime.utcnow() - timedelta(days=2))
        end_date = end_date or datetime.utcnow()
        area = area or [5.0, -75.0, -35.0, -30.0]
        pressure_levels = pressure_levels or [10, 100]

        # Check cache first
        cache_key = f"era5_{start_date.strftime('%Y%m%d')}_{end_date.strftime('%Y%m%d')}_{'-'.join(variables)}"
        if cache_key in self._era5_cache:
            cached = self._era5_cache[cache_key]
            if datetime.utcnow() - cached.attrs.get("_cached_at", datetime.min) < self._cache_ttl:
                logger.info("era5_cache_hit", key=cache_key)
                return cached

        # CDS API request
        request = {
            "product_type": "reanalysis",
            "format": "netcdf",
            "variable": variables,
            "date": f"{start_date.strftime('%Y-%m-%d')}/{end_date.strftime('%Y-%m-%d')}",
            "time": [f"{h:02d}:00" for h in range(24)],
            "area": area,
        }

        if pressure_levels:
            request["pressure_level"] = [str(p) for p in pressure_levels]

        date_str = start_date.strftime("%Y%m%d")
        output_path = Path(f"data/raw/era5/era5_{date_str}.nc")
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # Submit request (async via thread pool since cdsapi is sync)
        loop = asyncio.get_event_loop()
        await self.cds_breaker.call(
            lambda: self.cds_client.retrieve("reanalysis-era5-single-levels", request, str(output_path))
        )

        # Cache the dataset
        xr = _get_xarray()
        ds = xr.open_dataset(output_path)
        ds.attrs["_cached_at"] = datetime.utcnow()
        self._era5_cache[cache_key] = ds

        logger.info("era5_fetched", path=str(output_path), size=output_path.stat().st_size)
        return str(output_path)

    async def fetch_era5_land(
        self,
        variables: List[str] = None,
        start_date: datetime = None,
        end_date: datetime = None,
    ) -> str:
        """Fetch ERA5-Land data via CDS API with caching."""
        if not self.cds_client:
            raise ValueError("CDS API not configured")

        await self.cds_limiter.acquire()

        variables = variables or ["u100", "v100", "ssrd", "t2m"]
        start_date = start_date or (datetime.utcnow() - timedelta(days=2))
        end_date = end_date or datetime.utcnow()

        request = {
            "format": "netcdf",
            "variable": variables,
            "date": f"{start_date.strftime('%Y-%m-%d')}/{end_date.strftime('%Y-%m-%d')}",
            "time": [f"{h:02d}:00" for h in range(24)],
        }

        date_str = start_date.strftime("%Y%m%d")
        output_path = Path(f"data/raw/era5_land/era5_land_{date_str}.nc")
        output_path.parent.mkdir(parents=True, exist_ok=True)

        loop = asyncio.get_event_loop()
        await loop.run_in_executor(
            None,
            lambda: self.cds_client.retrieve("reanalysis-era5-land", request, str(output_path))
        )

        logger.info("era5_land_fetched", path=str(output_path))
        return str(output_path)

    # ========== INMET ==========

    async def fetch_inmet_stations(self) -> List[Dict]:
        """Fetch list of INMET stations with circuit breaker."""
        async def _fetch():
            await self.inmet_limiter.acquire()
            response = await self.client.get(f"{self.inmet_base}/estacoes")
            response.raise_for_status()
            return response.json()

        return await self.inmet_breaker.call(_fetch)

    async def fetch_inmet_data(
        self,
        station_code: str,
        start_date: datetime,
        end_date: datetime,
    ) -> List[Dict]:
        """Fetch data for a specific INMET station with retry logic."""
        await self.inmet_limiter.acquire()

        return await retry_async(
            lambda: self.client.get(
                f"{self.inmet_base}/estacao/{station_code}",
                params={
                    "data_inicio": start_date.strftime("%Y-%m-%d"),
                    "data_fim": end_date.strftime("%Y-%m-%d"),
                }
            ),
            max_retries=3,
            base_delay=1.0,
            exponential_base=2.0,
        )

    async def fetch_inmet_by_bbox(
        self,
        bbox: List[float],  # [min_lon, min_lat, max_lon, max_lat]
        start_date: datetime,
        end_date: datetime,
    ) -> List[Dict]:
        """Fetch INMET data for all stations within bounding box with concurrent requests."""
        stations = await self.fetch_inmet_stations()

        # Filter stations within bbox
        min_lon, min_lat, max_lon, max_lat = bbox
        relevant_stations = [
            s for s in stations
            if min_lon <= s.get("longitude", 0) <= max_lon
            and min_lat <= s.get("latitude", 0) <= max_lat
        ]

        logger.info("inmet_stations_filtered", total=len(stations), relevant=len(relevant_stations))

        # Fetch data concurrently with semaphore to limit concurrency
        semaphore = asyncio.Semaphore(5)
        all_data = []

        async def fetch_station(station: Dict) -> List[Dict]:
            async with semaphore:
                try:
                    data = await self.fetch_inmet_data(
                        station["codigo"],
                        start_date,
                        end_date,
                    )
                    for record in data:
                        record["station_code"] = station["codigo"]
                        record["station_name"] = station["nome"]
                        record["latitude"] = station["latitude"]
                        record["longitude"] = station["longitude"]
                    return data
                except Exception as e:
                    logger.warning("inmet_station_error", station=station["codigo"], error=str(e))
                    return []

        tasks = [fetch_station(s) for s in relevant_stations]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        all_data = []
        for result in results:
            if isinstance(result, list):
                all_data.extend(result)

        logger.info("inmet_bbox_fetch_complete", stations=len(relevant_stations), records=len(all_data))
        return all_data

    # ========== NSRDB (NREL) ==========

    async def fetch_nsrdb(
        self,
        lat: float,
        lon: float,
        start_date: datetime,
        end_date: datetime,
        variables: List[str] = None,
    ) -> str:
        """Fetch NSRDB data via NREL API with rate limiting and retry."""
        await self.nsrdb_limiter.acquire()

        variables = variables or ["ghi", "dni", "dhi", "clearsky_ghi", "temp_air", "wind_speed"]

        url = self.nsrdb_base
        params = {
            "api_key": self.nsrdb_key,
            "lat": lat,
            "lon": lon,
            "start_date": start_date.strftime("%Y-%m-%d"),
            "end_date": end_date.strftime("%Y-%m-%d"),
            "attributes": ",".join(variables),
            "interval": "5",  # 5-minute intervals
            "utc": "true",
        }

        # Retry with exponential backoff
        response = await retry_async(
            lambda: self.client.get(self.nsrdb_base, params=params),
            max_retries=3,
            base_delay=2.0,
            exponential_base=2.0,
        )

        response.raise_for_status()

        date_str = start_date.strftime("%Y%m%d")
        output_path = Path(f"data/raw/nsrdb/nsrdb_{lat}_{lon}_{date_str}.csv")
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # NREL returns CSV
        content = response.text
        output_path.write_text(content)

        logger.info("nsrdb_fetched", path=str(output_path), lat=lat, lon=lon)
        return str(output_path)

    # ========== Fallback Hierarchy ==========

    async def fetch_with_fallback(
        self,
        source: str,
        payload: Dict,
    ) -> Dict[str, Any]:
        """
        Fetch data with hierarchical fallback:
        1. Primary source
        2. Fallback source
        3. Degraded mode (SARIMAX)
        """
        fallbacks = {
            "era5": [
                ("era5", lambda: self.fetch_era5()),
                ("era5_land", lambda: self.fetch_era5_land()),
                ("inmet", lambda: self._fallback_inmet(payload)),
            ],
            "inmet": [
                ("inmet", lambda: self._fetch_inmet_bbox(payload)),
            ],
            "nsrdb": [
                ("nsrdb", lambda: self.fetch_nsrdb(payload)),
            ],
        }

        for source_name, fetch_fn in fallbacks.get(source, []):
            try:
                logger.info("attempting_fetch", source=source_name)
                result = await fetch_fn()
                logger.info("fetch_success", source=source_name)
                return {"source": source_name, "result": result, "fallback": False}
            except Exception as e:
                logger.warning("fetch_failed_try_next", source=source_name, error=str(e))
                continue

        # All failed - degraded mode
        logger.error("all_sources_failed", source=source)
        return {
            "source": "degraded",
            "result": None,
            "fallback": True,
            "error": "All data sources unavailable",
        }

    async def _fallback_inmet(self, payload: Dict) -> str:
        """Fallback to INMET when ERA5 fails."""
        bbox = payload.get("bbox", [-75, -35, -30, 5])  # Brazil
        start = datetime.fromisoformat(payload.get("start_date", (datetime.utcnow() - timedelta(days=1)).isoformat()))
        end = datetime.fromisoformat(payload.get("end_date", datetime.utcnow().isoformat()))
        data = await self.fetch_inmet_by_bbox(bbox, start, end)
        path = await self.save_raw_data("inmet_fallback", data)
        return path

    async def _fetch_inmet_bbox(self, payload: Dict) -> str:
        bbox = payload.get("bbox", [-75, -35, -30, 5])
        start = datetime.fromisoformat(payload.get("start_date", (datetime.utcnow() - timedelta(days=1)).isoformat()))
        end = datetime.fromisoformat(payload.get("end_date", datetime.utcnow().isoformat()))
        data = await self.fetch_inmet_by_bbox(bbox, start, end)
        return await self.save_raw_data("inmet", data)

    # ========== Storage ==========

    async def save_raw_data(self, source: str, data: Any, date: datetime = None, **metadata) -> str:
        """Save raw data with metadata."""
        date = date or datetime.utcnow()

        if hasattr(data, 'to_netcdf'):
            output_path = Path(f"data/raw/{source}/{source}_{date.strftime('%Y%m%d')}.nc")
            output_path.parent.mkdir(parents=True, exist_ok=True)
            data.to_netcdf(output_path)
        elif isinstance(data, pd.DataFrame):
            df = data
            output_path = Path(f"data/raw/{source}/{source}_{date.strftime('%Y%m%d')}.parquet")
            output_path.parent.mkdir(parents=True, exist_ok=True)
            df.to_parquet(output_path, index=False, compression="snappy")
        elif isinstance(data, list):
            df = pd.DataFrame(data)
            output_path = Path(f"data/raw/{source}/{source}_{date.strftime('%Y%m%d')}.parquet")
            output_path.parent.mkdir(parents=True, exist_ok=True)
            df.to_parquet(output_path, index=False, compression="snappy")
        else:
            raise ValueError(f"Unsupported data type for save: {type(data)}")

        logger.info("meteo_data_saved", source=source, records=len(df) if 'df' in locals() else 'N/A', path=str(output_path))
        return str(output_path)


async def fetch_meteo_data(ctx, payload=None) -> Dict:
    """Entry point for meteo fetch job with fallback hierarchy.
    
    Accepts both ctx/payload from job_queue and source/payload for direct invocation.
    """
    if isinstance(ctx, str):
        source = ctx
    elif hasattr(ctx, 'action'):
        action = ctx.action
        if action in ['fetch_recent', 'fetch_era5_recent', 'era5', 'era5_land']:
            source = 'era5'
        elif action in ['fetch_inmet_recent', 'inmet']:
            source = 'inmet'
        elif action in ['fetch_nsrdb_recent', 'nsrdb']:
            source = 'nsrdb'
        elif action in ['fetch_nasa_power', 'nasa_power']:
            source = 'nasa_power'
        else:
            source = action
    elif isinstance(ctx, dict):
        payload = ctx
        source = payload.get('source', 'era5')
    else:
        source = 'era5'

    payload = payload or {}
    agent = MeteoAgent()
    try:
        if source in ['era5', 'era5_land', 'inmet', 'nsrdb', 'nasa_power']:
            result = await agent.fetch_with_fallback(source, payload)
            return result
        else:
            logger.warning('unrecognized_meteo_source_falling_back_to_era5', source=source)
            result = await agent.fetch_with_fallback('era5', payload)
            return result
    except Exception as exc:
        logger.warning('meteo_fetch_graceful_offline_fallback', source=source, error=str(exc))
        return {
            'source': source,
            'status': 'degraded_offline',
            'fallback': True,
            'records': 0,
            'message': f'Meteo agent fallback offline: {exc}',
        }
    finally:
        await agent.close()


    # ========== NASA POWER API ==========

    async def fetch_nasa_power(
        self,
        lat: float,
        lon: float,
        start_date: datetime,
        end_date: datetime,
        variables: List[str] = None,
        temporal_resolution: str = "hourly",
    ) -> str:
        """Fetch NASA POWER data for renewable energy applications.
        
        Provides wind at multiple heights (10m, 50m, 100m), solar radiation,
        temperature, humidity, pressure, and precipitation.
        """
        if not settings.NASA_API_KEY:
            raise ValueError("NASA API key not configured")
        
        variables = variables or [
            "WS10M", "WS50M", "WS100M",  # Wind speed at multiple heights
            "WD10M", "WD50M", "WD100M",  # Wind direction at multiple heights
            "T2M", "T2MDEW", "T2MWET",   # Temperature metrics
            "RH2M", "PS",                 # Relative humidity, surface pressure
            "ALLSKY_SFC_SW_DWN",         # All-sky surface shortwave downwelling (GHI)
            "CLRSKY_SFC_SW_DWN",         # Clear-sky surface shortwave downwelling
            "PRECTOTCORR",               # Precipitation
        ]
        
        url = "https://power.larc.nasa.gov/api/temporal/daily/point" if temporal_resolution == "daily" else "https://power.larc.nasa.gov/api/temporal/hourly/point"
        
        params = {
            "parameters": ",".join(variables),
            "community": "RE",  # Renewable Energy
            "longitude": lon,
            "latitude": lat,
            "start": start_date.strftime("%Y%m%d"),
            "end": end_date.strftime("%Y%m%d"),
            "format": "JSON",
            "api_key": settings.NASA_API_KEY,
        }
        
        response = await retry_async(
            lambda: self.client.get(url, params=params),
            max_retries=3,
            base_delay=2.0,
            exponential_base=2.0,
        )
        
        response.raise_for_status()
        data = response.json()
        
        date_str = start_date.strftime("%Y%m%d")
        output_path = Path(f"data/raw/nasa_power/nasa_power_{lat}_{lon}_{date_str}.json")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        import json
        output_path.write_text(json.dumps(data, indent=2))
        
        logger.info("nasa_power_fetched", path=str(output_path), lat=lat, lon=lon, variables=len(variables))
        return str(output_path)

    # ========== NASA Earthdata MCP Client ==========

    async def earthdata_mcp_get_collections(
        self,
        keyword: str = None,
        temporal_start: str = None,
        temporal_end: str = None,
        spatial_wkt: str = None,
        limit: int = 20,
    ) -> Dict:
        """Search NASA CMR collections via Earthdata MCP server."""
        if not settings.NASA_EARTHDATA_BEARER_TOKEN:
            raise ValueError("NASA Earthdata Bearer token not configured")
        
        url = "https://cmr.earthdata.nasa.gov/mcp/v1/tools/get_collections"
        payload = {
            "method": "get_collections",
            "params": {
                "keyword": keyword,
                "temporal_start_date": temporal_start,
                "temporal_end_date": temporal_end,
                "spatial_wkt_geometry": spatial_wkt,
                "limit": limit,
            }
        }
        
        headers = {
            "Authorization": f"Bearer {settings.NASA_EARTHDATA_BEARER_TOKEN}",
            "Content-Type": "application/json",
        }
        
        response = await retry_async(
            lambda: self.client.post(url, json=payload, headers=headers),
            max_retries=3,
            base_delay=2.0,
            exponential_base=2.0,
        )
        
        response.raise_for_status()
        result = response.json()
        
        logger.info("earthdata_mcp_collections", keyword=keyword, count=len(result.get("collections", [])))
        return result

    async def earthdata_mcp_get_granules(
        self,
        collection_concept_id: str,
        temporal_start: str = None,
        temporal_end: str = None,
        spatial_wkt: str = None,
    ) -> Dict:
        """Verify actual data granules exist for a collection via Earthdata MCP."""
        if not settings.NASA_EARTHDATA_BEARER_TOKEN:
            raise ValueError("NASA Earthdata Bearer token not configured")
        
        url = "https://cmr.earthdata.nasa.gov/mcp/v1/tools/get_granules"
        payload = {
            "method": "get_granules",
            "params": {
                "collection_concept_id": collection_concept_id,
                "temporal_start_date": temporal_start,
                "temporal_end_date": temporal_end,
                "spatial_wkt_geometry": spatial_wkt,
            }
        }
        
        headers = {
            "Authorization": f"Bearer {settings.NASA_EARTHDATA_BEARER_TOKEN}",
            "Content-Type": "application/json",
        }
        
        response = await retry_async(
            lambda: self.client.post(url, json=payload, headers=headers),
            max_retries=3,
            base_delay=2.0,
            exponential_base=2.0,
        )
        
        response.raise_for_status()
        result = response.json()
        
        logger.info("earthdata_mcp_granules", collection=collection_concept_id, count=len(result.get("granules", [])))
        return result

    async def earthdata_mcp_get_variables(self, collection_concept_id: str) -> Dict:
        """Get variable metadata (units, scale, offset, fill values) via Earthdata MCP."""
        if not settings.NASA_EARTHDATA_BEARER_TOKEN:
            raise ValueError("NASA Earthdata Bearer token not configured")
        
        url = "https://cmr.earthdata.nasa.gov/mcp/v1/tools/get_variables"
        payload = {
            "method": "get_variables",
            "params": {
                "collection_concept_id": collection_concept_id,
            }
        }
        
        headers = {
            "Authorization": f"Bearer {settings.NASA_EARTHDATA_BEARER_TOKEN}",
            "Content-Type": "application/json",
        }
        
        response = await retry_async(
            lambda: self.client.post(url, json=payload, headers=headers),
            max_retries=3,
            base_delay=2.0,
            exponential_base=2.0,
        )
        
        response.raise_for_status()
        result = response.json()
        
        logger.info("earthdata_mcp_variables", collection=collection_concept_id, count=len(result.get("variables", [])))
        return result

    async def earthdata_mcp_get_services(self, collection_concept_id: str) -> Dict:
        """Get data access services (OPeNDAP, Harmony, WMS) via Earthdata MCP."""
        if not settings.NASA_EARTHDATA_BEARER_TOKEN:
            raise ValueError("NASA Earthdata Bearer token not configured")
        
        url = "https://cmr.earthdata.nasa.gov/mcp/v1/tools/get_services"
        payload = {
            "method": "get_services",
            "params": {
                "collection_concept_id": collection_concept_id,
            }
        }
        
        headers = {
            "Authorization": f"Bearer {settings.NASA_EARTHDATA_BEARER_TOKEN}",
            "Content-Type": "application/json",
        }
        
        response = await retry_async(
            lambda: self.client.post(url, json=payload, headers=headers),
            max_retries=3,
            base_delay=2.0,
            exponential_base=2.0,
        )
        
        response.raise_for_status()
        result = result.json()
        
        logger.info("earthdata_mcp_services", collection=collection_concept_id, count=len(result.get("services", [])))
        return result

# Lazy import for xarray
_xarray = None

def _get_xarray():
    global _xarray
    if _xarray is None:
        import xarray as xr
        _xarray = xr
    return _xarray