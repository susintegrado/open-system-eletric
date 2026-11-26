"""
Hermes Orchestrator - SIGEL/ANEEL Data Sourcing Agent
Fetches geospatial data from ANEEL/SIGEL with production-grade resilience.
"""
import asyncio
import httpx
import pandas as pd
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional, Tuple
from pathlib import Path
import structlog
import warnings
warnings.filterwarnings("ignore", category=UserWarning)

from src.config import settings
from src.utils import CircuitBreaker, RateLimiter, retry_async

logger = structlog.get_logger(__name__)

# Lazy imports for optional dependencies
_geopandas = None
_shapely = None
_pyproj = None

def _get_geopandas():
    global _geopandas
    if _geopandas is None:
        import geopandas as gpd
        _geopandas = gpd
    return _geopandas

def _get_shapely():
    global _shapely
    if _shapely is None:
        from shapely.geometry import box, mapping
        _shapely = {"box": box, "mapping": mapping}
    return _shapely

def _get_pyproj():
    global _pyproj
    if _pyproj is None:
        from pyproj import Transformer
        _pyproj = {"Transformer": Transformer}
    return _pyproj


# SIGEL Layer configurations
SIGEL_LAYERS = {
    "usinas_ufv": {
        "typename": "sigel:usinas_ufv",
        "id_field": "ceg",
        "name_field": "nom_usina",
        "asset_type": "SOLAR",
    },
    "usinas_eol": {
        "typename": "sigel:usinas_eol",
        "id_field": "ceg",
        "name_field": "nom_usina",
        "asset_type": "WIND",
    },
    "usinas_uhe": {
        "typename": "sigel:usinas_uhe",
        "id_field": "ceg",
        "name_field": "nom_usina",
        "asset_type": "HYDRO",
    },
    "usinas_bess": {
        "typename": "sigel:usinas_bess",
        "id_field": "ceg",
        "name_field": "nom_usina",
        "asset_type": "BESS",
    },
    "linhas_transmissao": {
        "typename": "sigel:linhas_transmissao",
        "id_field": "cod_linha",
        "name_field": "nom_linha",
        "asset_type": "TRANSMISSION",
    },
    "subestacoes": {
        "typename": "sigel:subestacoes",
        "id_field": "cod_subest",
        "name_field": "nom_subest",
        "asset_type": "SUBSTATION",
    },
}

# Brazil bounding box in WGS84
BRAZIL_BBOX = [-75.0, -35.0, -30.0, 5.0]  # [min_lon, min_lat, max_lon, max_lat]


class SIGELAgent:
    """Agent for fetching geospatial data from SIGEL/ANEEL with production-grade resilience."""

    def __init__(self):
        self.wfs_url = settings.sigel_wfs_url
        self.wms_url = settings.sigel_wms_url
        self.client = httpx.AsyncClient(
            timeout=httpx.Timeout(connect=10.0, read=120.0, write=10.0, pool=10.0),
            limits=httpx.Limits(max_connections=5, max_keepalive_connections=2),
        )

        # Rate limiter (SIGEL WFS: conservative)
        self.wfs_limiter = RateLimiter(rate=10, per=60)

        # Circuit breaker
        self.wfs_breaker = CircuitBreaker(failure_threshold=3, recovery_timeout=120)

        # Transformer for CRS conversion (SIRGAS 2000 -> WGS84) - lazy
        self._transformer = None

    def _get_transformer(self):
        if self._transformer is None:
            Transformer = _get_pyproj()["Transformer"]
            self._transformer = Transformer.from_crs("EPSG:4674", "EPSG:4326", always_xy=True)
        return self._transformer

    async def close(self):
        await self.client.aclose()

    # ========== WFS Feature Fetching with Pagination ==========

    async def fetch_wfs_layer(
        self,
        layer_key: str,
        bbox: List[float] = None,
        max_features: int = 50000,
    ) -> Any:
        """
        Fetch a WFS layer as GeoDataFrame with pagination support.
        Handles large datasets by paginating through results.
        """
        gpd = _get_geopandas()
        layer_config = SIGEL_LAYERS.get(layer_key)
        if not layer_config:
            raise ValueError(f"Unknown layer key: {layer_key}")

        typename = layer_config["typename"]
        await self.wfs_limiter.acquire()

        all_features = []
        start_index = 0
        page_size = 10000  # WFS page size

        while True:
            await self.wfs_limiter.acquire()

            params = {
                "service": "WFS",
                "version": "2.0.0",
                "request": "GetFeature",
                "typename": typename,
                "outputFormat": "application/json",
                "count": page_size,
                "startIndex": start_index,
            }

            if bbox:
                min_lon, min_lat, max_lon, max_lat = bbox
                params["bbox"] = f"{min_lon},{min_lat},{max_lon},{max_lat},urn:ogc:def:crs:EPSG::4326"

            # Retry with circuit breaker
            response = await self.wfs_breaker.call(
                self._fetch_wfs_page, self.client, self.wfs_url, params
            )

            response.raise_for_status()

            # Parse GeoJSON
            geojson = response.json()
            features = geojson.get("features", [])

            if not features:
                break

            # Convert to GeoDataFrame
            gdf = gpd.GeoDataFrame.from_features(features)
            gdf.set_crs(epsg=4326, inplace=True)

            all_features.append(gdf)

            if len(features) < page_size:
                break

            start_index += page_size

            logger.debug("wfs_page_fetched", typename=typename, page=start_index//page_size, features=len(features))

        if not all_features:
            logger.warning("wfs_empty_result", typename=typename)
            return gpd.GeoDataFrame(columns=["geometry"], crs="EPSG:4326")

        # Combine all pages
        combined = gpd.GeoDataFrame(pd.concat(all_features, ignore_index=True), crs="EPSG:4326")
        return combined

    async def _fetch_wfs_page(self, client: httpx.AsyncClient, url: str, params: Dict) -> httpx.Response:
        """Fetch a single WFS page with retry logic."""
        return await retry_async(
            lambda: client.get(url, params=params),
            max_retries=3,
            base_delay=2.0,
            exponential_base=2.0,
        )

    # ========== Specific Layers ==========

    async def fetch_usinas_ufv(self, bbox: List[float] = None) -> Any:
        """Fetch UFV (solar) plants."""
        return await self.fetch_wfs_layer("usinas_ufv", bbox)

    async def fetch_usinas_eol(self, bbox: List[float] = None) -> Any:
        """Fetch EOL (wind) plants."""
        return await self.fetch_wfs_layer("usinas_eol", bbox)

    async def fetch_usinas_uhe(self, bbox: List[float] = None) -> Any:
        """Fetch UHE (hydro) plants."""
        return await self.fetch_wfs_layer("usinas_uhe", bbox)

    async def fetch_usinas_bess(self, bbox: List[float] = None) -> Any:
        """Fetch BESS plants."""
        return await self.fetch_wfs_layer("usinas_bess", bbox)

    async def fetch_linhas_transmissao(self, bbox: List[float] = None) -> Any:
        """Fetch transmission lines."""
        return await self.fetch_wfs_layer("linhas_transmissao", bbox)

    async def fetch_subestacoes(self, bbox: List[float] = None) -> Any:
        """Fetch substations."""
        return await self.fetch_wfs_layer("subestacoes", bbox)

    # ========== Data Enrichment ==========

    def _enrich_asset_data(self, gdf: Any, layer_key: str) -> Any:
        """Enrich asset data with computed fields."""
        if len(gdf) == 0:
            return gdf

        config = SIGEL_LAYERS[layer_key]
        gdf = gdf.copy()

        # Add asset type
        gdf["asset_type"] = config["asset_type"]

        # Ensure standard fields
        if "capacity_mw" not in gdf.columns and "pot_inst" in gdf.columns:
            gdf["capacity_mw"] = pd.to_numeric(gdf["pot_inst"], errors="coerce")

        # Add metadata
        gdf["_synced_at"] = datetime.utcnow()
        gdf["_layer"] = layer_key

        # Compute centroid for point layers
        if gdf.geometry.geom_type.iloc[0] in ["Point", "MultiPoint"]:
            gdf["centroid_lon"] = gdf.geometry.x
            gdf["centroid_lat"] = gdf.geometry.y
        else:
            # For lines/polygons, use centroid
            gdf["centroid_lon"] = gdf.geometry.centroid.x
            gdf["centroid_lat"] = gdf.geometry.centroid.y

        return gdf

    # ========== Full Sync with Incremental Support ==========

    async def full_sync(
        self,
        bbox: List[float] = None,
        incremental: bool = False,
        since: datetime = None,
    ) -> Dict[str, str]:
        """
        Fetch all layers and save as GeoParquet.
        
        Args:
            bbox: Bounding box [min_lon, min_lat, max_lon, max_lat]
            incremental: If True, only fetch features updated since 'since'
            since: Timestamp for incremental sync
        """
        bbox = bbox or BRAZIL_BBOX
        layers_to_fetch = list(SIGEL_LAYERS.keys())

        saved = {}
        date = datetime.utcnow()
        date_str = date.strftime("%Y%m%d_%H%M%S")

        # Process layers with concurrency control
        semaphore = asyncio.Semaphore(3)

        async def fetch_and_save(layer_key: str) -> Tuple[str, str]:
            async with semaphore:
                try:
                    gdf = await self.fetch_wfs_layer(layer_key, bbox)
                    gdf = self._enrich_asset_data(gdf, layer_key)

                    if len(gdf) == 0:
                        logger.warning("sigel_empty_layer", layer=layer_key)
                        return layer_key, ""

                    # Ensure CRS
                    if gdf.crs is None:
                        gdf.set_crs(epsg=4674, inplace=True)  # SIRGAS 2000
                    elif gdf.crs.to_epsg() != 4326:
                        gdf = gdf.to_crs(epsg=4326)

                    # Save as GeoParquet with metadata
                    output_path = Path(f"data/raw/sigel/{layer_key}/{layer_key}_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.parquet")
                    output_path.parent.mkdir(parents=True, exist_ok=True)

                    # Add metadata columns
                    gdf["_synced_at"] = datetime.utcnow()
                    gdf["_layer"] = layer_key
                    gdf["_source_crs"] = str(gdf.crs) if gdf.crs else "unknown"

                    # Save as GeoParquet with snappy compression
                    gdf.to_parquet(output_path, index=False, compression="snappy")

                    logger.info("sigel_layer_saved", layer=layer_key, records=len(gdf), path=str(output_path))
                    return layer_key, str(output_path)

                except Exception as e:
                    logger.error("sigel_layer_failed", layer=layer_key, error=str(e))
                    raise

        # Execute all layers concurrently
        tasks = [fetch_and_save(key) for layer_key in layers_to_fetch]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        saved = {}
        for result in results:
            if isinstance(result, tuple):
                saved[result[0]] = result[1]
            elif isinstance(result, Exception):
                logger.error("sigel_sync_failed", error=str(result))

        return saved

    # ========== Incremental Sync ==========

    async def incremental_sync(
        self,
        layer_key: str,
        since: datetime,
        bbox: List[float] = None,
    ) -> Any:
        """
        Fetch only features modified since timestamp.
        Note: Requires SIGEL to support filter by timestamp (WFS 2.0).
        """
        gpd = _get_geopandas()
        # This would require SIGEL to support CQL_FILTER or similar
        # For now, fetch full layer and filter locally
        gdf = await self.fetch_wfs_layer(layer_key, bbox)

        # Filter by update timestamp if available
        timestamp_fields = ["data_atualizacao", "data_alteracao", "updated_at", "dt_atualiz"]
        timestamp_field = next((f for f in timestamp_fields if f in gdf.columns), None)

        if timestamp_field:
            gdf[timestamp_field] = pd.to_datetime(gdf[timestamp_field], utc=True, errors="coerce")
            gdf = gdf[gdf[timestamp_field] > since]

        return gdf


async def fetch_sigel_data(payload: Dict) -> Dict:
    """Entry point for SIGEL fetch job."""
    agent = SIGELAgent()
    try:
        bbox = payload.get("bbox")  # [min_lon, min_lat, max_lon, max_lat]
        incremental = payload.get("incremental", False)
        since = payload.get("since")

        if since:
            since = datetime.fromisoformat(since)

        if incremental and since:
            # Incremental sync for each layer
            saved = {}
            for layer_key in SIGEL_LAYERS.keys():
                gdf = await agent.incremental_sync(layer_key, since, bbox)
                if len(gdf) > 0:
                    path = await agent._save_layer(layer_key, gdf)
                    saved[layer_key] = path
            return {"layers": list(saved.keys()), "paths": saved, "incremental": True}
        else:
            saved = await agent.full_sync(bbox)
            return {"layers": list(saved.keys()), "paths": saved, "incremental": False}
    finally:
        await agent.close()


# Helper method for SIGELAgent
async def _save_layer(self, layer_key: str, gdf: Any) -> str:
    """Save a layer as GeoParquet."""
    gpd = _get_geopandas()
    date_str = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    output_path = Path(f"data/raw/sigel/{layer_key}/{layer_key}_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.parquet")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    gdf["_synced_at"] = datetime.utcnow()
    gdf["_layer"] = layer_key

    gdf.to_parquet(output_path, index=False, compression="snappy")
    return str(output_path)

# Monkey patch the method
SIGELAgent._save_layer = _save_layer