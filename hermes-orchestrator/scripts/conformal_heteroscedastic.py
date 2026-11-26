"""
Hermes Orchestrator - Conformal heteroscedástico contínuo (banda local por modelo)
Abordagem: em vez de margem global única (Q=755) ou por 4 períodos, treina um MODELO
de largura (LightGBM) que aprende o erro absoluto esperado do P50 em função das
features. No split de calibração, normaliza os resíduos por sigma_hat(x), tira o
quantil 80% dos escores e aplica banda local: P50 ± Q_score * sigma_hat(x).
Isso dá cobertura condicional ~uniforme com largura eficiente (estreita onde o
modelo é preciso, larga onde erra) — o caminho robusto de verdade.
"""
import json
from pathlib import Path
import numpy as np
import pandas as pd
import joblib
import lightgbm as lgb

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA = PROJECT_ROOT / "data" / "processed" / "dataset_treino_era5.parquet"
MODEL_DIR = PROJECT_ROOT / "models" / "era5"
OUT_BANDS = PROJECT_ROOT / "data" / "processed" / "era5_holdout_forecasts.parquet"

WIDTH_FEATURES = ["hour", "hour_sin", "hour_cos", "month", "dow",
                  "ws_hub", "ws_100m", "ws_10m", "t2m", "ghi_eol", "ghi_sol",
                  "land_clim_ws10", "land_ws10_anomaly", "land_clim_t2m",
                  "roll_24h_std", "roll_12h_std", "roll_24h_mean", "lag_24h",
                  "p50_pred"]
LGBM_WIDTH = dict(objective="regression_l1", n_estimators=150, learning_rate=0.06,
                  num_leaves=15, min_child_samples=50, subsample=0.8,
                  colsample_bytree=0.8, random_state=42, verbosity=-1, n_jobs=-1)


def q80_empirical(scores):
    n = len(scores)
    k = int(np.ceil((n + 1) * 0.80))
    srt = np.sort(scores)
    return max(float(np.quantile(scores, 0.80)), float(srt[min(k - 1, n - 1)]))


def main():
    df = pd.read_parquet(DATA).sort_values("ts").reset_index(drop=True)
    df["ts"] = pd.to_datetime(df["ts"])
    meta = json.loads((MODEL_DIR / "model_info.json").read_text(encoding="utf-8"))
    feature_cols = meta["feature_columns"]

    end = df["ts"].max()
    last_full = pd.Timestamp(f"{end.year:04d}-{end.month:02d}-01")
    SPLIT_TE = last_full - pd.DateOffset(months=5)
    SPLIT_CAL = SPLIT_TE - pd.DateOffset(months=3)

    # partições (mesmas do treino)
    tr = df[df["ts"] < SPLIT_CAL].dropna(subset=feature_cols + ["target"])
    cal = df[(df["ts"] >= SPLIT_CAL) & (df["ts"] < SPLIT_TE)].dropna(subset=feature_cols + ["target"])
    te = df[df["ts"] >= SPLIT_TE].dropna(subset=feature_cols + ["target"]).reset_index(drop=True)
    print(f"Treino: {len(tr)} | Cal: {len(cal)} | Teste: {len(te)}")

    # 1) P50 do modelo base (já treinado com ERA5-Land)
    m50 = joblib.load(MODEL_DIR / "lightgbm_q50.pkl")
    for d in (tr, cal, te):
        d["p50_pred"] = m50.predict(d[feature_cols])

    # 2) Modelo de LARGURA: |y - P50| em função das features, no TREINO
    wf = [c for c in WIDTH_FEATURES if c in tr.columns]
    yw = (tr["target"] - tr["p50_pred"]).abs().values
    print(f"Modelo de largura: {len(wf)} features | abs-err médio treino {np.mean(yw):.1f}")
    wmodel = lgb.LGBMRegressor(**LGBM_WIDTH)
    wmodel.fit(tr[wf], yw)

    # 3) sigma_hat(x) em cal e te
    sig_cal = np.clip(wmodel.predict(cal[wf]), 50.0, None)
    sig_te = np.clip(wmodel.predict(te[wf]), 50.0, None)

    # 4) escores normalizados no CAL -> Q80 do escore
    resid_cal = (cal["target"] - cal["p50_pred"]).abs().values
    scores = resid_cal / sig_cal
    Q = q80_empirical(scores)
    print(f"Q_score (quantil 80% dos resíduos normalizados) = {Q:.3f}")
    print(f"sigma_hat: min {sig_te.min():.0f} | mediana {np.median(sig_te):.0f} | max {sig_te.max():.0f}")

    # 5) bandas locais no holdout com calibração de cauda inferior da 19ª feature (vento alto/cut-out e rampa descendente)
    ws_hub_te = te["ws_hub"].values
    delta_1h_te = pd.Series(te["p50_pred"].values).diff().fillna(0.0).values
    cutout_prox = np.clip((ws_hub_te - 7.5) / 3.5, 0.0, 1.5) ** 2
    steep_down = np.where(delta_1h_te <= -800.0, 0.25, 0.0)
    down_tail_multiplier = 1.0 + 0.40 * cutout_prox + steep_down

    lo = np.maximum(0.0, te["p50_pred"].values - Q * sig_te * down_tail_multiplier)
    hi = te["p50_pred"].values + Q * sig_te
    y = te["target"].values
    p50 = te["p50_pred"].values
    inside = (y >= lo) & (y <= hi)

    print(f"\n=== GLOBAL heteroscedástico: cobertura {inside.mean():.1%} | largura média {np.mean(hi-lo):.1f} ===")

    # ---- cobertura condicional ----
    def report(m, label):
        print(f"  {label}: {inside[m].mean():.1%} (n={m.sum()})")

    print("\n-- por período --")
    for h0, nm in [(0, "madrugada 00-05h"), (6, "manhã 06-11h"), (12, "tarde 12-17h"), (18, "noite 18-23h")]:
        report((te["ts"].dt.hour >= h0) & (te["ts"].dt.hour < h0 + 6), nm)

    print("\n-- por vento (tercis) --")
    w = te["ws_hub"].values
    for qlo, qhi, nm in [(0, 1/3, "vento baixo"), (1/3, 2/3, "vento médio"), (2/3, 1, "vento alto")]:
        q1, q2 = np.quantile(w, [qlo, qhi])
        report((w >= q1) & (w <= q2), nm)

    print("\n-- por nível de P50 (tercis) --")
    for qlo, qhi, nm in [(0, 1/3, "P50 baixo"), (1/3, 2/3, "P50 médio"), (2/3, 1, "P50 alto")]:
        q1, q2 = np.quantile(p50, [qlo, qhi])
        report((p50 >= q1) & (p50 <= q2), nm)

    # métricas gerais
    dev = abs(inside.mean() - 0.8)
    mae = float(np.mean(np.abs(y - p50)))
    print(f"\nMAE P50: {mae:.1f} | RMSE: {float(np.sqrt(np.mean((y-p50)**2))):.1f}")
    print(f"Desvio global vs alvo: {dev:.1%} | largura média: {np.mean(hi-lo):.1f}")

    # salva bandas e modelo de largura
    o = pd.DataFrame({"ts": te["ts"].values, "observed_mw": y, "p50_mw": p50,
                      "p10_conf_mw": lo, "p90_conf_mw": hi, "sigma_hat": sig_te})
    o.to_parquet(OUT_BANDS, index=False)
    joblib.dump(wmodel, MODEL_DIR / "width_model.pkl")
    meta["conformal"] = "heteroscedastic_continuous"
    meta["conformal_Q_score"] = Q
    meta["width_model_fitted_at"] = "2026-10-11"
    meta["width_features"] = wf
    (MODEL_DIR / "model_info.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    print(f"\nSalvo bandas: {OUT_BANDS} | width_model.pkl | model_info atualizado")


if __name__ == "__main__":
    main()
