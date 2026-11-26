"""
Hermes Orchestrator - Simulation Engine (Fase 5)
State machine and real-time telemetry injector for stress testing.
"""
import asyncio
from typing import Dict, Any, Optional
from datetime import datetime, timezone
import structlog

from src.simulation.scenarios import SCENARIOS

logger = structlog.get_logger(__name__)


class SimulationEngine:
    def __init__(self):
        self.active_scenario_id: Optional[str] = None
        self.status: str = "IDLE"  # IDLE, RUNNING, PAUSED, COMPLETED
        self.speed: int = 5  # 1x, 5x, 10x
        self.current_tick_idx: int = 0
        self.simulated_logs: list = []
        self._task: Optional[asyncio.Task] = None

    def list_scenarios(self) -> list:
        return [
            {
                "id": s["id"],
                "name": s["name"],
                "subtitle": s["subtitle"],
                "subsystem": s["subsystem"],
                "duration_ticks": s["duration_ticks"],
                "start_sim_time": s["start_sim_time"],
                "end_sim_time": s["end_sim_time"],
                "description": s["description"],
                "severity": s["severity"],
                "icon": s["icon"],
            }
            for s in SCENARIOS.values()
        ]

    def start(self, scenario_id: str, speed: int = 5) -> dict:
        if scenario_id not in SCENARIOS:
            raise ValueError(f"Unknown scenario ID: {scenario_id}")

        self.active_scenario_id = scenario_id
        self.speed = speed
        self.status = "RUNNING"
        self.current_tick_idx = 0
        self.simulated_logs = []
        
        logger.info("simulation_started", scenario_id=scenario_id, speed=speed)
        return self.get_state()

    def pause(self) -> dict:
        if self.status == "RUNNING":
            self.status = "PAUSED"
            logger.info("simulation_paused")
        elif self.status == "PAUSED":
            self.status = "RUNNING"
            logger.info("simulation_resumed")
        return self.get_state()

    def set_speed(self, speed: int) -> dict:
        if speed in [1, 5, 10]:
            self.speed = speed
            logger.info("simulation_speed_changed", speed=speed)
        return self.get_state()

    def reset(self) -> dict:
        self.status = "IDLE"
        self.active_scenario_id = None
        self.current_tick_idx = 0
        self.simulated_logs = []
        logger.info("simulation_reset")
        return self.get_state()

    def tick_advance(self) -> dict:
        if not self.active_scenario_id or self.status not in ["RUNNING", "PAUSED"]:
            return self.get_state()

        scenario = SCENARIOS[self.active_scenario_id]
        max_ticks = scenario["duration_ticks"]

        if self.status == "RUNNING":
            self.current_tick_idx = min(self.current_tick_idx + 1, max_ticks)
            
            # Accumulate logs for current tick
            tick_data = scenario["ticks"][self.current_tick_idx]
            for log_item in tick_data.get("agent_logs", []):
                if log_item and log_item not in self.simulated_logs:
                    self.simulated_logs.append(log_item)

            if self.current_tick_idx >= max_ticks:
                self.status = "COMPLETED"
                logger.info("simulation_completed", scenario_id=self.active_scenario_id)

        return self.get_state()

    def get_state(self) -> dict:
        if not self.active_scenario_id or self.active_scenario_id not in SCENARIOS:
            return {
                "active_scenario": None,
                "status": "IDLE",
                "speed": self.speed,
                "current_tick": 0,
                "max_ticks": 0,
                "simulated_time": "17:00",
                "solar_mw": 5400.0,
                "demand_mw": 11200.0,
                "hydro_mw": 4800.0,
                "bess_mw": 0.0,
                "frequency_hz": 60.00,
                "erac_margin_hz": 1.00,
                "active_alert": None,
                "agent_logs": [],
            }

        scenario = SCENARIOS[self.active_scenario_id]
        tick_idx = min(self.current_tick_idx, len(scenario["ticks"]) - 1)
        current_tick = scenario["ticks"][tick_idx]

        return {
            "active_scenario": {
                "id": scenario["id"],
                "name": scenario["name"],
                "subtitle": scenario["subtitle"],
                "subsystem": scenario["subsystem"],
                "severity": scenario["severity"],
            },
            "status": self.status,
            "speed": self.speed,
            "current_tick": self.current_tick_idx,
            "max_ticks": scenario["duration_ticks"],
            "simulated_time": current_tick["time"],
            "solar_mw": current_tick["solar_mw"],
            "demand_mw": current_tick["demand_mw"],
            "hydro_mw": current_tick["hydro_mw"],
            "bess_mw": current_tick["bess_mw"],
            "frequency_hz": current_tick["frequency_hz"],
            "erac_margin_hz": current_tick["erac_margin_hz"],
            "active_alert": current_tick["active_alert"],
            "agent_logs": self.simulated_logs,
        }

    def get_report(self) -> dict:
        if not self.active_scenario_id or self.active_scenario_id not in SCENARIOS:
            return {"error": "No active scenario selected"}

        scenario = SCENARIOS[self.active_scenario_id]
        return {
            "scenario": {
                "id": scenario["id"],
                "name": scenario["name"],
                "subtitle": scenario["subtitle"],
                "subsystem": scenario["subsystem"],
                "description": scenario["description"],
            },
            "status": self.status,
            "metrics": scenario["key_metrics"],
            "agent_timeline": self.simulated_logs,
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }


# Global singleton instance
simulation_engine = SimulationEngine()
