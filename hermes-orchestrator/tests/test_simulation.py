"""
Unit test for Simulation Engine (Fase 5)
"""
import pytest
from src.simulation.scenarios import SCENARIOS
from src.simulation.engine import simulation_engine


def test_scenarios_loaded():
    assert "SCENARIO_A" in SCENARIOS
    assert "SCENARIO_B" in SCENARIOS
    assert "SCENARIO_C" in SCENARIOS
    assert len(SCENARIOS["SCENARIO_A"]["ticks"]) == 61
    assert len(SCENARIOS["SCENARIO_B"]["ticks"]) == 46
    assert len(SCENARIOS["SCENARIO_C"]["ticks"]) == 41


def test_simulation_lifecycle():
    simulation_engine.reset()
    assert simulation_engine.status == "IDLE"

    state = simulation_engine.start("SCENARIO_A", speed=10)
    assert state["status"] == "RUNNING"
    assert state["active_scenario"]["id"] == "SCENARIO_A"

    state = simulation_engine.pause()
    assert state["status"] == "PAUSED"

    state = simulation_engine.pause()
    assert state["status"] == "RUNNING"

    # Advance 20 ticks to hit log events at tick 15 and 20
    for _ in range(20):
        state = simulation_engine.tick_advance()

    assert state["current_tick"] == 20
    assert len(state["agent_logs"]) > 0

    report = simulation_engine.get_report()
    assert "metrics" in report
    assert report["metrics"]["curtailment_mitigated_mwh"] == 340
