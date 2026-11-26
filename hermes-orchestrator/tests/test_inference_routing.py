"""
Tests for F0-T1: Specialist LightGBM (.pkl) routing by (subsystem, asset_type)
in `src/agents/forecasting/inference.py`.
"""
from pathlib import Path
import numpy as np
import pandas as pd
import pytest

from src.agents.forecasting.inference import (
    ConformalHeteroscedasticPredictor,
    ModelServer,
    normalize_subsystem_code,
    resolve_specialist_predictor,
)


def test_normalize_subsystem_code_maps_se_co_to_se():
    assert normalize_subsystem_code("SE_CO") == "SE"
    assert normalize_subsystem_code("se_co") == "SE"
    assert normalize_subsystem_code("SE") == "SE"
    assert normalize_subsystem_code("NE") == "NE"
    assert normalize_subsystem_code("S") == "S"
    assert normalize_subsystem_code("N") == "N"


def test_resolve_specialist_predictor_loads_s_wind_not_era5():
    predictor, is_fallback, key = resolve_specialist_predictor(subsystem="S", asset_type="wind")
    assert is_fallback is False
    assert key == ("S", "WIND")
    assert isinstance(predictor, ConformalHeteroscedasticPredictor)
    assert predictor.is_loaded is True
    assert predictor.model_dir.name == "S_WIND"


def test_resolve_specialist_predictor_maps_se_co_to_se_load():
    predictor, is_fallback, key = resolve_specialist_predictor(subsystem="SE_CO", asset_type="load")
    assert is_fallback is False
    assert key == ("SE", "LOAD")
    assert predictor.is_loaded is True
    assert predictor.model_dir.name == "SE_LOAD"


def test_resolve_specialist_predictor_all_16_targets_registered():
    for sub in ["NE", "SE_CO", "S", "N"]:
        for asset in ["WIND", "SOLAR", "HYDRO", "LOAD"]:
            pred, is_fb, key = resolve_specialist_predictor(subsystem=sub, asset_type=asset)
            assert is_fb is False, f"Unexpected fallback for {sub} {asset}"
            assert pred.is_loaded is True
            assert pred.model_dir.name == f"{key[0]}_{key[1]}"


def test_resolve_specialist_predictor_fallback_to_era5_when_unknown():
    predictor, is_fallback, key = resolve_specialist_predictor(subsystem="ALL", asset_type="BESS")
    assert is_fallback is True
    assert predictor.model_dir.name == "era5"


@pytest.mark.asyncio
async def test_model_server_predict_routes_by_subsystem_and_asset_type():
    server = ModelServer()
    await server.initialize()

    # Build a synthetic feature row matching S_WIND feature columns
    s_wind_pred, is_fb, _ = server.get_specialist_predictor("S", "wind")
    assert is_fb is False
    assert s_wind_pred.model_dir.name == "S_WIND"

    cols = s_wind_pred.feature_cols
    df_features = pd.DataFrame([np.ones(len(cols), dtype=float)], columns=cols)

    out = await server.predict(
        model_name="lightgbm_quantile",
        features=df_features.values,
        return_quantiles=True,
        subsystem="S",
        asset_type="wind",
    )
    assert "p10" in out and "p50" in out and "p90" in out
    assert out.get("routed_model_dir") == "S_WIND"
    assert out.get("used_era5_fallback") is False
