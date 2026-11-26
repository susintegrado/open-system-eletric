"""
Hermes Orchestrator - Treino quantílico P10/P50/P90 + CALIBRAÇÃO CONFORMAL
Abordagem correta para intervalos de previsão de energia:
split conformal com o ABS do resíduo (P50 - y) no split de calibração -> fator Q_alpha
aplicado como margem simétrica: [P50 - Q80, P50 + Q80].
A isotônica pura não serve (colapsa o intervalo); conformal garante cobertura alvo.
"""
import json
import numpy as np
from pathlib import Path
import pandas as pd
import lightgbm as lgb
import joblib
from sklearn.metrics import mean_absolute_error, mean_squared_error

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA = PROJECT_ROOT / "data" / "processed" / "dataset_treino_era5.parquet"
MODEL_DIR = PROJECT_ROOT / "models" / "era5"
MODEL_DIR.mkdir(parents=True, exist_ok=True)

QUANTILES = [0.1, 0.5, 0.9]
ALPHA = 0.20  # nível para intervalo central de 80%

LGBM_PARAMS = dict(
    objective="quantile", metric="quantile",
    n_estimators=300, learning_rate=0.05, num_leaves=31,
    min_child_samples=20, subsample=0.8, colsample_bytree=0.8,
    random_state=42, verbosity=-1, n_jobs=-1,
)


def pinball(y_true, y_pred, alpha):
    diff = y_true - y_pred
    return float(np.mean(np.maximum(alpha * diff, (alpha - 1) * diff)))


def main():
    df = pd.read_parquet(DATA).sort_values("ts").reset_index(drop=True)
    print(f"Dataset: {len(df)} | {df['ts'].min()} -> {df['ts'].max()}")

    Meteo_FE = [c for c in df.columns if c.startswith(("ws_", "wd_", "ghi", "t2m"))]
    Land_FE = [c for c in df.columns if c.startswith("land_")]
    AR_FE = [c for c in df.columns if c.startswith(("lag", "delta", "roll", "hour", "dow", "month", "doy"))]
    feature_cols = [c for c in (AR_FE + Land_FE + Meteo_FE) if c in df.columns]

    # splits dinâmicos: calibração = 3 meses antes do holdout; holdout = últimos 5 meses
    HOLD = 5   # 2026-04..2026-09 (mesmo do train_pipeline original)
    CAL = 3    # 2026-01..2026-03
    end = df["ts"].max()
    # início do mês do último dado -> holdout começa HOLD meses antes
    last_full = pd.Timestamp(f"{end.year:04d}-{end.month:02d}-01")
    SPLIT_TE = last_full - pd.DateOffset(months=HOLD)
    SPLIT_CAL = SPLIT_TE - pd.DateOffset(months=CAL)

    def clean(a, b):
        return df[(df["ts"] >= a) & (df["ts"] < b)].dropna(subset=feature_cols + ["target"])

    tr = clean(df["ts"].min(), SPLIT_CAL)
    cal = clean(SPLIT_CAL, SPLIT_TE)
    te = df[df["ts"] >= SPLIT_TE].dropna(subset=feature_cols + ["target"]).reset_index(drop=True)
    print(f"Treino LGBM: {len(tr)} | Calibração: {len(cal)} | Teste: {len(te)}")

    Xtr, ytr = tr[feature_cols], tr["target"]
    Xcal, ycal = cal[feature_cols], cal["target"]
    Xte, yte = te[feature_cols], te["target"]

    print("Treinando LightGBM quantílico (P10/P50/P90)...")
    models = {}
    for alpha in QUANTILES:
        m = lgb.LGBMRegressor(**{**LGBM_PARAMS, "alpha": alpha})
        m.fit(Xtr, ytr)
        models[alpha] = m

    raw_trq = {a: models[a].predict(Xtr) for a in QUANTILES}
    pred_cal = {a: models[a].predict(Xcal) for a in QUANTILES}
    pred_te = {a: models[a].predict(Xte) for a in QUANTILES}

    # ---- Calibração conformal ----
    # Padrão: conformal simétrico (margem Q80 = quantil 80% do |erro| do P50 no split de cal),
    # garantia marginal + simples. Alternativa via --method cqr.
    import sys as _sys
    method = "symmetric"
    for i, a_ in enumerate(_sys.argv):
        if a_ == "--method" and i + 1 < len(_sys.argv):
            method = _sys.argv[i + 1]

    p50_te = pred_te[0.5]
    if method == "cqr":
        # CQR: score normalizado pela largura crua por-instância
        raw_cal_hi = pred_cal[0.9]
        raw_cal_lo = pred_cal[0.1]
        raw_cal_50 = pred_cal[0.5]
        width_cal = np.clip(raw_cal_hi - raw_cal_lo, 1.0, None)
        score_cal = np.abs(ycal - raw_cal_50) / width_cal
        n_cal = len(score_cal)
        k = int(np.ceil((n_cal + 1) * (1 - ALPHA)))
        sorted_score = np.sort(score_cal)
        Q = max(np.quantile(score_cal, 0.80),
                sorted_score[min(k - 1, n_cal - 1)] if k > 0 else float(np.max(score_cal)))
        lo_te = p50_te - Q * (p50_te - pred_te[0.1])
        hi_te = p50_te + Q * (pred_te[0.9] - p50_te)
    else:
        # Conformal simétrico: quantil 80% do erro absoluto (margem fixa)
        abs_err = np.abs(ycal - pred_cal[0.5])
        n_cal = len(abs_err)
        k = int(np.ceil((n_cal + 1) * (1 - ALPHA)))
        sorted_err = np.sort(abs_err)
        Q80 = sorted_err[min(k - 1, n_cal - 1)] if k > 0 else float(np.max(abs_err))
        Q80 = max(Q80, float(np.quantile(abs_err, 0.80)))
        Q = Q80
        lo_te = p50_te - Q80
        hi_te = p50_te + Q80

    # ---- Intervalo cru (P10-P90 do LightGBM) para comparação ----
    lo_raw = pred_te[0.1]
    hi_raw = pred_te[0.9]

    def report(name, lo, hi, p50, y):
        mae = mean_absolute_error(y, p50)
        rmse = np.sqrt(mean_squared_error(y, p50))
        cov = float(np.mean((y >= lo) & (y <= hi)))
        width = float(np.mean(hi - lo))
        pl_p50 = pinball(y, p50, 0.5)
        return {"name": name, "mae": mae, "rmse": rmse, "coverage": cov, "width": width,
                "pinball_p50": pl_p50,
                "pinball_p10": pinball(y, pred_te[0.1], 0.1),
                "pinball_p90": pinball(y, pred_te[0.9], 0.9)}

    r_raw = report("P10-P90 cru (LightGBM)", lo_raw, hi_raw, p50_te, yte)
    r_conf = report(f"Conformal {method} (calibrado)", lo_te, hi_te, p50_te, yte)

    print("\n=== Holdout (2026-04 -> 2026-09, n=%d) ===" % len(te))
    for r in [r_raw, r_conf]:
        print(f"\n[{r['name']}]")
        print(f"  MAE P50   : {r['mae']:.1f}")
        print(f"  RMSE P50  : {r['rmse']:.1f}")
        print(f"  Cobertura : {r['coverage']:.1%} (alvo 80%)")
        print(f"  Largura   : {r['width']:.1f} MWmed")
        print(f"  Pinball   : P10 {r['pinball_p10']:.2f} | P50 {r['pinball_p50']:.2f} | P90 {r['pinball_p90']:.2f}")

    yp = te["lag_1h"].values
    print(f"\nPersistência MAE: {mean_absolute_error(yte, yp):.1f}")
    print(f"Q (margem conformal {method}): {Q:.1f} MWmed")

    # Persistência com intervalo conformal
    abs_err_p = np.abs(ycal - cal["lag_1h"].values)
    Q80p = np.quantile(abs_err_p, 0.80)
    covp = np.mean((yte >= yp - Q80p) & (yte <= yp + Q80p))
    print(f"Persistência+conformal: cobertura {covp:.1%}")

    # salva modelos + Q
    for a, m in models.items():
        joblib.dump(m, MODEL_DIR / f"lightgbm_q{int(a*100)}.pkl")
    meta = {
        "feature_columns": feature_cols,
        "quantiles": QUANTILES,
        "alpha": ALPHA, "conformal_Q_cqr": float(Q),
        "splits": {"lgbm_end": str(SPLIT_CAL), "cal_end": str(SPLIT_TE)},
        "train_rows": len(tr), "cal_rows": len(cal), "test_rows": len(te),
        "metrics_raw": {k: (float(v) if k not in ("name",) else v) for k, v in r_raw.items()},
        "metrics_cqr": {k: (float(v) if k not in ("name",) else v) for k, v in r_conf.items()},
        "period": {"start": str(df["ts"].min()), "end": str(df["ts"].max())},
    }
    (MODEL_DIR / "model_info.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(f"\nModelos + metadados conformal salvos em: {MODEL_DIR}")


if __name__ == "__main__":
    main()
