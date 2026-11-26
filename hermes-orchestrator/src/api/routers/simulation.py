from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from src.simulation.engine import simulation_engine
from src.simulation.scenarios import SCENARIOS

router = APIRouter(tags=["simulation"])


class SimulationStartRequest(BaseModel):
    scenario_id: str
    speed: int = 5


class SimulationSpeedRequest(BaseModel):
    speed: int


@router.get("/simulation/scenarios")
async def list_scenarios():
    """List all available simulation scenarios."""
    return {
        "scenarios": [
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
                "key_metrics": s["key_metrics"],
            }
            for s in SCENARIOS.values()
        ]
    }


@router.get("/simulation/state")
async def get_simulation_state():
    """Get current simulation state."""
    state = simulation_engine.get_state()
    return state


@router.post("/simulation/start")
async def start_simulation(request: SimulationStartRequest):
    """Start a simulation scenario."""
    if request.scenario_id not in SCENARIOS:
        raise HTTPException(status_code=404, detail="Cenário não encontrado")
    
    state = simulation_engine.start(request.scenario_id, speed=request.speed)
    return state


@router.post("/simulation/pause")
async def pause_simulation():
    """Pause/resume the simulation."""
    state = simulation_engine.pause()
    return state


@router.post("/simulation/speed")
async def set_simulation_speed(request: SimulationSpeedRequest):
    """Set simulation speed."""
    state = simulation_engine.set_speed(request.speed)
    return state


@router.post("/simulation/reset")
async def reset_simulation():
    """Reset the simulation to initial state."""
    state = simulation_engine.reset()
    return state


@router.post("/simulation/tick")
async def tick_simulation():
    """Advance simulation by one tick."""
    state = simulation_engine.tick_advance()
    return state


@router.get("/simulation/report")
async def get_simulation_report():
    """Get simulation executive report."""
    report = simulation_engine.get_report()
    return report