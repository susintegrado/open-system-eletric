"""
Hermes Orchestrator - Split conformal POR PERÍODO DO DIA (calibração condicional)
O conformal global (Q=755, margem única) cobre 79,6% global mas viesa por período:
  tarde 70,6% / noite 88,3%. Aqui: calibra 1 margem por período de 6h no split CAL,
gera bandas condicionais e re-mede cobertura por grupo.
"""
import json
from pathlib import Path
import numpy as np
import pandas as pd
import joblib

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA = PROJECT_ROOT / "data" / "processed" / "dataset_treino_era5.parquet"
MODEL_DIR = PROJECT_ROOT / "models" / "era5"
QUANTILES = {0.1: "q10", 0.5: "q50", 0.9: "q90"}
PERIODOS = [
    ("madrugada 00-05h", 0),
    ("manha 06-11h", 6),
    ("tarde 12-17h", 12),
    ("noite 18-23h", 18),
]


def main():
    df = pd.read_parquet(DATA).sort_values("ts").reset_index(drop=True)
    df["ts"] = pd.to_datetime(df["ts"])
    meta = json.loads((MODEL_DIR / "model_info.json").read_text(encoding="utf-8"))
    feature_cols = meta["feature_columns"]
    df["ts"] = pd.to_datetime(df["ts"])
    HOLD, CAL = 5, 3
    end = df["ts"].max()
    last_full = pd.Timestamp(f"{end.year:04d}-{end.month:02d}-01")
    SPLIT_TE = last_full - pd.DateOffset(months=HOLD)
    SPLIT_CAL = SPLIT_TE - pd.DateOffset(months=CAL)

    models = {a: joblib.load(MODEL_DIR / f"lightgbm_{n}.pkl") for a, n in QUANTILES.items()}

    def perid(h): return 0 if h < 6 else (6 if h < 12 else (12 if h < 18 else 18))

    cal = df[(df["ts"] >= SPLIT_CAL) & (df["ts"] < SPLIT_TE)].dropna(subset=feature_cols + ["target"])
    te = df[df["ts"] >= SPLIT_TE].dropna(subset=feature_cols + ["target"]).reset_index(drop=True)
    print(f"Cal: {len(cal)} | Teste: {len(te)}")

    Xcal = cal[feature_cols]
    p50_cal = models[0.5].predict(Xcal)
    y_cal = cal["target"].values
    cal["p50"] = p50_cal
    cal["hg"] = cal["ts"].dt.hour.apply(perid)

    # calibra Q por período (alvo 80%) no split CAL
    Q_cal = {}
    for hg in [0, 6, 12, 18]:
        m = cal["hg"] == hg
        err = np.abs(y_cal[m] - p50_cal[m])
        n = len(err)
        k = int(np.ceil((n + 1) * 0.20))
        srt = np.sort(err)
        Qh = max(float(np.quantile(err, 0.80)), srt[min(k - 1, n - 1)])
        Q_cal[hg] = Qh
        print(f"  {hg:02d}h: Q80 = {Qh:.1f} MWmed (n={n})")

    # aplica no holdout
    Xte = te[feature_cols]
    p50 = models[0.5].predict(Xte)
    y = te["target"].values
    hg = te["ts"].dt.hour.apply(perid).values
    Qv = np.array([Q_cal[h] for h in hg])
    lo, hi = p50 - Qv, p50 + Qv
    inside = (y >= lo) & (y <= hi)

    print(f"\nGLOBAL split-período: cobertura {inside.mean():.1%} | largura média {np.mean(hi-lo):.1f}")

    # cobertura condicional por período
    print("\n=== Cobertura por período ===")
    for (nom, h0) in PERIODOS:
        m = hg == h0
        print(f"  {nom}: {inside[m].mean():.1%} (n={m.sum()}) | largura {np.mean(hi[m]-lo[m]):.1f}")

    # e as demais dimensões (vento, nível P50)
    print("\n=== Cobertura por nível de vento ===")
    w = te["ws_hub"].values
    for qlo, qhi, nm in [(0, 1/3, "vento baixo"), (1/3, 2/3, "vento médio"), (2/3, 1, "vento alto")]:
        q1, q2 = np.quantile(w, [qlo, qhi])
        m = (w >= q1) & (w <= q2)
        print(f"  {nm}: {inside[m].mean():.1%} (n={m.sum()})")

    print("\n=== Cobertura por nível de P50 ===")
    for qlo, qhi, nm in [(0, 1/3, "P50 baixo"), (1/3, 2/3, "P50 médio"), (2/3, 1, "P50 alto")]:
        q1, q2 = np.quantile(p50, [qlo, qhi])
        m = (p50 >= q1) & (p50 <= q2)
        print(f"  {nm}: {inside[m].mean():.1%} (n={m.sum()})")

    # melhorias vs Q único
    print(f"\nDesvio médio (período) vs alvo: "
          f"{np.mean([abs((inside[hg==h].mean()) - 0.80) for h in [0,6,12,18]]):.1%}")

    # salva bandas por período p/ comparação e persist no banco
    out = PROJECT_ROOT / "data" / "processed" / "era5_holdout_forecasts.parquet"
    o = pd.DataFrame({"ts": te["ts"].values, "observed_mw": y, "p50_mw": p50,
                      "p10_conf_mw": lo, "p90_conf_mw": hi})
    o.to_parquet(out, index=False)
    print(f"\nSalvo bandas por período: {out}")


if __name__ == "__main__":
    main()
