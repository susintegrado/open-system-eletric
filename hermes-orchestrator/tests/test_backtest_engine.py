"""Tests for backtest engine (refactored in Phase 2 v4.0 without LegacyRecommendation)."""
from datetime import datetime, timedelta
import pytest

from src.services.backtest_engine import (
    BacktestConfig,
    BacktestEngine,
    DispatchResult,
)


def test_backtest_engine_compute_metrics(tmp_path):
    """Test BacktestEngine metric computation and savings vs baseline."""
    start = datetime(2026, 2, 1, 0, 0)
    end = datetime(2026, 2, 2, 0, 0)
    cfg = BacktestConfig(
        start_date=start,
        end_date=end,
        subsystem="NE",
        horizon_hours=6,
        num_scenarios=5,
        output_dir=str(tmp_path),
    )
    engine = BacktestEngine(cfg)

    results = {
        "mpc_stochastic": [
            DispatchResult(
                timestamp=start + timedelta(hours=h),
                method="mpc_stochastic",
                total_cost=800.0,
                grid_import_kwh=1000.0,
                grid_export_kwh=50.0,
                battery_charge_kwh=200.0,
                battery_discharge_kwh=180.0,
                hydro_turbine_mwh=1.2,
                hydro_pump_mwh=0.0,
                curtailed_mwh=0.0,
                actions={"battery_discharge_kw": 180.0},
                computation_time=0.05,
            )
            for h in range(4)
        ],
        "highs_lp": [
            DispatchResult(
                timestamp=start + timedelta(hours=h),
                method="highs_lp",
                total_cost=1000.0,
                grid_import_kwh=1200.0,
                grid_export_kwh=0.0,
                battery_charge_kwh=100.0,
                battery_discharge_kwh=80.0,
                hydro_turbine_mwh=1.0,
                hydro_pump_mwh=0.0,
                curtailed_mwh=5.0,
                actions={},
                computation_time=0.02,
            )
            for h in range(4)
        ],
        "conventional": [
            DispatchResult(
                timestamp=start + timedelta(hours=h),
                method="conventional",
                total_cost=1200.0,
                grid_import_kwh=1400.0,
                grid_export_kwh=0.0,
                battery_charge_kwh=0.0,
                battery_discharge_kwh=0.0,
                hydro_turbine_mwh=0.0,
                hydro_pump_mwh=0.0,
                curtailed_mwh=10.0,
                actions={},
                computation_time=0.0,
            )
            for h in range(4)
        ],
    }

    metrics = engine._compute_metrics(results)
    assert "mpc_stochastic" in metrics
    assert "highs_lp" in metrics
    assert "conventional" in metrics
    assert metrics["mpc_stochastic"].total_cost == pytest.approx(3200.0)
    assert metrics["highs_lp"].total_cost == pytest.approx(4000.0)
    assert metrics["mpc_stochastic"].vs_baseline_savings_pct == pytest.approx(20.0)
    assert metrics["mpc_stochastic"].vs_conventional_savings_pct == pytest.approx(33.3333, rel=1e-3)
