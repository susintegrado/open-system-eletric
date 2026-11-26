"""Deterministic 24-hour BESS dispatch optimizer with an hourly SoC grid."""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence


def optimize_bess_dispatch(
    hourly: Sequence[Dict[str, Any]],
    *,
    power_mw: float,
    energy_mwh: float,
    roundtrip_efficiency: float = 0.88,
    degradation_cost_brl_mwh: float = 35.0,
    poi_limit_mw: Optional[float] = None,
    initial_soc_pct: float = 50.0,
    soc_min_pct: float = 10.0,
    soc_max_pct: float = 90.0,
    soc_steps: int = 80,
) -> Dict[str, Any]:
    """Optimize dispatch by dynamic programming; positive dispatch discharges the battery."""
    if not hourly:
        return {"status": "em_preparacao", "steps": [], "objective_value_brl": 0.0}
    power_mw = max(0.0, float(power_mw))
    energy_mwh = max(1e-6, float(energy_mwh))
    efficiency = max(0.5, min(1.0, float(roundtrip_efficiency)))
    eta_charge = eta_discharge = efficiency ** 0.5
    low = energy_mwh * max(0.0, min(100.0, soc_min_pct)) / 100.0
    high = energy_mwh * max(soc_min_pct, min(100.0, soc_max_pct)) / 100.0
    initial = energy_mwh * max(0.0, min(100.0, initial_soc_pct)) / 100.0
    initial = min(high, max(low, initial))
    steps = max(10, int(soc_steps))
    soc_grid = [low + (high - low) * i / steps for i in range(steps + 1)]
    initial_index = min(range(len(soc_grid)), key=lambda i: abs(soc_grid[i] - initial))

    # Values are net operating contribution before any terminal value.
    values = [float("-inf")] * len(soc_grid)
    values[initial_index] = 0.0
    transitions: List[List[Optional[Dict[str, Any]]]] = []

    for point in hourly:
        price = max(0.0, float(point.get("price_brl_mwh") or 0.0))
        generation = max(0.0, float(point.get("generation_mw") or 0.0))
        curtailed = max(0.0, float(point.get("curtailed_mw") or 0.0))
        next_values = [float("-inf")] * len(soc_grid)
        transition: List[Optional[Dict[str, Any]]] = [None] * len(soc_grid)
        for before_index, before_value in enumerate(values):
            if before_value == float("-inf"):
                continue
            before_soc = soc_grid[before_index]
            for after_index, after_soc in enumerate(soc_grid):
                delta_soc = after_soc - before_soc
                charge_mwh = delta_soc / eta_charge if delta_soc > 0 else 0.0
                discharge_mwh = -delta_soc * eta_discharge if delta_soc < 0 else 0.0
                if charge_mwh > power_mw + 1e-9 or discharge_mwh > power_mw + 1e-9:
                    continue
                dispatch_mw = discharge_mwh if discharge_mwh else -charge_mwh
                if poi_limit_mw is not None and dispatch_mw > 0 and generation + dispatch_mw > poi_limit_mw + 1e-9:
                    continue
                absorbed_curtailment = min(charge_mwh, curtailed)
                grid_charge = max(0.0, charge_mwh - absorbed_curtailment)
                throughput = charge_mwh + discharge_mwh
                net = discharge_mwh * price - grid_charge * price - throughput * degradation_cost_brl_mwh
                candidate = before_value + net
                if candidate > next_values[after_index]:
                    next_values[after_index] = candidate
                    transition[after_index] = {
                        "previous_index": before_index,
                        "dispatch_mw": dispatch_mw,
                        "soc_before_mwh": before_soc,
                        "soc_after_mwh": after_soc,
                        "charge_mwh": charge_mwh,
                        "discharge_mwh": discharge_mwh,
                        "grid_charge_mwh": grid_charge,
                        "curtailment_absorbed_mwh": absorbed_curtailment,
                        "degradation_cost_brl": throughput * degradation_cost_brl_mwh,
                        "arbitrage_revenue_brl": discharge_mwh * price - grid_charge * price,
                    }
        transitions.append(transition)
        values = next_values

    # Keep the terminal energy near the initial SoC to avoid creating value by draining storage.
    terminal_index = min(
        (i for i, value in enumerate(values) if value != float("-inf")),
        key=lambda i: abs(soc_grid[i] - soc_grid[initial_index]),
        default=initial_index,
    )
    objective = values[terminal_index] if values[terminal_index] != float("-inf") else 0.0
    selected: List[Dict[str, Any]] = []
    state_index = terminal_index
    for idx in range(len(hourly) - 1, -1, -1):
        edge = transitions[idx][state_index]
        if edge is None:
            edge = {
                "dispatch_mw": 0.0, "soc_before_mwh": soc_grid[state_index],
                "soc_after_mwh": soc_grid[state_index], "charge_mwh": 0.0,
                "discharge_mwh": 0.0, "grid_charge_mwh": 0.0,
                "curtailment_absorbed_mwh": 0.0, "degradation_cost_brl": 0.0,
                "arbitrage_revenue_brl": 0.0,
            }
        selected.append({
            **edge,
            "event_time": hourly[idx].get("event_time"),
            "price_brl_mwh": float(hourly[idx].get("price_brl_mwh") or 0.0),
            "generation_mw": float(hourly[idx].get("generation_mw") or 0.0),
            "curtailed_mw": float(hourly[idx].get("curtailed_mw") or 0.0),
        })
        state_index = int(edge.get("previous_index", state_index))
    selected.reverse()

    for point in selected:
        point["bess_dispatch_mw"] = round(float(point.pop("dispatch_mw")), 3)
        point["soc_pct"] = round(float(point["soc_after_mwh"]) / energy_mwh * 100.0, 2)
        point["soc_before_mwh"] = round(float(point["soc_before_mwh"]), 3)
        point["soc_after_mwh"] = round(float(point["soc_after_mwh"]), 3)
        point["arbitrage_revenue_brl"] = round(float(point["arbitrage_revenue_brl"]), 2)
        point["degradation_cost_brl"] = round(float(point["degradation_cost_brl"]), 2)
        point["curtailment_absorbed_mwh"] = round(float(point["curtailment_absorbed_mwh"]), 3)
        point["action"] = "DESCARGA" if point["bess_dispatch_mw"] > 0 else "CARGA" if point["bess_dispatch_mw"] < 0 else "ESPERA"
    gross = sum(row["arbitrage_revenue_brl"] for row in selected)
    degradation = sum(row["degradation_cost_brl"] for row in selected)
    absorbed = sum(row["curtailment_absorbed_mwh"] for row in selected)
    return {
        "status": "calculado",
        "objective_value_brl": round(float(objective), 2),
        "gross_arbitrage_revenue_brl": round(gross, 2),
        "degradation_cost_brl": round(degradation, 2),
        "net_operating_value_brl": round(gross - degradation, 2),
        "curtailment_absorbed_mwh": round(absorbed, 3),
        "terminal_soc_pct": round(soc_grid[terminal_index] / energy_mwh * 100.0, 2),
        "benchmark_scope": "otimo sobre a curva de preços fornecida; não representa captura realizada futura",
        "steps": selected,
    }
