"""
Auditoria estatística completa de todas as tabelas e testes do manuscrito
(ARTIGO_COMPLETO_FINAL.md) sobre os dados e previsões reais do holdout.

Nota fundamental sobre Persistência 1-passo:
No dataset `dataset_treino_era5.parquet`, `gen_ne` é P(t) e `target` é P(t+1) = gen_ne.shift(-1).
Logo, a previsão de persistência de 1 passo para P(t+1) emitida em t é P̂(t+1|t) = P(t) = gen_ne(t)
(ou equivalentemente `observed_mw.shift(1)` no parquet de previsões).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
import joblib
import lightgbm as lgb
import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.stats.diagnostic import acorr_ljungbox

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = PROJECT_ROOT / "data" / "processed" / "dataset_treino_era5.parquet"
FCAST_LGBM_PATH = PROJECT_ROOT / "data" / "processed" / "era5_holdout_forecasts.parquet"
FCAST_SARIMA_PATH = PROJECT_ROOT / "data" / "processed" / "sarima_holdout_forecasts.parquet"
MODEL_DIR = PROJECT_ROOT / "models" / "era5"
OUT_JSON = PROJECT_ROOT / "data" / "processed" / "manuscript_audit_metrics.json"

CAPACITY_MW = 20000.0
LGBM_PARAMS_P50 = dict(
    objective="quantile",
    metric="quantile",
    alpha=0.5,
    n_estimators=300,
    learning_rate=0.05,
    num_leaves=31,
    min_child_samples=20,
    subsample=0.8,
    colsample_bytree=0.8,
    random_state=42,
    verbosity=-1,
    n_jobs=-1,
)


def pinball_loss(y_true: np.ndarray, y_pred: np.ndarray, tau: float) -> float:
    diff = y_true - y_pred
    return float(np.mean(np.maximum(tau * diff, (tau - 1.0) * diff)))


def diebold_mariano_test(e1: np.ndarray, e2: np.ndarray, h: int = 1, power: int = 2) -> dict:
    """Teste de Diebold-Mariano com correção de amostra finita de Harvey-Leybourne-Newbold (1997)."""
    d = np.abs(e1) ** power - np.abs(e2) ** power
    n = len(d)
    d_bar = float(np.mean(d))
    gamma0 = float(np.var(d, ddof=1))
    var_d = gamma0 / n
    if var_d <= 0:
        return {"dm_stat": 0.0, "p_value": 1.0}
    dm = d_bar / np.sqrt(var_d)
    hln_factor = np.sqrt((n + 1 - 2 * h + h * (h - 1) / n) / n)
    dm_hln = float(dm * hln_factor)
    p_val = float(2 * stats.t.sf(np.abs(dm_hln), df=n - 1))
    return {"dm_stat": round(dm_hln, 4), "p_value": round(p_val, 6)}


def detect_ramps_zerocross(series: pd.Series, threshold_mw: float) -> list[dict]:
    s = series.sort_index()
    diff = s.diff()
    events = []
    i = 0
    idx = s.index
    while i < len(diff):
        v = diff.iloc[i]
        if abs(v) >= threshold_mw:
            direction = "UP" if v > 0 else "DOWN"
            j = i
            total = 0.0
            while j < len(diff) and diff.iloc[j] * (1 if direction == "UP" else -1) > 0:
                total += float(diff.iloc[j])
                j += 1
            events.append({
                "start": idx[i],
                "end": idx[min(j - 1, len(idx) - 1)],
                "ramp_mw": total,
                "direction": direction,
            })
            i = j
        else:
            i += 1
    return events


def match_events(prev_ev: list[dict], real_ev: list[dict], tol_h: int = 2) -> tuple[dict, list[tuple[dict, dict]]]:
    matched_real = set()
    matched_prev = set()
    pairs = []
    for p in prev_ev:
        best = None
        for k, r in enumerate(real_ev):
            if k in matched_real or p["direction"] != r["direction"]:
                continue
            d = abs((p["start"] - r["start"]).total_seconds() / 3600.0)
            if d <= tol_h and (best is None or d < best[0]):
                best = (d, k, r)
        if best is not None:
            matched_real.add(best[1])
            matched_prev.add(id(p))
            pairs.append((p, best[2]))
    TP = len(pairs)
    FP = len(prev_ev) - TP
    FN = len(real_ev) - TP
    POD = TP / (TP + FN) if (TP + FN) > 0 else 0.0
    FAR = FP / (TP + FP) if (TP + FP) > 0 else 0.0
    CSI = TP / (TP + FP + FN) if (TP + FP + FN) > 0 else 0.0
    FBIAS = (TP + FP) / (TP + FN) if (TP + FN) > 0 else 0.0
    return {
        "TP": TP, "FP": FP, "FN": FN,
        "POD": round(POD, 4), "FAR": round(FAR, 4),
        "CSI": round(CSI, 4), "FBIAS": round(FBIAS, 4),
    }, pairs


def deming_regression(x: np.ndarray, y: np.ndarray, delta: float = 1.0) -> dict:
    x_bar = float(np.mean(x))
    y_bar = float(np.mean(y))
    s_xx = float(np.var(x, ddof=1))
    s_yy = float(np.var(y, ddof=1))
    s_xy = float(np.cov(x, y, ddof=1)[0, 1])
    b1 = (s_yy - delta * s_xx + np.sqrt((s_yy - delta * s_xx) ** 2 + 4 * delta * s_xy ** 2)) / (2 * s_xy)
    b0 = y_bar - b1 * x_bar
    r = float(np.corrcoef(x, y)[0, 1])
    return {"intercept": round(float(b0), 2), "slope": round(float(b1), 4), "r2": round(r ** 2, 4)}


def main() -> None:
    df = pd.read_parquet(DATA_PATH).sort_values("ts").reset_index(drop=True)
    df["ts"] = pd.to_datetime(df["ts"])
    meta = json.loads((MODEL_DIR / "model_info.json").read_text(encoding="utf-8"))
    feature_cols = meta["feature_columns"]

    SPLIT_CAL = pd.Timestamp("2026-01-01 00:00:00")
    SPLIT_TE = pd.Timestamp("2026-04-01 00:00:00")

    tr = df[df["ts"] < SPLIT_CAL].dropna(subset=feature_cols + ["target"]).reset_index(drop=True)
    cal = df[(df["ts"] >= SPLIT_CAL) & (df["ts"] < SPLIT_TE)].dropna(subset=feature_cols + ["target"]).reset_index(drop=True)
    te = df[df["ts"] >= SPLIT_TE].dropna(subset=feature_cols + ["target"]).reset_index(drop=True)

    m10 = joblib.load(MODEL_DIR / "lightgbm_q10.pkl")
    m50 = joblib.load(MODEL_DIR / "lightgbm_q50.pkl")
    m90 = joblib.load(MODEL_DIR / "lightgbm_q90.pkl")

    p10_te = m10.predict(te[feature_cols])
    p50_te = m50.predict(te[feature_cols])
    p90_te = m90.predict(te[feature_cols])
    y_te = te["target"].values.astype(float)
    pers_te = te["gen_ne"].values.astype(float)

    fcast_lgbm = pd.read_parquet(FCAST_LGBM_PATH).sort_values("ts").reset_index(drop=True)
    fcast_sarima = pd.read_parquet(FCAST_SARIMA_PATH).sort_values("ts").reset_index(drop=True)

    pinball_4391 = {
        "p10": round(pinball_loss(y_te, p10_te, 0.10), 2),
        "p50": round(pinball_loss(y_te, p50_te, 0.50), 2),
        "p90": round(pinball_loss(y_te, p90_te, 0.90), 2),
    }
    pinball_4390 = {
        "p10": round(pinball_loss(y_te[:-1], p10_te[:-1], 0.10), 2),
        "p50": round(pinball_loss(y_te[:-1], p50_te[:-1], 0.50), 2),
        "p90": round(pinball_loss(y_te[:-1], p90_te[:-1], 0.90), 2),
    }

    holdout_stats = {
        "n_4391": len(y_te),
        "n_4390": len(y_te) - 1,
        "mean_mw": round(float(np.mean(y_te)), 1),
        "median_mw": round(float(np.median(y_te)), 1),
        "std_mw": round(float(np.std(y_te, ddof=1)), 1),
        "min_mw": round(float(np.min(y_te)), 1),
        "max_mw": round(float(np.max(y_te)), 1),
        "mae_lgbm_4391": round(float(np.mean(np.abs(y_te - p50_te))), 2),
        "rmse_lgbm_4391": round(float(np.sqrt(np.mean((y_te - p50_te) ** 2))), 2),
        "mae_pers_1step_4391": round(float(np.mean(np.abs(y_te - pers_te))), 2),
        "rmse_pers_1step_4391": round(float(np.sqrt(np.mean((y_te - pers_te) ** 2))), 2),
        "mae_lgbm_4390": round(float(np.mean(np.abs(y_te[:-1] - p50_te[:-1]))), 2),
        "rmse_lgbm_4390": round(float(np.sqrt(np.mean((y_te[:-1] - p50_te[:-1]) ** 2))), 2),
        "mae_pers_1step_4390": round(float(np.mean(np.abs(y_te[:-1] - pers_te[:-1]))), 2),
        "rmse_pers_1step_4390": round(float(np.sqrt(np.mean((y_te[:-1] - pers_te[:-1]) ** 2))), 2),
    }

    monthly_errors = []
    for mo in sorted(te["ts"].dt.month.unique()):
        m = (te["ts"].dt.month == mo).values
        mae_p = float(np.mean(np.abs(y_te[m] - pers_te[m])))
        mae_l = float(np.mean(np.abs(y_te[m] - p50_te[m])))
        rmse_p = float(np.sqrt(np.mean((y_te[m] - pers_te[m]) ** 2)))
        rmse_l = float(np.sqrt(np.mean((y_te[m] - p50_te[m]) ** 2)))
        monthly_errors.append({
            "month": int(mo),
            "n": int(m.sum()),
            "pers_mae": round(mae_p, 1),
            "lgbm_mae": round(mae_l, 1),
            "red_mae_pct": round((1 - mae_l / mae_p) * 100, 1),
            "pers_rmse": round(rmse_p, 1),
            "lgbm_rmse": round(rmse_l, 1),
            "red_rmse_pct": round((1 - rmse_l / rmse_p) * 100, 1),
        })

    power_bins = [(0, 5000), (5000, 10000), (10000, 15000), (15000, 25000)]
    power_range_errors = []
    for blo, bhi in power_bins:
        m = (y_te >= blo) & (y_te < bhi)
        if m.sum() == 0:
            continue
        mae_p = float(np.mean(np.abs(y_te[m] - pers_te[m])))
        mae_l = float(np.mean(np.abs(y_te[m] - p50_te[m])))
        power_range_errors.append({
            "range": f"[{blo}, {bhi})",
            "n": int(m.sum()),
            "pct_holdout": round(float(m.mean() * 100), 1),
            "pers_mae": round(mae_p, 1),
            "lgbm_mae": round(mae_l, 1),
            "red_mae_pct": round((1 - mae_l / mae_p) * 100, 1),
        })

    merged = pd.merge(
        fcast_lgbm[["ts", "observed_mw", "p50_mw", "p10_conf_mw", "p90_conf_mw"]],
        fcast_sarima[["ts", "observed_next_mw", "persistence_mw", "sarima_forecast_mw"]],
        on="ts",
        how="inner",
    )
    e_lgbm = (merged["observed_mw"] - merged["p50_mw"]).values
    e_sar = (merged["observed_next_mw"] - merged["sarima_forecast_mw"]).values
    e_pers = (merged["observed_next_mw"] - merged["persistence_mw"]).values

    dm_results = {
        "lgbm_vs_sarima_mse": diebold_mariano_test(e_lgbm, e_sar, power=2),
        "lgbm_vs_sarima_mae": diebold_mariano_test(e_lgbm, e_sar, power=1),
        "lgbm_vs_pers_mse": diebold_mariano_test(e_lgbm, e_pers, power=2),
        "sarima_vs_pers_mse": diebold_mariano_test(e_sar, e_pers, power=2),
    }

    resid_sar = (merged["observed_next_mw"] - merged["sarima_forecast_mw"]).values
    lb_df = acorr_ljungbox(resid_sar, lags=[24], return_df=True)
    sw_stat, sw_p = stats.shapiro(resid_sar[:5000])
    sarima_diagnostics = {
        "mean_mw": round(float(np.mean(resid_sar)), 2),
        "std_mw": round(float(np.std(resid_sar, ddof=1)), 2),
        "skewness": round(float(stats.skew(resid_sar)), 2),
        "kurtosis_excess": round(float(stats.kurtosis(resid_sar)), 2),
        "ljung_box_lag24_stat": round(float(lb_df["lb_stat"].iloc[0]), 2),
        "ljung_box_lag24_p": float(lb_df["lb_pvalue"].iloc[0]),
        "shapiro_wilk_stat": round(float(sw_stat), 4),
        "shapiro_wilk_p": float(sw_p),
    }

    obs_series = fcast_lgbm.set_index("ts")["observed_mw"]
    p50_series = fcast_lgbm.set_index("ts")["p50_mw"]
    real_2000 = detect_ramps_zerocross(obs_series, 2000.0)
    prev_2000 = detect_ramps_zerocross(p50_series, 2000.0)
    cont_global, pairs_2000 = match_events(prev_2000, real_2000, tol_h=2)
    cont_up, pairs_up = match_events(
        [p for p in prev_2000 if p["direction"] == "UP"],
        [r for r in real_2000 if r["direction"] == "UP"],
        tol_h=2,
    )
    cont_down, pairs_down = match_events(
        [p for p in prev_2000 if p["direction"] == "DOWN"],
        [r for r in real_2000 if r["direction"] == "DOWN"],
        tol_h=2,
    )

    ramps_by_month = []
    for mo in range(4, 10):
        r_mo = [r for r in real_2000 if r["start"].month == mo]
        up_mo = sum(1 for r in r_mo if r["direction"] == "UP")
        dn_mo = sum(1 for r in r_mo if r["direction"] == "DOWN")
        ramps_by_month.append({
            "month": mo,
            "total": len(r_mo),
            "up": up_mo,
            "down": dn_mo,
            "pct_total": round(len(r_mo) / len(real_2000) * 100, 1),
        })

    multi_threshold = []
    for thr in [1500.0, 2000.0, 2500.0, 3000.0]:
        r_ev = detect_ramps_zerocross(obs_series, thr)
        p_ev = detect_ramps_zerocross(p50_series, thr)
        c_m, _ = match_events(p_ev, r_ev, tol_h=2)
        multi_threshold.append({
            "threshold_mw": int(thr),
            "real_events": len(r_ev),
            "prev_events": len(p_ev),
            **c_m,
        })

    dp_prev = np.array([abs(p["ramp_mw"]) for p, r in pairs_2000])
    dp_real = np.array([abs(r["ramp_mw"]) for p, r in pairs_2000])
    dt_err = np.array([abs((p["start"] - r["start"]).total_seconds() / 3600.0) for p, r in pairs_2000])
    mag_abs_err = np.abs(dp_prev - dp_real)
    mag_bias = dp_prev - dp_real

    dp_prev_up = np.array([abs(p["ramp_mw"]) for p, r in pairs_up])
    dp_real_up = np.array([abs(r["ramp_mw"]) for p, r in pairs_up])
    dp_prev_dn = np.array([abs(p["ramp_mw"]) for p, r in pairs_down])
    dp_real_dn = np.array([abs(r["ramp_mw"]) for p, r in pairs_down])

    paired_errors = {
        "n_paired": len(pairs_2000),
        "mae_magnitude_mw": round(float(np.mean(mag_abs_err)), 1),
        "median_abs_err_mw": round(float(np.median(mag_abs_err)), 1),
        "q1_abs_err_mw": round(float(np.quantile(mag_abs_err, 0.25)), 1),
        "q3_abs_err_mw": round(float(np.quantile(mag_abs_err, 0.75)), 1),
        "bias_mean_mw": round(float(np.mean(mag_bias)), 1),
        "bias_median_mw": round(float(np.median(mag_bias)), 1),
        "bias_q1_mw": round(float(np.quantile(mag_bias, 0.25)), 1),
        "bias_q3_mw": round(float(np.quantile(mag_bias, 0.75)), 1),
        "onset_mae_h": round(float(np.mean(dt_err)), 2),
        "onset_median_h": round(float(np.median(dt_err)), 2),
        "pct_onset_le_1h": round(float(np.mean(dt_err <= 1.0) * 100), 1),
        "pearson_r": round(float(np.corrcoef(dp_prev, dp_real)[0, 1]), 4),
        "deming": deming_regression(dp_real, dp_prev),
        "up": {
            "n": len(pairs_up),
            "r": round(float(np.corrcoef(dp_prev_up, dp_real_up)[0, 1]), 4),
            "bias_mean_mw": round(float(np.mean(dp_prev_up - dp_real_up)), 1),
            "bias_median_mw": round(float(np.median(dp_prev_up - dp_real_up)), 1),
            "pct_underest": round(float(np.mean(dp_prev_up < dp_real_up) * 100), 1),
        },
        "down": {
            "n": len(pairs_down),
            "r": round(float(np.corrcoef(dp_prev_dn, dp_real_dn)[0, 1]), 4),
            "bias_mean_mw": round(float(np.mean(dp_prev_dn - dp_real_dn)), 1),
            "bias_median_mw": round(float(np.median(dp_prev_dn - dp_real_dn)), 1),
            "pct_underest": round(float(np.mean(dp_prev_dn < dp_real_dn) * 100), 1),
        },
    }

    mask_ramp_3h = np.zeros(len(fcast_lgbm), dtype=bool)
    for r in real_2000:
        m = (fcast_lgbm["ts"] >= r["start"] - pd.Timedelta(hours=3)) & (
            fcast_lgbm["ts"] <= r["start"] + pd.Timedelta(hours=3)
        )
        mask_ramp_3h |= m.values
    fcast_lgbm["persist_mw"] = fcast_lgbm["observed_mw"].shift(1)
    y_r = fcast_lgbm["observed_mw"].values[mask_ramp_3h]
    p_r = fcast_lgbm["p50_mw"].values[mask_ramp_3h]
    pers_r = fcast_lgbm["persist_mw"].values[mask_ramp_3h]

    mae_m_r = float(np.nanmean(np.abs(y_r - p_r)))
    mae_p_r = float(np.nanmean(np.abs(y_r - pers_r)))
    rmse_m_r = float(np.sqrt(np.nanmean((y_r - p_r) ** 2)))
    rmse_p_r = float(np.sqrt(np.nanmean((y_r - pers_r) ** 2)))
    ss_ramp_exact = {
        "n_hours_3h": int(mask_ramp_3h.sum()),
        "mae_model_mw": round(mae_m_r, 2),
        "mae_pers_mw": round(mae_p_r, 2),
        "nmae_model": round(mae_m_r / CAPACITY_MW, 4),
        "nmae_pers": round(mae_p_r / CAPACITY_MW, 4),
        "ss_ramp_nmae": round(1.0 - mae_m_r / mae_p_r, 4),
        "rmse_model_mw": round(rmse_m_r, 2),
        "rmse_pers_mw": round(rmse_p_r, 2),
        "ss_ramp_rmse": round(1.0 - rmse_m_r / rmse_p_r, 4),
    }

    widths = (fcast_lgbm["p90_conf_mw"] - fcast_lgbm["p10_conf_mw"]).values
    in_ramp_up = np.zeros(len(fcast_lgbm), dtype=bool)
    in_ramp_dn = np.zeros(len(fcast_lgbm), dtype=bool)
    for ev in real_2000:
        lo_t = ev["start"] - pd.Timedelta(hours=1)
        hi_t = ev["end"] + pd.Timedelta(hours=1)
        m = (fcast_lgbm["ts"].values >= np.datetime64(lo_t)) & (fcast_lgbm["ts"].values <= np.datetime64(hi_t))
        if ev["direction"] == "UP":
            in_ramp_up |= m
        else:
            in_ramp_dn |= m
    in_ramp_any = in_ramp_up | in_ramp_dn
    w_hub = te["ws_hub"].values
    q_w1, q_w2 = np.quantile(w_hub, [1 / 3, 2 / 3])

    def width_q(mask_arr: np.ndarray) -> dict:
        w_sub = widths[mask_arr]
        q1, med, q3 = np.quantile(w_sub, [0.25, 0.50, 0.75])
        return {
            "q1": round(float(q1), 1),
            "median": round(float(med), 1),
            "q3": round(float(q3), 1),
            "iqr": round(float(q3 - q1), 1),
            "mean": round(float(np.mean(w_sub)), 1),
        }

    width_quartiles_by_regime = {
        "global": width_q(np.ones(len(widths), dtype=bool)),
        "rampa_1h": width_q(in_ramp_any),
        "rampa_up": width_q(in_ramp_up),
        "rampa_down": width_q(in_ramp_dn),
        "nao_rampa": width_q(~in_ramp_any),
        "vento_alto": width_q(w_hub >= q_w2),
        "vento_medio": width_q((w_hub >= q_w1) & (w_hub < q_w2)),
        "vento_baixo": width_q(w_hub < q_w1),
    }

    mask_r3_m = mask_ramp_3h[: len(merged)]
    mask_up_m = in_ramp_up[: len(merged)]
    mask_dn_m = in_ramp_dn[: len(merged)]
    w_hub_m = w_hub[: len(merged)]

    def sar_lgbm_row(m_arr: np.ndarray) -> dict:
        s_m = float(np.mean(np.abs(e_sar[m_arr])))
        l_m = float(np.mean(np.abs(e_lgbm[m_arr])))
        return {
            "n": int(m_arr.sum()),
            "sarima_mae": round(s_m, 1),
            "lgbm_mae": round(l_m, 1),
            "diff": round(s_m - l_m, 1),
        }

    sarima_vs_lgbm_regime = {
        "global": sar_lgbm_row(np.ones(len(merged), dtype=bool)),
        "rampa_3h": sar_lgbm_row(mask_r3_m),
        "nao_rampa_3h": sar_lgbm_row(~mask_r3_m),
        "rampa_up_1h": sar_lgbm_row(mask_up_m),
        "rampa_down_1h": sar_lgbm_row(mask_dn_m),
        "vento_alto": sar_lgbm_row(w_hub_m >= q_w2),
        "vento_baixo": sar_lgbm_row(w_hub_m < q_w1),
    }

    # Ablação de Calibração (Cru, Isotônica, Simétrico, Heteroscedástico) em Global e Rampas (±1h)
    iso10 = joblib.load(MODEL_DIR / "isotonic_q10.pkl")
    iso90 = joblib.load(MODEL_DIR / "isotonic_q90.pkl")
    lo_iso = iso10.predict(p10_te)
    hi_iso = iso90.predict(p90_te)
    Q_sym = float(meta["conformal_Q_cqr"])
    lo_sym = p50_te - Q_sym
    hi_sym = p50_te + Q_sym
    lo_het = fcast_lgbm["p10_conf_mw"].values
    hi_het = fcast_lgbm["p90_conf_mw"].values

    def cal_row(lo_arr: np.ndarray, hi_arr: np.ndarray) -> dict:
        cov_g = float(np.mean((y_te >= lo_arr) & (y_te <= hi_arr)) * 100)
        cov_r = float(np.mean((y_te[in_ramp_any] >= lo_arr[in_ramp_any]) & (y_te[in_ramp_any] <= hi_arr[in_ramp_any])) * 100)
        w_mean = float(np.mean(hi_arr - lo_arr))
        w_med = float(np.median(hi_arr - lo_arr))
        q1_w, q3_w = np.quantile(hi_arr - lo_arr, [0.25, 0.75])
        return {
            "cov_global_pct": round(cov_g, 1),
            "cov_ramps_pct": round(cov_r, 1),
            "width_mean_mw": round(w_mean, 1),
            "width_median_mw": round(w_med, 1),
            "width_q1_mw": round(float(q1_w), 1),
            "width_q3_mw": round(float(q3_w), 1),
        }

    calibration_ablation = {
        "raw": cal_row(p10_te, p90_te),
        "isotonic_only": cal_row(lo_iso, hi_iso),
        "conformal_symmetric": cal_row(lo_sym, hi_sym),
        "conformal_heteroscedastic": cal_row(lo_het, hi_het),
    }

    # Ablação de Features (treinando LGBM P50 com mesmos hiperparâmetros em subconjuntos de features)
    ar_cal_cols = [c for c in feature_cols if not c.startswith(("ws_", "wd_", "ghi", "t2m", "land_"))]
    no_long_lags = [c for c in feature_cols if c not in ("lag_12h", "lag_24h", "delta_12h")]
    no_rolls = [c for c in feature_cols if not c.startswith("roll_")]
    no_cyclic = [c for c in feature_cols if not c.endswith(("_sin", "_cos"))]
    lags_hour_only = [c for c in feature_cols if c.startswith(("lag_", "delta_")) or c in ("hour", "dow", "doy")]

    feature_ablation = []
    base_mae = float(np.mean(np.abs(y_te - p50_te)))
    base_rmse = float(np.sqrt(np.mean((y_te - p50_te) ** 2)))
    feature_ablation.append({
        "name": "Completo (todas as features)",
        "n_features": len(feature_cols),
        "mae_mw": round(base_mae, 2),
        "delta_mae_mw": 0.0,
        "delta_mae_pct": 0.0,
        "rmse_mw": round(base_rmse, 2),
    })
    for label, cols_sub in [
        ("Sem features ERA5/ERA5-Land (apenas histórico/calendário)", ar_cal_cols),
        ("Sem lags longos (> 6 h)", no_long_lags),
        ("Sem estatísticas rolantes", no_rolls),
        ("Sem codificação cíclica (sin/cos)", no_cyclic),
        ("Apenas lags/diferenças de potência + calendário ordinal", lags_hour_only),
    ]:
        m_sub = lgb.LGBMRegressor(**LGBM_PARAMS_P50)
        m_sub.fit(tr[cols_sub], tr["target"])
        pred_sub = m_sub.predict(te[cols_sub])
        mae_s = float(np.mean(np.abs(y_te - pred_sub)))
        rmse_s = float(np.sqrt(np.mean((y_te - pred_sub) ** 2)))
        feature_ablation.append({
            "name": label,
            "n_features": len(cols_sub),
            "mae_mw": round(mae_s, 2),
            "delta_mae_mw": round(mae_s - base_mae, 2),
            "delta_mae_pct": round((mae_s - base_mae) / base_mae * 100, 1),
            "rmse_mw": round(rmse_s, 2),
        })

    audit = {
        "holdout_stats": holdout_stats,
        "pinball_4391": pinball_4391,
        "pinball_4390": pinball_4390,
        "monthly_errors": monthly_errors,
        "power_range_errors": power_range_errors,
        "diebold_mariano": dm_results,
        "sarima_diagnostics": sarima_diagnostics,
        "ramps_by_month": ramps_by_month,
        "contingency_2000": {
            "global": cont_global,
            "up": cont_up,
            "down": cont_down,
        },
        "multi_threshold": multi_threshold,
        "paired_errors": paired_errors,
        "ss_ramp_exact": ss_ramp_exact,
        "width_quartiles_by_regime": width_quartiles_by_regime,
        "sarima_vs_lgbm_regime": sarima_vs_lgbm_regime,
        "calibration_ablation": calibration_ablation,
        "feature_ablation": feature_ablation,
    }
    OUT_JSON.write_text(json.dumps(audit, indent=2, ensure_ascii=False), encoding="utf-8")
    print("Auditoria completa concluída e salva em:", OUT_JSON)
    print(json.dumps({"calibration_ablation": calibration_ablation, "feature_ablation": feature_ablation}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
