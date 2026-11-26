"""
Hermes Orchestrator - GIS & Mapping Agents
Map State Agent: Manages asset visualization state, clustering, real-time updates.
Climate Vector Agent: Renders wind particles, cloud animation, irradiance heatmaps.
"""
import asyncio
import json
import numpy as np
import pandas as pd
import geopandas as gpd
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
from pathlib import Path
import structlog
from shapely.geometry import Point, LineString

from src.config import settings

logger = structlog.get_logger(__name__)


class MapStateAgent:
    """Agent for managing map visualization state and asset layers."""
    
    def __init__(self):
        self.clean_data_path = Path("data/clean")
        self.features_path = Path("data/features")
        self.forecasts_path = Path("data/forecasts")
        
        # WebSocket connection manager (would be injected in production)
        self._ws_connections: Dict[str, Any] = {}
        
        # Layer configurations
        self.layer_config = {
            "assets": {
                "type": "scatterplot",
                "update_interval_sec": settings.map_assets_ws_interval_sec,
                "clustering": True,
                "max_zoom": 10,
                "radius_min_pixels": 4,
                "radius_max_pixels": 20,
            },
            "transmission": {
                "type": "line",
                "update_interval_sec": settings.map_transmission_ws_interval_sec,
                "width_scale": 2,
                "width_min_pixels": 1,
                "width_max_pixels": 5,
            },
            "weather": {
                "clouds": {"type": "trips", "update_interval_sec": settings.map_weather_ws_interval_sec},
                "wind": {"type": "particle", "update_interval_sec": settings.map_weather_ws_interval_sec},
                "irradiance": {"type": "heatmap", "update_interval_sec": settings.map_weather_ws_interval_sec},
            },
        }
    
    async def generate_asset_layer(self, subsystem: str = "ALL", zoom: float = 4.0) -> Dict[str, Any]:
        """Generate asset layer data for Deck.gl ScatterplotLayer + clustering."""
        # Load asset metadata
        assets = await self._load_asset_metadata()
        
        # Filter by subsystem
        if subsystem != "ALL":
            assets = assets[assets["subsystem"] == subsystem]
        
        # Determine cluster vs individual based on zoom
        use_clustering = zoom < self.layer_config["assets"]["max_zoom"]
        
        # Build asset features
        features = []
        for _, asset in assets.iterrows():
            # Get latest generation forecast for this asset
            generation_mw = await self._get_latest_generation(asset["ceg"])
            ramp_risk = await self._get_ramp_risk(asset["ceg"])
            
            feature = {
                "type": "Feature",
                "geometry": {
                    "type": "Point",
                    "coordinates": [asset.geometry.x, asset.geometry.y],
                },
                "properties": {
                    "asset_id": asset["ceg"],
                    "name": asset["name"],
                    "type": asset["asset_type"],
                    "capacity_mw": float(asset["capacity_mw"]),
                    "subsystem": asset["subsystem"],
                    "generation_mw": float(generation_mw) if generation_mw is not None else 0.0,
                    "capacity_factor": float(generation_mw / asset["capacity_mw"]) if generation_mw and asset["capacity_mw"] > 0 else 0.0,
                    "status": "operational",
                    "ramp_risk": ramp_risk,
                    "available_for_reserve": generation_mw is not None and generation_mw < asset["capacity_mw"] * 0.9,
                },
            }
            features.append(feature)
        
        geojson = {
            "type": "FeatureCollection",
            "features": features,
        }
        
        # Cluster if needed
        if use_clustering and len(features) > 50:
            geojson = await self._cluster_features(geojson, zoom)
        
        return {
            "layer_id": "assets",
            "type": "scatterplot",
            "data": geojson,
            "get_position": "geometry.coordinates",
            "get_radius": "properties.capacity_mw > 0 ? Math.sqrt(properties.capacity_mw) * 50 : 200",
            "get_fill_color": self._get_asset_color_expr(),
            "get_line_color": "[255, 255, 255, 100]",
            "line_width_min_pixels": 1,
            "radius_min_pixels": 4,
            "radius_max_pixels": 30,
            "pickable": True,
            "auto_highlight": True,
            "highlight_color": "[255, 255, 0, 200]",
            "update_triggers": {
                "get_fill_color": datetime.utcnow().isoformat(),
            },
        }
    
    def _get_asset_color_expr(self) -> List:
        """Return Deck.gl color expression for asset types."""
        # Returns a case expression for Deck.gl
        return [
            "case",
            ["==", ["get", "properties.asset_type"], "SOLAR"], [245, 158, 11, 255],      # Amber
            ["==", ["get", "properties.asset_type"], "WIND"], [6, 182, 212, 255],        # Cyan
            ["==", ["get", "properties.asset_type"], "HYDRO"], [59, 130, 246, 255],      # Blue
            ["==", ["get", "properties.asset_type"], "BESS"], [16, 185, 129, 255],       # Emerald
            [100, 100, 100, 255],  # Default gray
        ]
    
    async def _cluster_features(self, geojson: Dict, zoom: float) -> Dict:
        """Cluster features using simple grid-based clustering."""
        # Simplified clustering - in production use supercluster or similar
        clustered = {"type": "FeatureCollection", "features": []}
        
        # Grid-based clustering
        grid_size = 0.5 / (2 ** (zoom - 4))  # degrees
        clusters = {}
        
        for feature in geojson["features"]:
            coords = feature["geometry"]["coordinates"]
            grid_x = int(coords[0] / grid_size)
            grid_y = int(coords[1] / grid_size)
            key = f"{grid_x},{grid_y}"
            
            if key not in clusters:
                clusters[key] = []
            clusters[key].append(feature)
        
        for key, feats in clusters.items():
            if len(feats) == 1:
                clustered["features"].append(feats[0])
            else:
                # Create cluster feature
                center_lon = np.mean([f["geometry"]["coordinates"][0] for f in feats])
                center_lat = np.mean([f["geometry"]["coordinates"][1] for f in feats])
                total_capacity = sum(f["properties"]["capacity_mw"] for f in feats)
                types = set(f["properties"]["asset_type"] for f in feats)
                
                cluster_feature = {
                    "type": "Feature",
                    "geometry": {"type": "Point", "coordinates": [center_lon, center_lat]},
                    "properties": {
                        "cluster": True,
                        "point_count": len(feats),
                        "total_capacity_mw": sum(f["properties"]["capacity_mw"] for f in feats),
                        "asset_types": list(types),
                        "subsystems": list(set(f["properties"]["subsystem"] for f in feats)),
                    },
                }
                clustered["features"].append(cluster_feature)
        
        return clustered
    
    async def _load_asset_metadata(self) -> gpd.GeoDataFrame:
        """Load asset metadata from SIGEL clean data."""
        # Mock implementation - in production load from clean data
        return gpd.GeoDataFrame({
            "ceg": ["UFV_BOM_JESUS", "EOL_CASA_VENTOS", "UHE_XINGO", "UHE_ITAIPU", "BESS_REGISTRO"],
            "name": ["Complexo Solar Bom Jesus", "Complexo Eólico Casa dos Ventos", "UHE Xingó", "UHE Itaipu", "BESS Registro"],
            "asset_type": ["SOLAR", "WIND", "HYDRO", "HYDRO", "BESS"],
            "capacity_mw": [450, 1800, 3162, 14000, 30],
            "subsystem": ["NE", "NE", "NE", "SE_CO", "SE_CO"],
            "geometry": [Point(-43.44, -13.25), Point(-40.50, -9.38), Point(-37.79, -9.62), Point(-54.59, -25.41), Point(-47.84, -24.49)],
        }, crs="EPSG:4326")
    
    async def _get_latest_generation(self, ceg: str) -> Optional[float]:
        """Get latest generation for asset from forecasts."""
        # Mock - in production query forecasts table
        mock_generation = {
            "UFV_BOM_JESUS": 380.0,
            "EOL_CASA_VENTOS": 1350.0,
            "UHE_XINGO": 1662.0,
            "UHE_ITAIPU": 9800.0,
            "BESS_REGISTRO": 0.0,
        }
        return mock_generation.get(ceg)
    
    async def _get_ramp_risk(self, ceg: str) -> str:
        """Get ramp risk for asset."""
        mock_risk = {
            "UFV_BOM_JESUS": "CRITICAL",
            "EOL_CASA_VENTOS": "WARNING",
            "UHE_XINGO": "NOMINAL",
            "UHE_ITAIPU": "NOMINAL",
            "BESS_REGISTRO": "NOMINAL",
        }
        return mock_risk.get(ceg, "NOMINAL")
    
    async def generate_transmission_layer(self, subsystem: str = "ALL") -> Dict[str, Any]:
        """Generate transmission lines layer for Deck.gl LineLayer."""
        # Mock transmission lines data
        lines = [
            {
                "type": "Feature",
                "geometry": {"type": "LineString", "coordinates": [[-37.79, -9.62], [-40.50, -9.38]]},
                "properties": {"voltage_kv": 500, "loading_pct": 65, "flow_direction": "NE_to_SE"},
            },
            {
                "type": "Feature",
                "geometry": {"type": "LineString", "coordinates": [[-40.50, -9.38], [-43.44, -13.25]]},
                "properties": {"voltage_kv": 500, "loading_pct": 78, "flow_direction": "NE_to_SE"},
            },
            {
                "type": "Feature",
                "geometry": {"type": "LineString", "coordinates": [[-37.79, -9.62], [-49.68, -3.83]]},
                "properties": {"voltage_kv": 500, "loading_pct": 45, "flow_direction": "NE_to_N"},
            },
        ]
        
        geojson = {"type": "FeatureCollection", "features": lines}
        
        return {
            "layer_id": "transmission",
            "type": "line",
            "data": geojson,
            "get_source_position": "geometry.coordinates[0]",
            "get_target_position": "geometry.coordinates[1]",
            "get_color": [
                "case",
                [">=", ["get", "properties.loading_pct"], 90], [239, 68, 68, 255],
                [">=", ["get", "properties.loading_pct"], 75], [245, 158, 11, 255],
                [59, 130, 246, 255],
            ],
            "get_width": ["*", ["get", "properties.loading_pct"], 0.05],
            "width_min_pixels": 1,
            "width_max_pixels": 5,
            "pickable": True,
        }
    
    async def broadcast_update(self, layer_id: str, data: Dict):
        """Broadcast layer update to WebSocket connections."""
        message = {
            "type": "layer_update",
            "layer_id": layer_id,
            "data": data,
            "timestamp": datetime.utcnow().isoformat(),
        }
        
        # In production, send to all WebSocket connections
        for ws in self._ws_connections.values():
            try:
                await ws.send_json(message)
            except Exception:
                pass


class ClimateVectorAgent:
    """Agent for rendering climate vectors: wind particles, cloud animation, irradiance heatmap."""
    
    def __init__(self):
        self.clean_data_path = Path("data/clean")
        self.features_path = Path("data/features")
        
        # Layer configurations
        self.wind_config = {
            "particle_count": 20000,
            "velocity_scale": 0.01,
            "color_ramp": [
                [0.0, [30, 144, 255, 200]],    # Blue - low wind
                [0.5, [245, 158, 11, 200]],    # Amber - medium
                [1.0, [239, 68, 68, 200]],     # Red - high wind
            ],
            "update_interval_sec": settings.map_weather_ws_interval_sec,
        }
        
        self.cloud_config = {
            "opacity": 0.4,
            "color_ramp": [
                [0.0, [200, 200, 200, 100]],   # Light clouds
                [0.5, [150, 150, 150, 150]],   # Medium
                [1.0, [80, 80, 80, 200]],      # Heavy clouds
            ],
            "animation_speed": 0.5,  # degrees per frame
        }
        
        self.irradiance_config = {
            "radius_pixels": 30,
            "intensity": 0.8,
            "threshold": 100,  # W/m2 minimum
            "color_ramp": [
                [0.0, [0, 0, 100, 100]],      # Low irradiance
                [0.5, [255, 255, 0, 150]],    # Medium
                [1.0, [255, 100, 0, 200]],    # High irradiance
            ],
        }
    
    async def generate_wind_layer(self, era5_data: Any, timestamp: datetime) -> Dict[str, Any]:
        """Generate wind particle layer for Deck.gl."""
        # Extract wind vectors at 100m from ERA5
        # u100, v100 at timestamp
        
        # Mock wind vectors for Brazil
        wind_vectors = self._generate_mock_wind_vectors()
        
        return {
            "layer_id": "wind_vectors",
            "type": "particle",
            "data": wind_vectors,
            "get_position": "geometry.coordinates",
            "get_velocity": "properties.velocity",
            "get_color": self._wind_color_ramp(),
            "particle_count": self.wind_config["particle_count"],
            "velocity_scale": self.wind_config["velocity_scale"],
            "fade_opacity": 0.9,
            "size_attenuation": True,
        }
    
    def _generate_mock_wind_vectors(self) -> List[Dict]:
        """Generate mock wind vectors for Brazil."""
        np.random.seed(42)
        vectors = []
        
        # Brazil bounding box
        min_lat, max_lat = -35, 5
        min_lon, max_lon = -75, -30
        
        for _ in range(100):  # Seed points for particle layer
            lat = np.random.uniform(min_lat, max_lat)
            lon = np.random.uniform(min_lon, max_lon)
            
            # Wind speed 0-25 m/s
            speed = np.random.uniform(0, 25)
            # Direction 0-360
            direction = np.random.uniform(0, 360)
            
            vectors.append({
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [lon, lat]},
                "properties": {
                    "speed": speed,
                    "direction": direction,
                    "velocity": [np.sin(np.radians(direction)) * speed, 
                                np.cos(np.radians(direction)) * speed],
                },
            })
        
        return vectors
    
    def _wind_color_ramp(self) -> List:
        """Return Deck.gl color ramp for wind speed."""
        return [
            "interpolate",
            ["linear"],
            ["get", "properties.speed"],
            0, [30, 144, 255, 200],    # Blue - calm
            5, [64, 224, 208, 200],    # Turquoise - light breeze
            10, [245, 158, 11, 200],   # Amber - moderate
            15, [249, 115, 22, 200],   # Orange - fresh
            20, [239, 68, 68, 200],    # Red - strong
            25, [147, 51, 234, 200],   # Purple - gale
        ]
    
    async def generate_cloud_layer(self, goes_data: Any, timestamp: datetime) -> Dict[str, Any]:
        """Generate cloud animation layer from GOES/ERA5 cloud data."""
        # Mock cloud polygons
        clouds = []
        
        for _ in range(20):
            # Random cloud cluster
            center_lat = np.random.uniform(-30, 0)
            center_lon = np.random.uniform(-70, -35)
            radius = np.random.uniform(0.5, 2.0)
            opacity = np.random.uniform(0.2, 0.8)
            
            # Generate polygon points
            n_points = 16
            angles = np.linspace(0, 2*np.pi, n_points, endpoint=False)
            radii = radius * (0.5 + 0.5 * np.random.random(n_points))
            coords = []
            for a, r in zip(angles, radii):
                coords.append([
                    center_lon + r * np.cos(a),
                    center_lat + r * np.sin(a),
                ])
            coords.append(coords[0])  # Close polygon
            
            clouds.append({
                "type": "Feature",
                "geometry": {"type": "Polygon", "coordinates": [coords]},
                "properties": {
                    "opacity": opacity,
                    "thickness": np.random.uniform(0.3, 1.0),
                },
            })
        
        geojson = {"type": "FeatureCollection", "features": clouds}
        
        return {
            "layer_id": "clouds",
            "type": "polygon",
            "data": geojson,
            "get_polygon": "geometry.coordinates",
            "get_fill_color": [
                "interpolate",
                ["linear"],
                ["get", "properties.opacity"],
                0.0, [200, 200, 200, 50],
                0.5, [150, 150, 150, 150],
                1.0, [80, 80, 80, 200],
            ],
            "get_line_color": [255, 255, 255, 0],
            "pickable": False,
        }
    
    async def generate_irradiance_layer(self, nsrdb_data: Any, timestamp: datetime) -> Dict[str, Any]:
        """Generate irradiance heatmap layer from NSRDB data."""
        # Generate mock irradiance points
        points = []
        
        for _ in range(200):
            lat = np.random.uniform(-30, 5)
            lon = np.random.uniform(-75, -35)
            ghi = np.random.uniform(0, 1000)
            
            points.append({
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [lon, lat]},
                "properties": {"ghi": ghi},
            })
        
        geojson = {"type": "FeatureCollection", "features": points}
        
        return {
            "layer_id": "irradiance",
            "type": "heatmap",
            "data": geojson,
            "get_position": "geometry.coordinates",
            "get_weight": "properties.ghi",
            "radius_pixels": 30,
            "intensity": 0.8,
            "threshold": 0.1,
            "color_range": [
                [0, 0, 100, 100],
                [255, 255, 0, 150],
                [255, 100, 0, 200],
                [255, 0, 0, 255],
            ],
        }
    
    async def broadcast_weather_update(self, timestamp: datetime):
        """Broadcast all weather layers update."""
        # In production, this would fetch real ERA5/GOES/NSRDB data
        # and broadcast to WebSocket connections
        pass


async def run_map_state(payload: Dict) -> Dict:
    """Entry point for map state job."""
    agent = MapStateAgent()
    subsystem = payload.get("subsystem", "ALL")
    zoom = payload.get("zoom", 4.0)
    
    assets_layer = await agent.generate_asset_layer(subsystem, zoom)
    transmission_layer = await agent.generate_transmission_layer(payload.get("subsystem", "ALL"))
    
    return {
        "layers": [assets_layer, transmission_layer],
        "timestamp": datetime.utcnow().isoformat(),
    }


async def run_climate_vector(payload: Dict) -> Dict:
    """Entry point for climate vector job."""
    agent = ClimateVectorAgent()
    
    # In production, would fetch real ERA5/GOES/NSRDB data
    wind_layer = await agent.generate_wind_layer(None, datetime.utcnow())
    cloud_layer = await agent.generate_cloud_layer(None, datetime.utcnow())
    irradiance_layer = await agent.generate_irradiance_layer(None, datetime.utcnow())
    
    return {
        "layers": [wind_layer, cloud_layer, irradiance_layer],
        "timestamp": datetime.utcnow().isoformat(),
    }