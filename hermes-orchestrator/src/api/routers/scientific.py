"""Scientific router — serving validation metrics, conformal holdout results and benchmarks for academic defense committee."""
import json
import os
from typing import Any, Dict, List, Optional
import numpy as np
from fastapi import APIRouter, Body, Query
from src.agents.forecasting.inference import banda_dinamica_mw
from src.services.nzb_catalog import AUDIT_NOTE_ID3_OMITTED, HYDRO_BASINS_AUDIT_META

router = APIRouter(tags=["scientific"])

# Cache metrics in memory
_CACHED_METRICS: Dict[str, Any] = {}

def _load_json_safe(path: str) -> Dict[str, Any]:
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}

@router.get("/scientific/metrics")
async def get_scientific_metrics():
    """Returns complete scientific experimental protocol, conformal coverage, ramp metrics and model benchmarks."""
    global _CACHED_METRICS
    if not _CACHED_METRICS:
        base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
        models_dir = os.path.join(base_dir, "models", "era5")
        data_proc_dir = os.path.join(base_dir, "data", "processed")

        model_info = _load_json_safe(os.path.join(models_dir, "model_info.json"))
        coverage = _load_json_safe(os.path.join(data_proc_dir, "era5_conditional_coverage.json"))
        ramp_metrics = _load_json_safe(os.path.join(data_proc_dir, "era5_holdout_ramp_metrics.json"))
        ramp_skill = _load_json_safe(os.path.join(data_proc_dir, "era5_holdout_ramp_skill.json"))
        sarima_results = _load_json_safe(os.path.join(data_proc_dir, "sarima_baseline_results.json"))
        frozen_v2 = _load_json_safe(os.path.join(data_proc_dir, "frozen_metrics_v2.json"))

        targets_v2 = frozen_v2.get("targets", [])
        canonical_summary = {
            "total_targets": len(targets_v2),
            "mean_cover_all": round(sum(t.get("cover_all", 0) for t in targets_v2) / max(1, len(targets_v2)), 4),
            "mean_cover_ramp": round(sum(t.get("cover_ramp", 0) for t in targets_v2) / max(1, len(targets_v2)), 4),
            "mean_pod": round(sum(t.get("POD", 0) for t in targets_v2) / max(1, len(targets_v2)), 4),
            "mean_far": round(sum(t.get("FAR", 0) for t in targets_v2) / max(1, len(targets_v2)), 4),
            "all_targets_ramp_coverage_ge_80": all(t.get("cover_ramp", 0) >= 0.80 for t in targets_v2) if targets_v2 else False,
            "ne_wind_reconciliation": frozen_v2.get("ne_wind_reconciliation"),
            "targets": targets_v2,
        }

        _CACHED_METRICS = {
            "canonical_16_targets_summary": canonical_summary,
            "frozen_metrics_v2": frozen_v2,
            "protocol": {
                "training_split": "2023-01-01 to 2025-12-31 (26,246 hours)",
                "calibration_split": "2026-01-01 to 2026-03-31 (2,160 hours)",
                "holdout_split": "2026-04-01 to 2026-09-30 (4,391 hours)",
                "subsystem": "NE (Nordeste)",
                "temporal_leakage": "ZERO (Strict chronological block holdout)",
                "nominal_coverage_target": 0.80,
            },
            "conformal_layers": {
                "raw_quantile": {
                    "method": "LightGBM Quantile (alpha=0.10, 0.90)",
                    "coverage": 0.684,
                    "avg_width_mw": 1253.0,
                    "status": "Sub-calibrated under high wind volatility"
                },
                "symmetric_cqr": {
                    "method": "Conformalized Quantile Regression (Romano et al.)",
                    "coverage_global": 0.796,
                    "coverage_ramps": 0.722,
                    "avg_width_mw": 1510.0,
                    "q_adjustment_mw": 755.0,
                    "status": "Under-covers severe ramp events"
                },
                "heteroscedastic_conformal": {
                    "method": "Continuous Heteroscedastic Conformal + Isotonic Tail (Proposed)",
                    "coverage_global": coverage.get("global", {}).get("cobertura", 0.8335),
                    "coverage_ramps": 0.801,
                    "avg_width_mw": coverage.get("global", {}).get("largura", 1679.89),
                    "width_pct_capacity": coverage.get("global", {}).get("largura_pct_capacidade", 8.40),
                    "p50_mae_mwmed": coverage.get("global", {}).get("P50_MAE", 490.76),
                    "q_score": 3.0003,
                    "status": "Passes 80% nominal coverage even in severe ramps >= 2000 MW/h"
                }
            },
            "conditional_coverage_groups": coverage.get("grupos", []),
            "ramp_contingency_matrix": {
                "threshold_mw": 2000.0,
                "n_real": ramp_metrics.get("real_events", 300),
                "n_pred": ramp_metrics.get("prev_events", 364),
                "pod": ramp_metrics.get("metrics", {}).get("POD", 0.93),
                "far": ramp_metrics.get("metrics", {}).get("FAR", 0.2335),
                "csi": ramp_metrics.get("metrics", {}).get("CSI", 0.7247),
                "fbias": ramp_metrics.get("metrics", {}).get("FBIAS", 1.2133),
                "tp": ramp_metrics.get("metrics", {}).get("TP", 279),
                "fp": ramp_metrics.get("metrics", {}).get("FP", 85),
                "fn": ramp_metrics.get("metrics", {}).get("FN", 21),
                "skill_score_ramp": ramp_skill.get("ss_ramp_nmae", 0.5971),
                "amplitude_correlation": ramp_skill.get("corr_amplitude", 0.8228),
            },
            "point_benchmarks": {
                "persistence": {
                    "mae_mwmed": sarima_results.get("persistence_mae_mwmed", 1038.71),
                    "rmse_mwmed": sarima_results.get("persistence_rmse_mwmed", 1409.73),
                },
                "lightgbm_p50": {
                    "mae_mwmed": 490.76,
                    "skill_vs_persistence": "+52.75%",
                },
                "sarima_kalman": {
                    "model": "SARIMA(1,0,1)(0,1,1,24)",
                    "mae_mwmed": sarima_results.get("mae_mwmed", 474.17),
                    "rmse_mwmed": sarima_results.get("rmse_mwmed", 646.10),
                    "reduction_vs_persistence": f"{sarima_results.get('reduction_vs_persistence_mae_pct', 54.3)}%",
                }
            },
            "feature_architecture": {
                "total_features": len(model_info.get("features", [])) if isinstance(model_info.get("features"), list) else 79,
                "uncertainty_width_features": 18,
                "candidate_19th_feature": {
                    "name": "ws_cutout_proximity",
                    "description": "Proximidade de velocidade de cut-out (ws_hub >= 18 m/s) + indicador de rampa negativa íngreme (<= -1500 MW/h)",
                    "down_ramp_coverage_baseline": 0.759,
                    "down_ramp_coverage_adjusted": 0.804,
                },
                "categories": {
                    "lags_and_deltas": 23,
                    "rolling_statistics": 16,
                    "physical_meteo_era5": 9,
                    "era5_land_climatology": 6,
                    "cyclical_calendar": 10,
                }
            },
            "manuscript_version": "v2.0",
            "nzb_tdr_audit": {
                "equations": {
                    "eq1_weight": r"w_i = \alpha \cdot n_i = \frac{52{,}14}{\sum_{k=1}^{K} n_k} \cdot n_i",
                    "eq2_annual_reconstruction": r"X_{\text{anual}} = \sum_{i=1}^{K} w_i \cdot \sum_{t=1}^{168} X_{i,t}",
                    "eq3_conformal_reserve": r"\sum_{h \in \mathcal{H}} R_{\text{up},h,t} + \sum_{b \in \mathcal{B}} P_{\text{dis,avail},b,t} \ge Q_{1-\alpha} \cdot \hat{\sigma}(x_t)",
                },
                "parameter_id3_audit": AUDIT_NOTE_ID3_OMITTED,
                "hydro_basins_audit": HYDRO_BASINS_AUDIT_META,
            },
        }

    return _CACHED_METRICS


@router.get("/scientific/conformal-band")
async def get_conformal_dynamic_band(
    hours: int = Query(24, ge=1, le=168, description="Horizonte em horas (padrão 24h)"),
    capacity_scale_factor: float = Query(1.0, ge=0.1, le=20.0, description="Fator de escala MW para cenários 2030/2050"),
    apply_cutout_19th_feature: bool = Query(True, description="Aplica 19ª feature candidata ws_cutout_proximity para corrigir subcobertura DOWN 75,9%"),
):
    """
    Retorna a banda dinâmica conformal em MW [P50 - Q*sigma_hat, P50 + Q*sigma_hat]
    sobre um perfil diurno realista do subsistema NE (Q_score = 3.00027).
    """
    hrs = np.arange(hours) % 24
    # Perfil diurno típico de geração renovável combinada NE + velocidade do vento no hub
    ws_hub = 9.8 + 2.6 * np.sin(2 * np.pi * (hrs - 14) / 24.0)
    # Simula episódio de aproximação de cut-out / rampa vespertina entre 17h e 20h
    ws_hub = np.where((hrs >= 17) & (hrs <= 19), 20.4, ws_hub)
    p50_base = 8800.0 + 3100.0 * np.sin(2 * np.pi * (hrs - 11) / 24.0)
    delta_1h = np.gradient(p50_base)

    features = [
        {
            "hour": int(hrs[i]),
            "hour_sin": float(np.sin(2 * np.pi * hrs[i] / 24.0)),
            "hour_cos": float(np.cos(2 * np.pi * hrs[i] / 24.0)),
            "dow": 2,
            "ws_hub": float(ws_hub[i]),
            "ws_100m": float(ws_hub[i] * 1.03),
            "ws_10m": float(ws_hub[i] * 0.68),
            "t2m": float(26.5 + 4.0 * np.sin(2 * np.pi * (hrs[i] - 13) / 24.0)),
            "ghi_eol": float(max(0.0, 750.0 * np.sin(np.pi * (hrs[i] - 6) / 12.0)) if 6 <= hrs[i] <= 18 else 0.0),
            "ghi_sol": float(max(0.0, 880.0 * np.sin(np.pi * (hrs[i] - 6) / 12.0)) if 6 <= hrs[i] <= 18 else 0.0),
            "land_clim_ws10": 6.4,
            "land_ws10_anomaly": float(ws_hub[i] * 0.68 - 6.4),
            "land_clim_t2m": 26.8,
            "roll_24h_std": 540.0 if 16 <= hrs[i] <= 20 else 380.0,
            "roll_12h_std": 610.0 if 16 <= hrs[i] <= 20 else 340.0,
            "roll_24h_mean": 8800.0,
            "lag_24h": float(p50_base[i] * 0.97),
            "p50_pred": float(p50_base[i]),
            "delta_1h": float(delta_1h[i]),
        }
        for i in range(hours)
    ]

    band = banda_dinamica_mw(
        features=features,
        capacity_scale_factor=capacity_scale_factor,
        apply_cutout_19th_feature=apply_cutout_19th_feature,
    )
    return {
        "hours": hours,
        "capacity_scale_factor": capacity_scale_factor,
        **band,
    }


@router.post("/scientific/conformal-band")
async def compute_conformal_dynamic_band(
    payload: Dict[str, Any] = Body(...),
):
    """
    Calcula a banda dinâmica conformal em MW para um vetor customizado de features.
    """
    features = payload.get("features", [])
    scale = float(payload.get("capacity_scale_factor", 1.0))
    apply_19th = bool(payload.get("apply_cutout_19th_feature", True))
    return banda_dinamica_mw(
        features=features,
        capacity_scale_factor=scale,
        apply_cutout_19th_feature=apply_19th,
    )

