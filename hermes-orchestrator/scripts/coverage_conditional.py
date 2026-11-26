"""
Hermes Orchestrator - Cobertura condicional dos intervalos P10-P90 conformal
Avalia se a cobertura (~80% alvo) se mantém em subgrupos que importam na operação:
  - por mês
  - por período do dia (madrugada/manhã/tarde/noite)
  - por nível da previsão (P50 baixo/médio/alto -> quantis do P50)
  - por nível de vento (ws_hub)
Requisito: cobertura condicional ~ constante; desvios grandes = má calibração local.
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


def cov_report(lo, hi, p50, y, groups, alvo=0.80):
    inside = (y >= lo) & (y <= hi)
    rows = []
    for gname, mask in groups.items():
        n = int(mask.sum())
        if n == 0:
            continue
        cov = float(inside[mask].mean())
        width = float((hi[mask] - lo[mask]).mean())
        p50m = float(p50[mask].mean())
        rows.append({"grupo": gname, "n": n, "cobertura": cov,
                     "|alvo-cov|": abs(cov - alvo), "largura": round(width, 1),
                     "P50_medio": round(p50m, 1)})
    return pd.DataFrame(rows).sort_values("|alvo-cov|", ascending=False)


def main():
    df = pd.read_parquet(DATA).sort_values("ts").reset_index(drop=True)
    meta = json.loads((MODEL_DIR / "model_info.json").read_text(encoding="utf-8"))
    feature_cols = meta["feature_columns"]
    Q = meta["conformal_Q_cqr"]

    df["ts"] = pd.to_datetime(df["ts"])
    # splits dinâmicos idênticos ao treino
    HOLD, CAL = 5, 3
    end = df["ts"].max()
    last_full = pd.Timestamp(f"{end.year:04d}-{end.month:02d}-01")
    SPLIT_TE = last_full - pd.DateOffset(months=HOLD)
    SPLIT_CAL = SPLIT_TE - pd.DateOffset(months=CAL)
    te = df[df["ts"] >= SPLIT_TE].dropna(subset=feature_cols + ["target"]).reset_index(drop=True)
    print(f"Teste condicional: {len(te)} | {te['ts'].min()} -> {te['ts'].max()}")

    models = {a: joblib.load(MODEL_DIR / f"lightgbm_{n}.pkl") for a, n in QUANTILES.items()}
    Xte = te[feature_cols]
    pred = {a: m.predict(Xte) for a, m in models.items()}
    p50, y = pred[0.5], te["target"].values
    lo = p50 - Q
    hi = p50 + Q

    print(f"\nGLOBAL conformal: cobertura {(y >= lo).__and__(y <= hi).mean():.1%} (alvo 80%) | "
          f"Q = {Q:.1f} MWmed")

    groups = {}

    groups = {}
    for mo in sorted(te["ts"].dt.month.unique()):
        mask = (te["ts"].dt.month == mo).values
        yr = int(te["ts"][mask].dt.year.mode().iloc[0])
        groups[f"mês {mo:02d}-{str(yr)[-2:]}"] = mask

    # 2) por período do dia
    groups["madrugada 00-05h"] = (te["ts"].dt.hour < 6).values
    groups["manhã 06-11h"] = ((te["ts"].dt.hour >= 6) & (te["ts"].dt.hour < 12)).values
    groups["tarde 12-17h"] = ((te["ts"].dt.hour >= 12) & (te["ts"].dt.hour < 18)).values
    groups["noite 18-23h"] = (te["ts"].dt.hour >= 18).values

    # 3) por nível do P50 (tercis)
    q33, q66 = np.quantile(p50, [1 / 3, 2 / 3])
    groups["P50 baixo (< P33)"] = (p50 < q33)
    groups["P50 médio (P33-P66)"] = (p50 >= q33) & (p50 < q66)
    groups["P50 alto (>= P66)"] = (p50 >= q66)

    # 4) por nível de vento ws_hub (tercis)
    if "ws_hub" in te.columns:
        w = te["ws_hub"].values
        wq33, wq66 = np.quantile(w, [1 / 3, 2 / 3])
        groups["vento baixo"] = (w < wq33)
        groups["vento médio"] = (w >= wq33) & (w < wq66)
        groups["vento alto"] = (w >= wq66)

    # 5) erro de forma: por quartil de largura da banda
    wdt = hi - lo
    wq = np.quantile(wdt, [0.25, 0.5, 0.75])
    groups["banda estreita"] = (wdt < wq[0])
    groups["banda típica Q1-Q2"] = (wdt >= wq[0]) & (wdt < wq[1])
    groups["banda larga Q2-Q3"] = (wdt >= wq[1]) & (wdt < wq[2])
    groups["banda muito larga"] = (wdt >= wq[2])

    tab = cov_report(lo, hi, p50, y, groups, alvo=0.80)
    pd.set_option("display.width", 200)
    print("\n=== Cobertura CONDICIONAL (ordenado por |alvo - cobertura| desc) ===")
    print(tab.to_string(index=False))

    # estatística: desvio máximo e médio
    dev = (tab["cobertura"] - 0.80).abs()
    print(f"\nDesvio médio vs alvo 80%: {dev.mean():.1%}")
    print(f"Desvio máximo: {dev.max():.1%} (grupo: {tab.iloc[0]['grupo']}, {tab.iloc[0]['n']} obs)")
    print(f"Grupos com cobertura fora de 75-85%: {[(r.grupo, f'{r.cobertura:.0%}') for r in tab.itertuples() if not (0.75 <= r.cobertura <= 0.85)]}")


if __name__ == "__main__":
    main()
