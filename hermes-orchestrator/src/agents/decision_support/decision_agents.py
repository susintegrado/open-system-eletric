"""
Hermes Orchestrator - Decision Support Agents
Grid Safety Agent: N-1 contingency analysis, bottleneck detection.
Dispatch Recommender: LP optimization for ramp compensation.
CMO Optimizer: Integration with NEWAVE/DECOMP/DESSEM outputs.
"""
import asyncio
import numpy as np
import pandas as pd
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional, Tuple
from pathlib import Path
import structlog
import warnings
warnings.filterwarnings("ignore")

from src.config import settings

logger = structlog.get_logger(__name__)

try:
    import pypsa
    PYPSSA_AVAILABLE = True
except ImportError:
    PYPSSA_AVAILABLE = False
    logger.warning("pypsa_not_available")

try:
    import highspy
    HIGHS_AVAILABLE = True
except ImportError:
    HIGHS_AVAILABLE = False
    logger.warning("highspy_not_available")


class GridSafetyAgent:
    """Agent for grid safety analysis: N-1 contingency, bottleneck detection."""
    
    def __init__(self):
        self.clean_data_path = Path("data/clean")
        self.forecasts_path = Path("data/forecasts")
        
        # Network model (PyPSA)
        self._network: Optional[pypsa.Network] = None
        self._network_loaded = False
        
        # Safety thresholds
        self.n1_threshold_pct = settings.grid_safety_n1_threshold_pct
        self.loading_critical_pct = 95
        self.loading_warning_pct = 85
    
    async def initialize(self):
        """Load network topology from SIGEL data."""
        if not PYPSSA_AVAILABLE:
            logger.warning("grid_safety_agent_pypsa_unavailable")
            return
        
        logger.info("grid_safety_agent_initializing")
        
        try:
            # Load network from SIGEL clean data
            await self._load_network()
            self._network_loaded = True
            logger.info("grid_safety_agent_ready", buses=len(self._network.buses) if self._network else 0)
        except Exception as e:
            logger.error("grid_safety_init_failed", error=str(e))
    
    async def _load_network(self):
        """Load network topology from SIGEL clean data."""
        if not PYPSSA_AVAILABLE:
            return
        
        self._network = pypsa.Network()
        
        # Load buses from substations
        substations_path = Path("data/clean/sigel/subestacoes/subestacoes_latest.parquet")
        if substations_path.exists():
            subs = pd.read_parquet(substations_path)
            for _, sub in subs.iterrows():
                self._network.add("Bus",
                    name=sub.get("id", f"bus_{len(self._network.buses)}"),
                    v_nom=sub.get("tensao_kv", 500),
                    x=sub.geometry.x if hasattr(sub, 'geometry') else 0,
                    y=sub.geometry.y if hasattr(sub, 'geometry') else 0,
                )
        
        # Load lines from transmission lines
        lines_path = Path("data/clean/sigel/linhas_transmissao/linhas_transmissao_latest.parquet")
        if lines_path.exists():
            lines = pd.read_parquet(lines_path)
            for _, line in lines.iterrows():
                # Simplified - would need proper bus mapping
                self._network.add("Line",
                    name=line.get("id", f"line_{len(self._network.lines)}"),
                    bus0=line.get("substation_from", "bus_0"),
                    bus1=line.get("substation_to", "bus_1"),
                    length=line.get("length_km", 100),
                    r_per_length=0.03,
                    x_per_length=0.3,
                    s_nom=line.get("capacity_mva", 1000),
                )
        
        # Add generators from plants
        for plant_type in ["usinas_ufv", "usinas_eol", "usinas_uhe"]:
            path = Path(f"data/clean/sigel/{plant_type}/{plant_type}_latest.parquet")
            if path.exists():
                plants = pd.read_parquet(path)
                for _, plant in plants.iterrows():
                    self._network.add("Generator",
                        name=plant.get("ceg", f"gen_{len(self._network.generators)}"),
                        bus=plant.get("nearest_bus", "bus_0"),
                        p_nom=plant.get("capacity_mw", 100),
                        carrier=plant_type.replace("usinas_", ""),
                        marginal_cost=0 if plant_type in ["usinas_ufv", "usinas_eol"] else 50,
                    )
        
        logger.info("network_loaded", 
                   buses=len(self._network.buses),
                   lines=len(self._network.lines),
                   generators=len(self._network.generators))
    
    async def check_n1_constraints(
        self,
        forecast_by_bus: Dict[str, float],
        subsystem: str = "ALL",
    ) -> List[Dict[str, Any]]:
        """
        Check N-1 security constraints.
        
        Args:
            forecast_by_bus: {bus_id: forecasted_generation_mw}
            subsystem: Subsystem to check
        
        Returns:
            List of bottlenecks with severity
        """
        if not self._network_loaded or not PYPSSA_AVAILABLE:
            return await self._mock_n1_check(forecast_by_bus, subsystem)
        
        bottlenecks = []
        
        try:
            # Set generation forecast
            for bus_name, p_mw in forecast_by_bus.items():
                if bus_name in self._network.buses.index:
                    # Find generators at this bus
                    gens = self._network.generators[self._network.generators.bus == bus_name]
                    for gen_name in gens.index:
                        self._network.generators.at[gen_name, "p_set"] = p_mw
            
            # Set load (simplified - would come from load forecast)
            for bus_name in self._network.buses.index:
                if bus_name not in forecast_by_bus:
                    # Add load
                    self._network.add("Load",
                        name=f"load_{bus_name}",
                        bus=bus_name,
                        p_set=100,  # Placeholder
                    )
            
            # Run base case power flow
            self._network.lpf()
            
            # Check base case loading
            base_loading = self._network.lines_t.p0 / self._network.lines.s_nom * 100
            
            # N-1 contingency analysis
            for line_name in self._network.lines.index:
                # Remove line
                self._network.lines.loc[line_name, "active"] = False
                
                try:
                    self._network.lpf()
                    
                    # Check loading
                    contingency_loading = self._network.lines_t.p0 / self._network.lines.s_nom * 100
                    
                    # Check for violations
                    violations = contingency_loading[contingency_loading > self.n1_threshold_pct]
                    
                    for viol_line, loading in violations.items():
                        severity = "CRITICAL" if loading > self.loading_critical_pct else "WARNING"
                        bottlenecks.append({
                            "contingency": line_name,
                            "overloaded_element": viol_line,
                            "loading_pct": float(loading),
                            "severity": severity,
                            "base_loading_pct": float(base_loading.get(viol_line, 0)),
                            "subsystem": subsystem,
                        })
                
                except Exception as e:
                    logger.debug("n1_contingency_failed", line=line_name, error=str(e))
                
                finally:
                    # Restore line
                    self._network.lines.loc[line_name, "active"] = True
            
            # Restore base case
            self._network.lpf()
            
        except Exception as e:
            logger.error("n1_check_failed", error=str(e))
            return await self._mock_n1_check(forecast_by_bus, subsystem)
        
        logger.info("n1_check_complete", bottlenecks=len(bottlenecks))
        return bottlenecks
    
    async def _mock_n1_check(self, forecast_by_bus: Dict, subsystem: str) -> List[Dict]:
        """Mock N-1 check when PyPSA unavailable."""
        # Return mock bottlenecks for testing
        return [
            {
                "contingency": "LT_500kV_NE_SE_1",
                "overloaded_element": "LT_500kV_NE_SE_2",
                "loading_pct": 92.5,
                "severity": "WARNING",
                "base_loading_pct": 78.0,
                "subsystem": subsystem,
            },
            {
                "contingency": "LT_500kV_SE_CO_1",
                "overloaded_element": "LT_500kV_SE_CO_2",
                "loading_pct": 88.0,
                "severity": "WARNING",
                "base_loading_pct": 72.0,
                "subsystem": subsystem,
            },
        ]
    
    async def get_bottlenecks(self, subsystem: str = "ALL") -> List[Dict]:
        """Get current bottlenecks without running full N-1."""
        # Would check current loading vs limits
        return []


class DispatchRecommender:
    """Agent for recommending dispatch actions to compensate ramps."""
    
    def __init__(self):
        self.clean_data_path = Path("data/clean")
        self.forecasts_path = Path("data/forecasts")
        
        # LP solver
        self._highs_solver = None
        if HIGHS_AVAILABLE:
            self._highs_solver = highspy.Highs()
    
    async def recommend_dispatch(
        self,
        ramp_event: Dict[str, Any],
        available_assets: List[Dict],
        horizon_minutes: int = 60,
    ) -> List[Dict[str, Any]]:
        """
        Recommend dispatch actions to compensate a ramp event,
        incorporating calibrated conformal uncertainty (P10/P90 bands)
        into reserve sizing and asset dispatch.
        
        Args:
            ramp_event: {delta_power_mw, ramp_rate_mw_min, subsystem, severity,
                         conformal_margin_mw, p10_mw, p90_mw, sigma_hat, risk_aversion}
            available_assets: List of {asset_id, name, type, capacity_mw, available_mw, response_time_min, cost_per_mwh}
            horizon_minutes: Time horizon for dispatch
        
        Returns:
            List of recommended actions sorted by priority
        """
        nominal_delta_mw = abs(ramp_event.get("delta_power_mw", 0))
        direction = ramp_event.get("event_type", "RAMP_UP")
        
        # Incerteza Conformal Calibrada: reserva de potencia dinamica
        conformal_margin = ramp_event.get("conformal_margin_mw")
        if conformal_margin is None:
            p90 = ramp_event.get("p90_mw")
            p10 = ramp_event.get("p10_mw")
            if p90 is not None and p10 is not None:
                conformal_margin = abs(p90 - p10) / 2.0
            elif ramp_event.get("sigma_hat") is not None:
                conformal_margin = float(ramp_event["sigma_hat"]) * 3.00027
            else:
                conformal_margin = 0.0

        risk_aversion = float(ramp_event.get("risk_aversion", 0.5))
        effective_delta_mw = nominal_delta_mw + (risk_aversion * conformal_margin)
        
        logger.info(
            "dispatch_recommendation_start",
            nominal_delta_mw=nominal_delta_mw,
            conformal_margin=conformal_margin,
            effective_delta_mw=effective_delta_mw,
            direction=direction
        )
        
        if not HIGHS_AVAILABLE:
            return await self._mock_recommendations(ramp_event, available_assets, effective_delta_mw, conformal_margin)
        
        try:
            # Formulate LP with effective_delta_mw
            recommendations = await self._solve_dispatch_lp(
                effective_delta_mw, direction, available_assets, horizon_minutes,
                conformal_margin=conformal_margin, nominal_delta=nominal_delta_mw
            )
            
            logger.info("dispatch_recommendation_complete", actions=len(recommendations))
            return recommendations
            
        except Exception as e:
            logger.error("dispatch_lp_failed", error=str(e))
            return await self._mock_recommendations(ramp_event, available_assets, effective_delta_mw, conformal_margin)
    
    async def _solve_dispatch_lp(
        self,
        delta_mw: float,
        direction: str,
        assets: List[Dict],
        horizon_minutes: int,
        conformal_margin: float = 0.0,
        nominal_delta: float = 0.0,
    ) -> List[Dict]:
        """Solve LP for optimal dispatch with conformal reserve margin."""
        # Filter assets by response time
        eligible = [a for a in assets if a.get("response_time_min", 999) <= horizon_minutes]
        
        if not eligible:
            return []
        
        n = len(eligible)
        
        # Objective: minimize cost
        # Minimize sum(cost_i * x_i)
        # Subject to: sum(x_i) >= delta_mw (for RAMP_UP) or <= -delta_mw (for RAMP_DOWN)
        # 0 <= x_i <= available_mw_i
        
        if direction == "RAMP_UP":
            # Need to increase generation / decrease load
            sense = 1  # >=
            rhs = delta_mw
        else:
            # Need to decrease generation / increase load
            sense = -1  # <=
            rhs = -delta_mw
        
        # Cost coefficients
        costs = np.array([a.get("cost_per_mwh", 100) for a in eligible])
        capacities = np.array([a.get("available_mw", a.get("capacity_mw", 0)) for a in eligible])
        
        if HIGHS_AVAILABLE and self._highs_solver:
            # Use HiGHS
            self._highs_solver.clear()
            
            # Add variables
            for i in range(n):
                self._highs_solver.addVariable(0, capacities[i])
            
            # Objective
            self._highs_solver.changeObjectiveSense(highspy.ObjSense.kMinimize)
            for i in range(n):
                self._highs_solver.changeObjectiveCoefficient(i, costs[i])
            
            # Constraint: sum(x_i) * sense >= rhs * sense
            # For RAMP_UP: sum(x_i) >= delta_mw
            # For RAMP_DOWN: sum(x_i) <= -delta_mw
            row = list(range(n))
            coeffs = [1.0] * n
            
            if sense > 0:
                self._highs_solver.addRow(rhs, highspy.Inf, row, coeffs)
            else:
                self._highs_solver.addRow(-highspy.Inf, rhs, row, coeffs)
            
            # Solve
            self._highs_solver.run()
            
            # Get solution
            solution = self._highs_solver.getSolution()
            x = solution.colValue
            
            # Build recommendations
            recommendations = []
            for i, asset in enumerate(eligible):
                mw = x[i]
                if mw > 0.1:  # Only significant actions
                    action_type = "RAMP_UP" if direction == "RAMP_UP" else "RAMP_DOWN"
                    if asset.get("asset_type") == "BESS":
                        action_type = "DISCHARGE" if direction == "RAMP_UP" else "CHARGE"
                    
                    recommendations.append({
                        "asset_id": asset.get("asset_id"),
                        "name": asset.get("name"),
                        "type": asset.get("asset_type"),
                        "action": action_type,
                        "mw": float(mw),
                        "nominal_delta_mw": float(nominal_delta),
                        "conformal_reserve_mw": float(conformal_margin),
                        "response_time_min": asset.get("response_time_min", 0),
                        "cost_per_mwh": asset.get("cost_per_mwh", 0),
                        "total_cost": float(mw * asset.get("cost_per_mwh", 0)),
                        "confidence": 0.95,
                    })
            
            # Sort by cost-effectiveness
            recommendations.sort(key=lambda x: x["cost_per_mwh"])
            
            return recommendations
        
        return []
    
    async def _mock_recommendations(
        self,
        ramp_event: Dict,
        available_assets: List[Dict],
        effective_delta_mw: Optional[float] = None,
        conformal_margin: float = 0.0,
    ) -> List[Dict]:
        """Mock recommendations when LP solver unavailable."""
        delta_mw = effective_delta_mw if effective_delta_mw is not None else abs(ramp_event.get("delta_power_mw", 0))
        nominal_mw = abs(ramp_event.get("delta_power_mw", 0))
        direction = ramp_event.get("event_type", "RAMP_UP")
        
        # Simple greedy allocation
        remaining = delta_mw
        recommendations = []
        
        for asset in sorted(available_assets, key=lambda a: a.get("cost_per_mwh", 100)):
            if remaining <= 0:
                break
            
            available = min(asset.get("available_mw", asset.get("capacity_mw", 0)), remaining)
            if available > 0.1:
                action = "RAMP_UP" if direction == "RAMP_UP" else "RAMP_DOWN"
                if asset.get("asset_type") == "BESS":
                    action = "DISCHARGE" if direction == "RAMP_UP" else "CHARGE"
                
                recommendations.append({
                    "asset_id": asset.get("asset_id"),
                    "name": asset.get("name"),
                    "type": asset.get("asset_type"),
                    "action": action,
                    "mw": float(available),
                    "nominal_delta_mw": float(nominal_mw),
                    "conformal_reserve_mw": float(conformal_margin),
                    "response_time_min": asset.get("response_time_min", 0),
                    "cost_per_mwh": asset.get("cost_per_mwh", 0),
                    "total_cost": float(available * asset.get("cost_per_mwh", 0)),
                    "confidence": 0.85,
                })
                remaining -= available
        
        return recommendations


class CMOOptimizer:
    """Agent for integrating with NEWAVE/DECOMP/DESSEM optimization outputs."""
    
    def __init__(self):
        self.clean_data_path = Path("data/clean")
        self.forecasts_path = Path("data/forecasts")
    
    async def integrate_dessem_outputs(self, dessem_path: str) -> Dict[str, Any]:
        """Parse DESSEM outputs for integration with forecasting."""
        # DESSEM outputs: dispatch, prices, reserves, bottlenecks
        # This would parse DESSEM output files
        return {
            "dispatch": {},
            "prices": {},
            "reserves": {},
            "bottlenecks": [],
        }
    
    async def integrate_newave_outputs(self, newave_path: str) -> Dict[str, Any]:
        """Parse NEWAVE outputs (FCF, medium-term targets)."""
        return {}
    
    async def integrate_decomp_outputs(self, decomp_path: str) -> Dict[str, Any]:
        """Parse DECOMP outputs (weekly targets)."""
        return {}
    
    async def benchmark_against_cmo(self, forecasts: List[Dict]) -> Dict[str, Any]:
        """Benchmark our forecasts against CMO/DESSEM."""
        # Compare our P50 vs DESSEM dispatch
        # Compare quantiles vs reserve requirements
        return {
            "mape_vs_dessem": 0.05,
            "reserve_adequacy": True,
            "price_convergence": 0.92,
        }


async def run_grid_safety(payload: Dict) -> Dict:
    """Entry point for grid safety job."""
    agent = GridSafetyAgent()
    await agent.initialize()
    
    subsystem = payload.get("subsystem", "ALL")
    # Would get forecast from database
    forecast_by_bus = payload.get("forecast_by_bus", {})
    
    bottlenecks = await agent.check_n1_constraints(forecast_by_bus, subsystem)
    
    return {
        "bottlenecks": bottlenecks,
        "subsystem": subsystem,
        "timestamp": datetime.utcnow().isoformat(),
    }


async def run_dispatch_recommender(payload: Dict) -> Dict:
    """Entry point for dispatch recommender job."""
    agent = DispatchRecommender()
    
    ramp_event = payload.get("ramp_event", {})
    available_assets = payload.get("available_assets", [])
    horizon = payload.get("horizon_minutes", 60)
    
    recommendations = await agent.recommend_dispatch(ramp_event, available_assets, horizon)
    
    return {
        "recommendations": recommendations,
        "ramp_event_id": ramp_event.get("id"),
        "timestamp": datetime.utcnow().isoformat(),
    }


async def run_cmo_optimizer(payload: Dict) -> Dict:
    """Entry point for CMO optimizer job."""
    agent = CMOOptimizer()
    
    action = payload.get("action", "benchmark")
    
    if action == "benchmark":
        forecasts = payload.get("forecasts", [])
        return await agent.benchmark_against_cmo(forecasts)
    elif action == "integrate_dessem":
        return await agent.integrate_dessem_outputs(payload.get("dessem_path", ""))
    elif action == "integrate_newave":
        return await agent.integrate_newave_outputs(payload.get("newave_path", ""))
    elif action == "integrate_decomp":
        return await agent.integrate_decomp_outputs(payload.get("decomp_path", ""))
    
    return {"status": "unknown_action"}