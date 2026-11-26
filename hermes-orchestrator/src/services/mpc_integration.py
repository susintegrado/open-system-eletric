"""
Integration Layer: Hermes Forecasts → MPC Engine
Converts probabilistic forecasts from our ML pipeline into MPC-ready atmospheric profiles.
"""
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
import math
import numpy as np
import logging

from src.services.mpc_engine import (
    run_mpc_simulation,
    create_default_config,
    SystemConfiguration,
    HourlyAtmosphericProfile,
    MPCSimulationResult,
    SolarParams, WindParams, HydroParams, BatteryParams,
    TariffConfig, GridConfig, TariffPeriodType
)

logger = logging.getLogger(__name__)


class ScenarioGenerationMethod(Enum):
    """Methods for generating scenarios from probabilistic forecasts."""
    QUANTILE_SAMPLING = "quantile_sampling"      # Sample from P10/P50/P90
    GAUSSIAN_COPULA = "gaussian_copula"           # Use correlation structure
    LATIN_HYPERCUBE = "latin_hypercube"           # Stratified sampling
    ENSEMBLE_MEMBERS = "ensemble_members"         # Use raw ensemble members


@dataclass
class ForecastScenario:
    """A single scenario from probabilistic forecast."""
    timestamp: datetime
    solar_irradiance_p10: float
    solar_irradiance_p50: float
    solar_irradiance_p90: float
    wind_speed_p10: float
    wind_speed_p50: float
    wind_speed_p90: float
    temperature_p10: float
    temperature_p50: float
    temperature_p90: float
    hydro_inflow_p10: float
    hydro_inflow_p50: float
    hydro_inflow_p90: float
    load_demand_p10: float
    load_demand_p50: float
    load_demand_p90: float


@dataclass
class MPCIntegrationConfig:
    """Configuration for MPC integration with Hermes forecasts."""
    # MPC Configuration
    prediction_horizon_hours: int = 24
    scenario_generation_method: ScenarioGenerationMethod = ScenarioGenerationMethod.QUANTILE_SAMPLING
    num_scenarios: int = 50
    
    # System Configuration (can override defaults)
    solar_capacity_kw: float = 5000.0
    wind_capacity_kw: float = 3000.0
    hydro_capacity_kw: float = 898.42
    battery_capacity_kwh: float = 4000.0
    
    # Tariff Configuration (Tarifa Branca defaults - 3h Ponta ANEEL RN 1.000/2021)
    tariff_ponta_start: int = 18
    tariff_ponta_end: int = 21
    tariff_rates: Dict[str, float] = None
    
    # MPC Behavior
    risk_aversion: float = 0.5  # 0 = risk neutral, 1 = highly risk averse (CVaR)
    use_stochastic_mpc: bool = True
    
    def __post_init__(self):
        if self.tariff_rates is None:
            self.tariff_rates = {
                'ponta': 1.88,
                'intermediario': 1.15,
                'foraPonta': 0.61,
                'injecaoCredito': 0.30,
                'convencional': 0.85
            }


@dataclass
class MPCOptimizationResult:
    """Result of MPC optimization with scenario analysis."""
    # Deterministic result (using P50 forecasts)
    deterministic_result: MPCSimulationResult
    
    # Stochastic results (if enabled)
    scenario_results: Optional[List[MPCSimulationResult]] = None
    expected_cost: Optional[float] = None
    cost_cvar_95: Optional[float] = None  # Conditional Value at Risk 95%
    cost_std: Optional[float] = None
    
    # Decision recommendations
    recommended_actions: List[Dict[str, Any]] = None
    
    # Metadata
    computation_time_seconds: float = 0.0
    num_scenarios_used: int = 0
    forecast_timestamp: datetime = None


class ForecastToMPCAdapter:
    """
    Adapts Hermes probabilistic forecasts to MPC Engine input format.
    
    This is the core integration layer that learns from the MPC solution
    by converting our probabilistic forecasts (P10/P50/P90) into 
    atmospheric profiles and scenario trees for stochastic MPC.
    """
    
    def __init__(self, config: MPCIntegrationConfig = None):
        self.config = config or MPCIntegrationConfig()
        self.system_config = self._build_system_config()
        logger.info(f"Initialized ForecastToMPCAdapter with {self.config.num_scenarios} scenarios")
    
    def _build_system_config(self) -> SystemConfiguration:
        """Build MPC SystemConfiguration from integration config."""
        tariff_config = TariffConfig(
            pontaStartHour=self.config.tariff_ponta_start,
            pontaEndHour=self.config.tariff_ponta_end,
            intermHours=[self.config.tariff_ponta_start - 1, self.config.tariff_ponta_end],
            rates=self.config.tariff_rates
        )
        
        return SystemConfiguration(
            solar=SolarParams(
                installedCapacityKw=self.config.solar_capacity_kw,
                tempCoefficient=-0.004,
                inverterEfficiency=0.96
            ),
            wind=WindParams(
                cutInSpeed=3.0,
                ratedSpeed=12.0,
                cutOutSpeed=25.0,
                ratedPowerKw=self.config.wind_capacity_kw
            ),
            hydro=HydroParams(
                headGrossMeters=50.0,
                penstockDiameterMeters=2.0,
                penstockLengthMeters=1000.0,
                turbineEfficiency=0.92,
                ratedPowerKw=self.config.hydro_capacity_kw,
                minTurbineFlowLps=100.0,
                maxTurbineFlowLps=2000.0,
                ecologicalFlowLps=50.0,
                reservoirMinVolumeM3=10000.0,
                reservoirMaxVolumeM3=100000.0,
                reservoirInitialVolumeM3=50000.0,
                reversiblePumping=True,
                pumpRatedPowerKw=838.22,
                maxPumpFlowLps=1500.0
            ),
            battery=BatteryParams(
                nominalCapacityKwh=self.config.battery_capacity_kwh,
                maxChargePowerKw=self.config.battery_capacity_kwh / 4,  # C/4 rate
                maxDischargePowerKw=self.config.battery_capacity_kwh / 4,
                chargeEfficiency=0.95,
                dischargeEfficiency=0.95,
                minSocPercent=15.0,
                maxSocPercent=90.0,
                initialSocPercent=50.0,
                degradationCostPerKwh=0.015
            ),
            tariff=tariff_config,
            grid=GridConfig(
                maxExportPowerKw=5000.0,
                contractedDemandKw=5000.0
            ),
            predictionHorizonHours=self.config.prediction_horizon_hours
        )
    
    def create_atmospheric_profile(
        self,
        timestamp: datetime,
        solar_p50: float,
        wind_p50: float,
        temp_p50: float,
        hydro_inflow_p50: float,
        load_p50: float
    ) -> HourlyAtmosphericProfile:
        """Create a single atmospheric profile point from P50 forecasts."""
        return HourlyAtmosphericProfile(
            hour=timestamp.hour,
            day=(timestamp - datetime(timestamp.year, 1, 1)).days,
            dayOfWeek=timestamp.weekday(),  # 0=Monday, 6=Sunday
            solarIrradiance=max(0.0, solar_p50),
            ambientTemperature=temp_p50,
            windSpeed=max(0.0, wind_p50),
            hydroInflowLps=max(0.0, hydro_inflow_p50),
            loadDemandKw=max(0.0, load_p50)
        )
    
    def create_profile_from_forecasts(
        self,
        forecast_data: List[Dict[str, Any]],
        start_time: datetime = None
    ) -> List[HourlyAtmosphericProfile]:
        """
        Convert Hermes forecast data to MPC atmospheric profiles.
        
        Expected forecast_data format (per timestamp):
        {
            'timestamp': datetime,
            'solar_p10': float, 'solar_p50': float, 'solar_p90': float,
            'wind_p10': float, 'wind_p50': float, 'wind_p90': float,
            'temp_p10': float, 'temp_p50': float, 'temp_p90': float,
            'hydro_inflow_p10': float, 'hydro_inflow_p50': float, 'hydro_inflow_p90': float,
            'load_p10': float, 'load_p50': float, 'load_p90': float,
        }
        """
        if start_time is None:
            start_time = datetime.now().replace(minute=0, second=0, microsecond=0)
        
        profiles = []
        for i, forecast in enumerate(forecast_data[:self.config.prediction_horizon_hours]):
            timestamp = forecast.get('timestamp', start_time + timedelta(hours=i))
            
            profile = self.create_atmospheric_profile(
                timestamp=timestamp,
                solar_p50=forecast.get('solar_p50', 0.0),
                wind_p50=forecast.get('wind_p50', 0.0),
                temp_p50=forecast.get('temp_p50', 25.0),
                hydro_inflow_p50=forecast.get('hydro_inflow_p50', 500.0),
                load_p50=forecast.get('load_p50', 4000.0)
            )
            profiles.append(profile)
        
        logger.info(f"Created {len(profiles)} atmospheric profiles for MPC")
        return profiles
    
    def generate_scenarios_from_quantiles(
        self,
        forecast_data: List[Dict[str, Any]],
        num_scenarios: int = None
    ) -> List[List[HourlyAtmosphericProfile]]:
        """
        Generate scenario tree from P10/P50/P90 quantiles using quantile sampling.
        
        For each timestamp, we have P10, P50, P90 for each variable.
        We sample from a piecewise linear distribution defined by these quantiles.
        """
        num_scenarios = num_scenarios or self.config.num_scenarios
        horizon = min(len(forecast_data), self.config.prediction_horizon_hours)
        
        scenarios = []
        
        for s in range(num_scenarios):
            scenario_profile = []
            
            for i in range(horizon):
                forecast = forecast_data[i]
                timestamp = forecast.get('timestamp', datetime.now() + timedelta(hours=i))
                
                # Sample from quantile-defined distribution for each variable
                solar = self._sample_from_quantiles(
                    forecast.get('solar_p10', 0),
                    forecast.get('solar_p50', 0),
                    forecast.get('solar_p90', 0)
                )
                wind = self._sample_from_quantiles(
                    forecast.get('wind_p10', 0),
                    forecast.get('wind_p50', 0),
                    forecast.get('wind_p90', 0)
                )
                temp = self._sample_from_quantiles(
                    forecast.get('temp_p10', 20),
                    forecast.get('temp_p50', 25),
                    forecast.get('temp_p90', 30)
                )
                hydro = self._sample_from_quantiles(
                    forecast.get('hydro_inflow_p10', 300),
                    forecast.get('hydro_inflow_p50', 500),
                    forecast.get('hydro_inflow_p90', 700)
                )
                load = self._sample_from_quantiles(
                    forecast.get('load_p10', 3500),
                    forecast.get('load_p50', 4000),
                    forecast.get('load_p90', 4500)
                )
                
                profile = HourlyAtmosphericProfile(
                    hour=timestamp.hour,
                    day=(timestamp - datetime(timestamp.year, 1, 1)).days,
                    dayOfWeek=timestamp.weekday(),
                    solarIrradiance=max(0.0, solar),
                    ambientTemperature=temp,
                    windSpeed=max(0.0, wind),
                    hydroInflowLps=max(0.0, hydro),
                    loadDemandKw=max(0.0, load)
                )
                scenario_profile.append(profile)
            
            scenarios.append(scenario_profile)
        
        logger.info(f"Generated {len(scenarios)} scenarios with {horizon} hours each")
        return scenarios
    
    def _sample_from_quantiles(self, p10: float, p50: float, p90: float) -> float:
        """
        Sample from a distribution defined by P10, P50, P90 quantiles.
        Uses piecewise linear interpolation between quantiles.
        """
        u = np.random.uniform(0, 1)
        
        if u <= 0.1:
            # Below P10 - extrapolate
            return p10 + (u / 0.1) * (p50 - p10) * 0.5
        elif u <= 0.5:
            # Between P10 and P50
            return p10 + ((u - 0.1) / 0.4) * (p50 - p10)
        elif u <= 0.9:
            # Between P50 and P90
            return p50 + ((u - 0.5) / 0.4) * (p90 - p50)
        else:
            # Above P90 - extrapolate
            return p90 + ((u - 0.9) / 0.1) * (p90 - p50) * 0.5
    
    def run_deterministic_mpc(
        self,
        forecast_data: List[Dict[str, Any]],
        start_time: datetime = None
    ) -> MPCSimulationResult:
        """Run deterministic MPC using P50 (median) forecasts."""
        import time
        start = time.time()
        
        profiles = self.create_profile_from_forecasts(forecast_data, start_time)
        result = run_mpc_simulation(profiles, self.system_config)
        
        elapsed = time.time() - start
        logger.info(f"Deterministic MPC completed in {elapsed:.2f}s")
        
        return result
    
    def run_stochastic_mpc(
        self,
        forecast_data: List[Dict[str, Any]],
        start_time: datetime = None,
        risk_measure: str = "expectation"  # "expectation" or "cvar"
    ) -> MPCOptimizationResult:
        """
        Run stochastic MPC using scenario generation from quantile forecasts.
        
        For true stochastic MPC, this would solve a multi-stage stochastic program.
        Here we approximate by:
        1. Generating multiple scenarios from quantiles
        2. Running deterministic MPC for each scenario
        3. Aggregating results (expected cost, CVaR, etc.)
        4. Recommending first-stage decisions robust across scenarios
        """
        import time
        start = time.time()
        
        # Run deterministic (P50) as baseline
        deterministic_result = self.run_deterministic_mpc(forecast_data, start_time)
        
        if not self.config.use_stochastic_mpc:
            return MPCOptimizationResult(
                deterministic_result=deterministic_result,
                computation_time_seconds=time.time() - start,
                num_scenarios_used=1,
                forecast_timestamp=start_time or datetime.now()
            )
        
        # Generate scenarios
        scenarios = self.generate_scenarios_from_quantiles(forecast_data)
        
        # Run MPC for each scenario
        scenario_results = []
        for i, scenario in enumerate(scenarios):
            try:
                result = run_mpc_simulation(scenario, self.system_config)
                scenario_results.append(result)
            except Exception as e:
                logger.warning(f"Scenario {i} failed: {e}")
                continue
        
        if not scenario_results:
            logger.warning("All scenarios failed, returning deterministic result")
            return MPCOptimizationResult(
                deterministic_result=deterministic_result,
                computation_time_seconds=time.time() - start,
                num_scenarios_used=1,
                forecast_timestamp=start_time or datetime.now()
            )
        
        # Aggregate statistics
        costs = [r.summary.totalCostMpc for r in scenario_results]
        expected_cost = np.mean(costs)
        cost_std = np.std(costs)
        
        # CVaR 95% (average of worst 5%)
        sorted_costs = np.sort(costs)
        n_tail = max(1, int(0.05 * len(sorted_costs)))
        cost_cvar_95 = np.mean(sorted_costs[-n_tail:])
        
        # Extract first-stage recommendations (first hour decisions)
        recommended_actions = self._extract_first_stage_recommendations(scenario_results)
        
        elapsed = time.time() - start
        
        return MPCOptimizationResult(
            deterministic_result=deterministic_result,
            scenario_results=scenario_results,
            expected_cost=expected_cost,
            cost_cvar_95=cost_cvar_95,
            cost_std=cost_std,
            recommended_actions=recommended_actions,
            computation_time_seconds=elapsed,
            num_scenarios_used=len(scenario_results),
            forecast_timestamp=start_time or datetime.now()
        )
    
    def _extract_first_stage_recommendations(
        self,
        scenario_results: List[MPCSimulationResult]
    ) -> List[Dict[str, Any]]:
        """Extract robust first-hour decisions across scenarios."""
        if not scenario_results:
            return []
        
        first_steps = [r.dispatchSeries[0] for r in scenario_results if r.dispatchSeries]
        
        if not first_steps:
            return []
        
        # Aggregate statistics for first hour
        actions = {
            'battery_charge_kw': np.mean([s.batteryChargeKw for s in first_steps]),
            'battery_discharge_kw': np.mean([s.batteryDischargeKw for s in first_steps]),
            'hydro_turbine_flow_lps': np.mean([s.hydroTurbineFlowLps for s in first_steps]),
            'hydro_pump_power_kw': np.mean([s.hydroPumpPowerKw for s in first_steps]),
            'grid_import_kw': np.mean([s.gridImportKw for s in first_steps]),
            'grid_export_kw': np.mean([s.gridExportKw for s in first_steps]),
            'solar_output_kw': np.mean([s.solarOutputKw for s in first_steps]),
            'wind_output_kw': np.mean([s.windOutputKw for s in first_steps]),
            'hydro_output_kw': np.mean([s.hydroTurbineOutputKw for s in first_steps]),
        }
        
        # Add uncertainty bounds (P10-P90 across scenarios)
        for key, values in {
            'battery_charge_kw': [s.batteryChargeKw for s in first_steps],
            'battery_discharge_kw': [s.batteryDischargeKw for s in first_steps],
            'hydro_turbine_flow_lps': [s.hydroTurbineFlowLps for s in first_steps],
            'grid_import_kw': [s.gridImportKw for s in first_steps],
        }.items():
            actions[f'{key}_p10'] = np.percentile(values, 10)
            actions[f'{key}_p90'] = np.percentile(values, 90)
        
        return [{
            'timestamp': datetime.now().isoformat(),
            'horizon': '1h',
            'actions': actions,
            'confidence': 'high' if len(scenario_results) > 20 else 'medium',
            'num_scenarios': len(scenario_results)
        }]


# ==========================================
# Hermes Forecast Data Fetcher (Integration with our pipeline)
# ==========================================

class HermesForecastFetcher:
    """
    Fetches probabilistic forecasts from Hermes database/pipeline
    and converts to format expected by ForecastToMPCAdapter.
    """
    
    def __init__(self, db_session=None):
        self.db_session = db_session
    
    def fetch_latest_forecasts(
        self,
        subsystem: str = "NE",
        horizon_hours: int = 24,
        model: str = "lightgbm_quantile"
    ) -> List[Dict[str, Any]]:
        """
        Fetch latest probabilistic forecasts from database.
        
        Returns data in format expected by ForecastToMPCAdapter:
        [{
            'timestamp': datetime,
            'solar_p10': float, 'solar_p50': float, 'solar_p90': float,
            'wind_p10': float, 'wind_p50': float, 'wind_p90': float,
            'temp_p10': float, 'temp_p50': float, 'temp_p90': float,
            'hydro_inflow_p10': float, 'hydro_inflow_p50': float, 'hydro_inflow_p90': float,
            'load_p10': float, 'load_p50': float, 'load_p90': float,
        }]
        """
        # This would query the database for our LightGBM quantile forecasts
        # For now, return synthetic data matching our forecast structure
        return self._generate_synthetic_forecasts(horizon_hours)
    
    def _generate_synthetic_forecasts(self, hours: int) -> List[Dict[str, Any]]:
        """Generate synthetic forecast data for testing."""
        import random
        random.seed(42)
        np.random.seed(42)
        
        base_time = datetime.now().replace(minute=0, second=0, microsecond=0)
        forecasts = []
        
        for h in range(hours):
            timestamp = base_time + timedelta(hours=h)
            hour = timestamp.hour
            
            # Solar: peak at noon, zero at night
            if 6 <= hour <= 18:
                solar_base = 800 * math.sin(math.pi * (hour - 6) / 12)
            else:
                solar_base = 0
            
            # Wind: more at night
            wind_base = 8 + 3 * math.sin(2 * math.pi * hour / 24)
            
            # Temperature
            temp_base = 25 + 5 * math.sin(math.pi * (hour - 6) / 12)
            
            # Hydro inflow (slowly varying)
            hydro_base = 500 + 100 * math.sin(2 * math.pi * h / 168)  # weekly cycle
            
            # Load: morning and evening peaks
            if 6 <= hour <= 10:
                load_base = 5500
            elif 18 <= hour <= 22:
                load_base = 6500
            else:
                load_base = 4000
            
            # Add uncertainty (P10/P50/P90 spread)
            forecasts.append({
                'timestamp': timestamp,
                'solar_p10': max(0, solar_base * 0.7),
                'solar_p50': max(0, solar_base),
                'solar_p90': max(0, solar_base * 1.2),
                'wind_p10': max(0, wind_base - 2),
                'wind_p50': max(0, wind_base),
                'wind_p90': max(0, wind_base + 2),
                'temp_p10': temp_base - 2,
                'temp_p50': temp_base,
                'temp_p90': temp_base + 2,
                'hydro_inflow_p10': hydro_base * 0.85,
                'hydro_inflow_p50': hydro_base,
                'hydro_inflow_p90': hydro_base * 1.15,
                'load_p10': load_base - 300,
                'load_p50': load_base,
                'load_p90': load_base + 300,
            })
        
        return forecasts


# ==========================================
# High-Level Integration Function
# ==========================================

def run_mpc_with_hermes_forecasts(
    forecast_data: List[Dict[str, Any]] = None,
    config: MPCIntegrationConfig = None,
    use_stochastic: bool = True
) -> MPCOptimizationResult:
    """
    High-level function to run MPC optimization with Hermes forecasts.
    
    This is the main entry point for the integration.
    """
    adapter = ForecastToMPCAdapter(config)
    
    if forecast_data is None:
        # Fetch from Hermes pipeline
        fetcher = HermesForecastFetcher()
        forecast_data = fetcher.fetch_latest_forecasts(
            horizon_hours=config.prediction_horizon_hours if config else 24
        )
    
    if use_stochastic and config and config.use_stochastic_mpc:
        return adapter.run_stochastic_mpc(forecast_data)
    else:
        deterministic_result = adapter.run_deterministic_mpc(forecast_data)
        return MPCOptimizationResult(
            deterministic_result=deterministic_result,
            computation_time_seconds=0.0,
            num_scenarios_used=1,
            forecast_timestamp=datetime.now()
        )


# ==========================================
# Example Usage & Testing
# ==========================================

if __name__ == "__main__":
    import math
    
    print("=" * 60)
    print("Hermes Forecast -> MPC Integration Layer")
    print("=" * 60)
    
    # Create integration config
    config = MPCIntegrationConfig(
        prediction_horizon_hours=24,
        num_scenarios=30,
        use_stochastic_mpc=True,
        solar_capacity_kw=5000.0,
        wind_capacity_kw=3000.0,
        hydro_capacity_kw=898.42,
        battery_capacity_kwh=4000.0
    )
    
    # Create adapter
    adapter = ForecastToMPCAdapter(config)
    
    # Generate synthetic forecast data (simulating Hermes pipeline output)
    fetcher = HermesForecastFetcher()
    forecast_data = fetcher.fetch_latest_forecasts(horizon_hours=24)
    
    print(f"\nFetched {len(forecast_data)} hours of probabilistic forecasts")
    print(f"Sample: solar_p50={forecast_data[12]['solar_p50']:.0f} W/m², "
          f"wind_p50={forecast_data[12]['wind_p50']:.1f} m/s, "
          f"load_p50={forecast_data[18]['load_p50']:.0f} kW")
    
    # Run deterministic MPC
    print("\n--- Running Deterministic MPC (P50) ---")
    det_result = adapter.run_deterministic_mpc(forecast_data)
    print(f"Cost: R$ {det_result.summary.totalCostMpc:,.2f}")
    print(f"Savings vs Baseline: {det_result.summary.savingsPercentVsBaseline:.1f}%")
    print(f"Peak Reduction: {det_result.summary.pontaPeakReductionPercent:.1f}%")
    
    # Run Stochastic MPC
    print("\n--- Running Stochastic MPC (30 scenarios) ---")
    stoch_result = adapter.run_stochastic_mpc(forecast_data)
    
    print(f"Deterministic Cost: R$ {stoch_result.deterministic_result.summary.totalCostMpc:,.2f}")
    print(f"Expected Cost (stochastic): R$ {stoch_result.expected_cost:,.2f}")
    print(f"Cost Std Dev: R$ {stoch_result.cost_std:,.2f}")
    print(f"CVaR 95%: R$ {stoch_result.cost_cvar_95:,.2f}")
    print(f"Scenarios used: {stoch_result.num_scenarios_used}")
    print(f"Computation time: {stoch_result.computation_time_seconds:.2f}s")
    
    if stoch_result.recommended_actions:
        print(f"\nFirst-hour recommendations:")
        actions = stoch_result.recommended_actions[0]['actions']
        print(f"  Battery charge: {actions['battery_charge_kw']:.0f} kW (P10-P90: {actions['battery_charge_kw_p10']:.0f}-{actions['battery_charge_kw_p90']:.0f})")
        print(f"  Battery discharge: {actions['battery_discharge_kw']:.0f} kW")
        print(f"  Hydro turbine flow: {actions['hydro_turbine_flow_lps']:.0f} L/s")
        print(f"  Grid import: {actions['grid_import_kw']:.0f} kW")
    
    print("\n[OK] Integration layer test completed!")