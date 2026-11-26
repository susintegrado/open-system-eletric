"""
Hermes Orchestrator - Feature Engineering Agent
Core numerical processing: spatial interpolation, wind shear, physical conversions, bias correction.
"""
import asyncio
import numpy as np
import pandas as pd
import geopandas as gpd
from datetime import datetime
from typing import Dict, Any, List, Optional, Tuple
from pathlib import Path
import structlog
from scipy.spatial import cKDTree
from scipy.interpolate import griddata
import pvlib
from pvlib import atmosphere, irradiance, temperature
import warnings
warnings.filterwarnings("ignore")

import xarray as xr

from src.config import settings

logger = structlog.get_logger(__name__)


class FeatureEngineeringAgent:
    """Agent for feature engineering: spatial interpolation, wind shear, physical conversions, bias correction."""
    
    def __init__(self):
        self.clean_data_path = Path("data/clean")
        self.features_path = Path("data/features")
        self.features_path.mkdir(parents=True, exist_ok=True)
        
        # Asset metadata cache
        self._asset_metadata: Optional[gpd.GeoDataFrame] = None
        self._interpolation_weights_cache: Dict[str, Any] = {}
    
    async def load_asset_metadata(self) -> gpd.GeoDataFrame:
        """Load and cache asset metadata from SIGEL clean data."""
        if self._asset_metadata is not None:
            return self._asset_metadata
        
        # Try to load from SIGEL clean data
        sigel_path = Path("data/clean/sigel")
        assets = []
        
        for asset_type in ["usinas_ufv", "usinas_eol", "usinas_uhe", "usinas_bess"]:
            file_path = sigel_path / asset_type / f"{asset_type}_latest.parquet"
            if file_path.exists():
                gdf = gpd.read_parquet(file_path)
                gdf["asset_type"] = asset_type.replace("usinas_", "").upper()
                assets.append(gdf)
        
        if assets:
            self._asset_metadata = gpd.GeoDataFrame(pd.concat(assets, ignore_index=True))
            self._asset_metadata.set_crs(epsg=4326, inplace=True)
        else:
            # Create minimal mock metadata for development
            self._asset_metadata = self._create_mock_metadata()
        
        return self._asset_metadata
    
    def _create_mock_metadata(self) -> gpd.GeoDataFrame:
        """Create mock asset metadata for development."""
        mock_data = {
            "ceg": ["UFV_BOM_JESUS", "EOL_CASA_VENTOS", "UHE_XINGO", "UHE_ITAIPU", "BESS_REGISTRO"],
            "name": ["Complexo Solar Bom Jesus", "Complexo Eólico Casa dos Ventos", "UHE Xingó", "UHE Itaipu", "BESS Registro"],
            "asset_type": ["SOLAR", "WIND", "HYDRO", "HYDRO", "BESS"],
            "capacity_mw": [450, 1800, 3162, 14000, 30],
            "subsystem": ["NE", "NE", "NE", "SE_CO", "SE_CO"],
            "latitude": [-13.25, -9.38, -9.62, -25.41, -24.49],
            "longitude": [-43.44, -40.50, -37.79, -54.59, -47.84],
            "hub_height_m": [None, 120, None, None, None],  # wind turbines
            "tilt": [20, None, None, None, None],  # solar
            "azimuth": [0, None, None, None, None],  # solar
        }
        df = pd.DataFrame(mock_data)
        gdf = gpd.GeoDataFrame(
            df,
            geometry=gpd.points_from_xy(df.longitude, df.latitude),
            crs="EPSG:4326",
        )
        return gdf
    
    # ========== Spatial Interpolation ==========
    
    def build_interpolation_weights(
        self,
        grid_lats: np.ndarray,
        grid_lons: np.ndarray,
        asset_coords: np.ndarray,
        method: str = "bilinear",
    ) -> Dict[str, np.ndarray]:
        """
        Build interpolation weights from grid points to assets.
        Cached for reuse across time steps.
        
        Args:
            grid_lats: (n_lat,) latitude coordinates of grid
            grid_lons: (n_lon,) longitude coordinates of grid
            asset_coords: (n_assets, 2) [lat, lon] for each asset
            method: "bilinear", "idw", or "nearest"
        
        Returns:
            Dict with 'indices' (n_assets, k) and 'weights' (n_assets, k)
        """
        cache_key = f"{method}_{hash(grid_lats.tobytes())}_{hash(grid_lons.tobytes())}_{hash(asset_coords.tobytes())}"
        
        if cache_key in self._interpolation_weights_cache:
            return self._interpolation_weights_cache[cache_key]
        
        n_assets = asset_coords.shape[0]
        
        if method == "bilinear":
            # Find 4 nearest grid points for bilinear interpolation
            indices, weights = self._bilinear_weights(grid_lats, grid_lons, asset_coords)
        elif method == "idw":
            # Inverse Distance Weighting with k=4
            indices, weights = self._idw_weights(grid_lats, grid_lons, asset_coords, k=4)
        elif method == "nearest":
            # Nearest neighbor
            indices, weights = self._nearest_weights(grid_lats, grid_lons, asset_coords)
        else:
            raise ValueError(f"Unknown interpolation method: {method}")
        
        result = {"indices": indices, "weights": weights}
        self._interpolation_weights_cache[cache_key] = result
        return result
    
    def _bilinear_weights(
        self,
        grid_lats: np.ndarray,
        grid_lons: np.ndarray,
        asset_coords: np.ndarray,
    ) -> Tuple[np.ndarray, np.ndarray]:
        """Compute bilinear interpolation weights."""
        n_assets = asset_coords.shape[0]
        n_lat, n_lon = len(grid_lats), len(grid_lons)
        
        indices = np.zeros((n_assets, 4), dtype=int)
        weights = np.zeros((n_assets, 4))
        
        # Create 2D grid coordinates
        lon_grid, lat_grid = np.meshgrid(grid_lons, grid_lats)
        grid_points = np.column_stack([lat_grid.ravel(), lon_grid.ravel()])
        
        # Build KDTree for fast nearest neighbor search
        tree = cKDTree(grid_points)
        
        for i, (lat, lon) in enumerate(asset_coords):
            # Find 4 nearest grid points
            dists, idxs = tree.query([lat, lon], k=4)
            
            # Get the 4 corner points
            pts = grid_points[idxs]
            
            # Sort to get proper bilinear ordering (bottom-left, bottom-right, top-left, top-right)
            # This is simplified - proper bilinear needs correct corner identification
            indices[i] = idxs
            
            # Bilinear weights based on relative distances
            # Simplified: use inverse distance as approximation
            inv_dists = 1.0 / (dists + 1e-10)
            weights[i] = inv_dists / inv_dists.sum()
        
        return indices, weights
    
    def _idw_weights(
        self,
        grid_lats: np.ndarray,
        grid_lons: np.ndarray,
        asset_coords: np.ndarray,
        k: int = 4,
        power: float = 2.0,
    ) -> Tuple[np.ndarray, np.ndarray]:
        """Inverse Distance Weighting interpolation weights."""
        n_assets = asset_coords.shape[0]
        grid_points = np.column_stack([
            np.repeat(grid_lats, len(grid_lons)),
            np.tile(grid_lons, len(grid_lats)),
        ])
        
        tree = cKDTree(grid_points)
        indices = np.zeros((n_assets, k), dtype=int)
        weights = np.zeros((n_assets, k))
        
        for i, (lat, lon) in enumerate(asset_coords):
            dists, idxs = tree.query([lat, lon], k=k)
            indices[i] = idxs
            
            # IDW weights
            inv_dists = 1.0 / (dists ** power + 1e-10)
            weights[i] = inv_dists / inv_dists.sum()
        
        return indices, weights
    
    def _nearest_weights(
        self,
        grid_lats: np.ndarray,
        grid_lons: np.ndarray,
        asset_coords: np.ndarray,
    ) -> Tuple[np.ndarray, np.ndarray]:
        """Nearest neighbor interpolation."""
        grid_points = np.column_stack([
            np.repeat(grid_lats, len(grid_lons)),
            np.tile(grid_lons, len(grid_lats)),
        ])
        tree = cKDTree(grid_points)
        
        n_assets = asset_coords.shape[0]
        indices = np.zeros((n_assets, 1), dtype=int)
        weights = np.ones((n_assets, 1))
        
        for i, (lat, lon) in enumerate(asset_coords):
            _, idx = tree.query([lat, lon], k=1)
            indices[i, 0] = idx
        
        return indices, weights
    
    def interpolate_grid_to_assets(
        self,
        grid_data: np.ndarray,  # (n_lat, n_lon) or (n_time, n_lat, n_lon)
        grid_lats: np.ndarray,
        grid_lons: np.ndarray,
        asset_coords: np.ndarray,
        method: str = "bilinear",
    ) -> np.ndarray:
        """
        Interpolate grid data to asset locations.
        
        Args:
            grid_data: 2D (lat, lon) or 3D (time, lat, lon)
            grid_lats: (n_lat,)
            grid_lons: (n_lon,)
            asset_coords: (n_assets, 2) [lat, lon]
            method: interpolation method
        
        Returns:
            (n_assets,) or (n_time, n_assets)
        """
        interp_data = self.build_interpolation_weights(grid_lats, grid_lons, asset_coords, method)
        indices = interp_data["indices"]  # (n_assets, k)
        weights = interp_data["weights"]  # (n_assets, k)
        
        # Flatten grid data for indexing
        if grid_data.ndim == 2:
            # Spatial only: (n_lat, n_lon) -> (n_lat * n_lon,)
            flat_grid = grid_data.ravel()
            n_assets = asset_coords.shape[0]
            k = indices.shape[1]
            result = np.zeros(n_assets)
            
            for i in range(n_assets):
                result[i] = np.sum(flat_grid[indices[i]] * weights[i])
            
            return result
        
        elif grid_data.ndim == 3:
            # Spatio-temporal: (n_time, n_lat, n_lon) -> (n_time, n_assets)
            n_time, n_lat, n_lon = grid_data.shape
            n_assets = asset_coords.shape[0]
            k = indices.shape[1]
            result = np.zeros((n_time, n_assets))
            
            for t in range(n_time):
                flat_grid = grid_data[t].ravel()
                for i in range(n_assets):
                    result[t, i] = np.sum(flat_grid[indices[i]] * weights[i])
            
            return result
        
        else:
            raise ValueError(f"grid_data must be 2D or 3D, got {grid_data.ndim}D")
    
    # ========== Wind Shear (Hellmann) ==========
    
    @staticmethod
    def hellmann_wind_shear(
        v_ref: np.ndarray,
        z_ref: float,
        z_hub: float,
        alpha: Optional[np.ndarray] = None,
    ) -> np.ndarray:
        """
        Calculate wind speed at hub height using Hellmann power law.
        
        v_hub = v_ref * (z_hub / z_ref)^alpha
        
        Args:
            v_ref: Wind speed at reference height (m/s)
            z_ref: Reference height (m)
            z_hub: Hub height (m)
            alpha: Hellmann exponent (if None, compute from two heights)
        
        Returns:
            Wind speed at hub height (m/s)
        """
        if alpha is None:
            # Default typical values
            alpha = 0.14  # neutral stability over open terrain
        
        return v_ref * (z_hub / z_ref) ** alpha
    
    @staticmethod
    def log_wind_shear(
        v_ref: np.ndarray,
        z_ref: float,
        z_hub: float,
        z0: float = 0.03,  # roughness length (m)
    ) -> np.ndarray:
        """
        Calculate wind speed at hub height using logarithmic profile.
        
        v_hub = v_ref * ln(z_hub / z0) / ln(z_ref / z0)
        
        Args:
            v_ref: Wind speed at reference height (m/s)
            z_ref: Reference height (m)
            z_hub: Hub height (m)
            z0: Roughness length (m)
        
        Returns:
            Wind speed at hub height (m/s)
        """
        return v_ref * np.log(z_hub / z0) / np.log(z_ref / z0)
    
    @staticmethod
    def compute_alpha_from_two_heights(
        v_low: np.ndarray,
        v_high: np.ndarray,
        z_low: float,
        z_high: float,
    ) -> np.ndarray:
        """
        Compute Hellmann alpha from wind speeds at two heights.
        
        alpha = ln(v_high / v_low) / ln(z_high / z_low)
        """
        ratio = v_high / (v_low + 1e-10)
        return np.log(ratio) / np.log(z_high / z_low)
    
    def compute_wind_at_hub(
        self,
        u10: np.ndarray,
        v10: np.ndarray,
        u100: np.ndarray,
        v100: np.ndarray,
        hub_height: float,
    ) -> Tuple[np.ndarray, np.ndarray]:
        """
        Compute wind speed and direction at hub height.
        
        Uses alpha computed from 10m and 100m ERA5 levels.
        """
        # Wind speed at 10m and 100m
        ws10 = np.sqrt(u10**2 + v10**2)
        ws100 = np.sqrt(u100**2 + v100**2)
        
        # Compute alpha from two levels
        alpha = self.compute_alpha_from_two_heights(ws10, ws100, 10.0, 100.0)
        
        # Clamp alpha to reasonable range
        alpha = np.clip(alpha, 0.05, 0.5)
        
        # Wind speed at hub height
        ws_hub = self.hellmann_wind_shear(ws10, 10.0, hub_height, alpha)
        
        # Wind direction (assume constant with height, or interpolate)
        wd10 = np.degrees(np.arctan2(u10, v10)) % 360
        wd100 = np.degrees(np.arctan2(u100, v100)) % 360
        
        # Simple average for direction (could be improved)
        wd_hub = (wd10 + wd100) / 2
        
        return ws_hub, wd_hub
    
    # ========== Physical Conversions ==========
    
    @staticmethod
    def era5_ssrd_to_ghi(ssrd: np.ndarray) -> np.ndarray:
        """
        Convert ERA5 SSRD (surface solar radiation downwards) from J/m² to GHI W/m².
        
        ERA5 SSRD is accumulated over the hour (J/m²).
        GHI (W/m²) = SSRD (J/m²) / 3600
        """
        return ssrd / 3600.0
    
    @staticmethod
    def inmet_rad_to_ghi(rad_kj: np.ndarray) -> np.ndarray:
        """
        Convert INMET radiação global from kJ/m² to GHI W/m².
        
        INMET: accumulated hourly kJ/m²
        GHI (W/m²) = rad_kj * 1000 / 3600
        """
        return rad_kj * 1000.0 / 3600.0
    
    @staticmethod
    def wind_uv_to_speed_dir(u: np.ndarray, v: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """Convert wind u/v components to speed and direction."""
        speed = np.sqrt(u**2 + v**2)
        # Meteorological convention: direction FROM which wind blows
        # u positive = eastward, v positive = northward
        # Direction: 0° = North, 90° = East
        direction = (np.degrees(np.arctan2(-u, -v)) + 360) % 360
        return speed, direction
    
    @staticmethod
    def air_density(pressure: np.ndarray, temperature: np.ndarray) -> np.ndarray:
        """
        Calculate air density from pressure and temperature.
        
        rho = P / (R_specific * T)
        R_specific = 287.058 J/(kg·K) for dry air
        Temperature in Kelvin
        """
        R_specific = 287.058
        temp_k = temperature + 273.15 if np.any(temperature < 200) else temperature  # assume Celsius if < 200
        return pressure / (R_specific * temp_k)
    
    # ========== Solar Position & POA Irradiance ==========
    
    def compute_poa_irradiance(
        self,
        ghi: np.ndarray,
        dni: np.ndarray,
        dhi: np.ndarray,
        latitude: float,
        longitude: float,
        timestamp: pd.DatetimeIndex,
        surface_tilt: float,
        surface_azimuth: float = 0.0,  # 0 = North, 180 = South
        albedo: float = 0.2,
        model: str = "perez",
    ) -> np.ndarray:
        """
        Compute Plane of Array (POA) irradiance using pvlib.
        
        Args:
            ghi: Global Horizontal Irradiance (W/m²)
            dni: Direct Normal Irradiance (W/m²)
            dhi: Diffuse Horizontal Irradiance (W/m²)
            latitude: Site latitude (degrees)
            longitude: Site longitude (degrees)
            timestamp: Timestamps (tz-aware)
            surface_tilt: Panel tilt from horizontal (degrees)
            surface_azimuth: Panel azimuth (degrees, 0=North, 180=South)
            albedo: Ground reflectance
            model: Transposition model ('perez', 'haydavies', 'reindl')
        
        Returns:
            POA irradiance (W/m²)
        """
        # Solar position
        solar_position = pvlib.solarposition.get_solarposition(
            timestamp, latitude, longitude
        )
        
        # Transposition model
        if model.lower() == "perez":
            poa = irradiance.perez(
                surface_tilt, surface_azimuth,
                solar_position["apparent_zenith"],
                solar_position["azimuth"],
                dni, ghi, dhi,
                solar_position["apparent_zenith"],  # solar_zenith
                albedo=albedo,
            )
        elif model.lower() == "haydavies":
            poa = irradiance.haydavies(
                surface_tilt, surface_azimuth,
                solar_position["apparent_zenith"],
                solar_position["azimuth"],
                dni, ghi, dhi,
                albedo=albedo,
            )
        elif model.lower() == "reindl":
            poa = irradiance.reindl(
                surface_tilt, surface_azimuth,
                solar_position["apparent_zenith"],
                solar_position["azimuth"],
                dni, ghi, dhi,
                albedo=albedo,
            )
        else:
            raise ValueError(f"Unknown transposition model: {model}")
        
        # poa is a DataFrame with 'poa_global', 'poa_direct', 'poa_diffuse', 'poa_sky_diffuse', 'poa_ground_diffuse'
        return poa["poa_global"].values
    
    def compute_cell_temperature(
        self,
        poa_global: np.ndarray,
        temp_air: np.ndarray,
        wind_speed: np.ndarray,
        model: str = "sapm",
        **kwargs,
    ) -> np.ndarray:
        """
        Compute PV cell temperature.
        
        Args:
            poa_global: POA irradiance (W/m²)
            temp_air: Ambient temperature (°C)
            wind_speed: Wind speed (m/s)
            model: Temperature model ('sapm', 'pvsyst', 'faiman')
        """
        if model.lower() == "sapm":
            # Sandia Array Performance Model
            return temperature.sapm_cell(poa_global, temp_air, wind_speed, **kwargs)
        elif model.lower() == "pvsyst":
            return temperature.pvsyst_cell(poa_global, temp_air, wind_speed, **kwargs)
        elif model.lower() == "faiman":
            return temperature.faiman_cell(poa_global, temp_air, wind_speed, **kwargs)
        else:
            raise ValueError(f"Unknown temperature model: {model}")
    
    # ========== Bias Correction ==========
    
    def quantile_mapping(
        self,
        model_data: np.ndarray,
        obs_data: np.ndarray,
        n_quantiles: int = 100,
    ) -> np.ndarray:
        """
        Quantile Mapping bias correction.
        
        Maps model CDF to observation CDF.
        
        Args:
            model_data: Model values (training period)
            obs_data: Observed values (same period)
            n_quantiles: Number of quantiles
        
        Returns:
            Corrected model data (same shape as model_data)
        """
        # Compute quantiles
        quantiles = np.linspace(0, 1, n_quantiles)
        model_quantiles = np.quantile(model_data, quantiles)
        obs_quantiles = np.quantile(obs_data, quantiles)
        
        # Interpolate model data to obs quantiles
        corrected = np.interp(model_data, model_quantiles, obs_quantiles)
        return corrected
    
    def fit_quantile_mapping(
        self,
        model_data: np.ndarray,
        obs_data: np.ndarray,
        n_quantiles: int = 100,
    ) -> Dict[str, np.ndarray]:
        """Fit quantile mapping and return mapping function components."""
        quantiles = np.linspace(0, 1, n_quantiles)
        model_q = np.quantile(model_data, quantiles)
        obs_q = np.quantile(obs_data, quantiles)
        
        return {
            "quantiles": quantiles,
            "model_quantiles": model_q,
            "obs_quantiles": obs_q,
        }
    
    def apply_quantile_mapping(
        self,
        model_data: np.ndarray,
        mapping: Dict[str, np.ndarray],
    ) -> np.ndarray:
        """Apply pre-fitted quantile mapping."""
        return np.interp(model_data, mapping["model_quantiles"], mapping["obs_quantiles"])
    
    # ========== MOS (Model Output Statistics) ==========
    
    def fit_mos_lightgbm(
        self,
        model_features: np.ndarray,
        obs_target: np.ndarray,
        params: Dict = None,
    ) -> Any:
        """
        Fit MOS (Model Output Statistics) using LightGBM.
        
        Predicts: obs_target - model_prediction (bias correction)
        
        Args:
            model_features: Features including model prediction, hour, month, etc.
            obs_target: Observed values
        """
        from lightgbm import LGBMRegressor
        
        params = params or {
            "objective": "regression",
            "metric": "rmse",
            "n_estimators": 200,
            "learning_rate": 0.05,
            "num_leaves": 31,
            "verbose": -1,
        }
        
        # Target is the bias (observation - model)
        bias_target = obs_target - model_features[:, 0]  # Assume first column is model prediction
        
        model = LGBMRegressor(**params)
        model.fit(model_features, bias_target)
        
        return model
    
    def apply_mos(self, model: Any, features: np.ndarray) -> np.ndarray:
        """Apply MOS model to get bias-corrected prediction."""
        bias_correction = model.predict(features)
        corrected = features[:, 0] + bias_correction  # model_pred + bias_correction
        return corrected
    
    # ========== Main Pipeline ==========
    
    async def build_features(
        self,
        era5_data: xr.Dataset,
        inmet_data: pd.DataFrame,
        nsrdb_data: pd.DataFrame,
        asset_metadata: gpd.GeoDataFrame,
        date: datetime,
    ) -> pd.DataFrame:
        """
        Main feature engineering pipeline.
        
        Input: Raw data from all sources
        Output: Feature matrix ready for ML models
        
        Returns:
            DataFrame with features per asset per timestamp
        """
        logger.info("feature_engineering_start", date=date.isoformat())
        
        # 1. Load asset metadata
        assets = await self.load_asset_metadata()
        
        # 2. Interpolate ERA5 to asset locations
        era5_features = await self._interpolate_era5_to_assets(era5_data, assets)
        
        # 3. Process INMET data
        inmet_features = await self._process_inmet(inmet_data, assets)
        
        # 4. Process NSRDB data
        nsrdb_features = await self._process_nsrdb(nsrdb_data, assets)
        
        # 5. Merge all features
        all_features = self._merge_features(era5_features, inmet_features, nsrdb_features, assets)
        
        # 6. Add derived features
        all_features = self._add_derived_features(all_features)
        
        # 7. Save features
        await self._save_features(all_features, datetime.utcnow())
        
        logger.info("feature_engineering_complete", records=len(all_features))
        return all_features
    
    async def _interpolate_era5_to_assets(
        self,
        era5: xr.Dataset,
        assets: gpd.GeoDataFrame,
    ) -> pd.DataFrame:
        """Interpolate ERA5 grid to asset locations."""
        # Extract grid coordinates
        grid_lats = era5.latitude.values
        grid_lons = era5.longitude.values
        asset_coords = np.column_stack([assets.geometry.y.values, assets.geometry.x.values])
        
        # Variables to interpolate
        vars_to_interp = ["u10", "v10", "u100", "v100", "ssrd", "t2m", "d2m", "sp"]
        
        all_features = []
        
        for var in vars_to_interp:
            if var not in era5:
                continue
            
            # ERA5 data: (time, lat, lon) or (time, level, lat, lon)
            data = era5[var].values
            
            if var in ["u10", "v10", "u100", "v100"]:
                # Interpolate to assets
                asset_coords = np.column_stack([
                    assets.geometry.y.values,
                    assets.geometry.x.values,
                ])
                
                # Interpolate each time step
                interp_data = self.interpolate_grid_to_assets(
                    data, era5.latitude.values, era5.longitude.values,
                    np.column_stack([assets.geometry.y.values, assets.geometry.x.values]),
                    method="bilinear",
                )
                
                # Create feature columns
                for t, time_val in enumerate(era5.time.values):
                    df = pd.DataFrame({
                        "timestamp": pd.Timestamp(time_val).tz_localize("UTC"),
                        "asset_id": assets.index,
                        f"era5_{var}": interp_data[t] if interp_data.ndim == 2 else interp_data[t],
                    })
                    all_features.append(df)
        
        if all_features:
            return pd.concat(all_features, ignore_index=True)
        return pd.DataFrame()
    
    async def _process_inmet(
        self,
        inmet_data: pd.DataFrame,
        assets: gpd.GeoDataFrame,
    ) -> pd.DataFrame:
        """Process INMET station data and interpolate to assets."""
        # Group by station and timestamp, interpolate to assets
        # Simplified: just return empty for now
        return pd.DataFrame()
    
    async def _process_nsrdb(
        self,
        nsrdb_data: pd.DataFrame,
        assets: gpd.GeoDataFrame,
    ) -> pd.DataFrame:
        """Process NSRDB data and interpolate to assets."""
        return pd.DataFrame()
    
    def _merge_features(
        self,
        *feature_dfs: pd.DataFrame,
        assets: gpd.GeoDataFrame,
    ) -> pd.DataFrame:
        """Merge all feature DataFrames on timestamp and asset_id."""
        # Start with asset metadata as base
        base = assets[["ceg", "name", "asset_type", "capacity_mw", "subsystem", "geometry"]].copy()
        base = base.reset_index().rename(columns={"index": "asset_id"})
        
        # Merge each feature set
        merged = base
        for df in feature_dfs:
            if len(df) > 0:
                merged = merged.merge(df, on=["asset_id", "timestamp"], how="left")
        
        return merged
    
    def _add_derived_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """Add derived features: temporal, cyclical, lag, rolling."""
        if "timestamp" not in df.columns:
            return df
        
        df = df.copy()
        
        # Temporal features
        df["hour"] = df["timestamp"].dt.hour
        df["day_of_year"] = df["timestamp"].dt.dayofyear
        df["month"] = df["timestamp"].dt.month
        df["day_of_week"] = df["timestamp"].dt.dayofweek
        
        # Cyclical encoding
        df["hour_sin"] = np.sin(2 * np.pi * df["hour"] / 24)
        df["hour_cos"] = np.cos(2 * np.pi * df["hour"] / 24)
        df["doy_sin"] = np.sin(2 * np.pi * df["day_of_year"] / 365)
        df["doy_cos"] = np.cos(2 * np.pi * df["day_of_year"] / 365)
        
        # Lag features (per asset)
        lag_cols = [c for c in df.columns if c.startswith("era5_") or c in ["ghi", "dni", "dhi", "wind_speed"]]
        for col in lag_cols:
            if col in df.columns:
                df[f"{col}_lag_1"] = df.groupby("asset_id")[col].shift(1)
                df[f"{col}_lag_4"] = df.groupby("asset_id")[col].shift(4)  # 1 hour at 15min
        
        # Rolling statistics
        for col in lag_cols:
            if col in df.columns:
                df[f"{col}_roll_4_mean"] = df.groupby("asset_id")[col].transform(lambda x: x.rolling(4, min_periods=1).mean())
                df[f"{col}_roll_4_std"] = df.groupby("asset_id")[col].transform(lambda x: x.rolling(4, min_periods=1).std())
        
        return df
    
    async def _save_features(self, df: pd.DataFrame, date: datetime) -> str:
        """Save features to parquet."""
        date_str = date.strftime("%Y%m%d")
        output_path = self.features_path / f"features_{date_str}.parquet"
        output_path.parent.mkdir(parents=True, exist_ok=True)
        df.to_parquet(output_path, index=False)
        logger.info("features_saved", path=str(output_path), records=len(df))
        return str(output_path)


async def run_feature_engineering(payload: Dict) -> Dict:
    """Entry point for feature engineering job."""
    agent = FeatureEngineeringAgent()
    
    date = payload.get("date", datetime.utcnow().date().isoformat())
    
    # Load data from clean paths
    era5_path = Path("data/clean/era5") / f"era5_{date}.nc"
    inmet_path = Path("data/clean/inmet") / f"inmet_{date}.parquet"
    nsrdb_path = Path("data/clean/nsrdb") / f"nsrdb_{date}.parquet"
    
    # Check if data exists
    if not era5_path.exists():
        logger.warning("era5_not_found", path=str(era5_path))
        return {
            "status": "completed",
            "features_path": "",
            "warning": "ERA5 data not found",
        }
    
    # Load data
    import xarray as xr
    era5_data = xr.open_dataset(era5_path)
    inmet_data = pd.read_parquet(inmet_path) if inmet_path.exists() else pd.DataFrame()
    nsrdb_data = pd.read_parquet(nsrdb_path) if nsrdb_path.exists() else pd.DataFrame()
    
    # Load asset metadata
    asset_metadata = await agent.load_asset_metadata()
    
    # Run feature engineering
    features = await agent.build_features(
        era5_data=era5_data,
        inmet_data=inmet_data,
        nsrdb_data=nsrdb_data,
        asset_metadata=asset_metadata,
        date=datetime.fromisoformat(date),
    )
    
    return {
        "status": "completed",
        "features_path": f"data/features/features_{date.replace('-', '')}.parquet",
        "records": len(features),
    }


async def run_full_pipeline(payload: Dict) -> Dict:
    """Run full pipeline: data sourcing -> preprocessing -> feature engineering -> forecasting -> decision."""
    logger.info("full_pipeline_start")
    
    # This would be called by PipelineAgent which enqueues sub-jobs
    # For direct execution, orchestrate the steps
    date = payload.get("date", datetime.utcnow().date().isoformat())
    subsystems = payload.get("subsystems", ["SE_CO", "NE", "S", "N"])
    horizons = payload.get("horizons", ["1h", "4h"])
    
    from src.orchestrator.job_queue import job_queue
    from src.agents.pipeline import PipelineAgent
    from ulid import ULID
    
    pipeline_agent = PipelineAgent(job_queue)
    
    result = await pipeline_agent.run_full_pipeline(
        date=datetime.fromisoformat(date),
        subsystems=subsystems,
        horizons=horizons,
    )
    
    return result