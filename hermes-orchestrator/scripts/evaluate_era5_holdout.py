"""
Hermes Orchestrator - Avaliação do holdout ERA5 mai-set/2026
1. Carrega dataset + modelos quantílicos (P10/P50/P90) + Q conformal
2. Gera previsões no holdout (2026-05-01..2026-09-30)
3. Persiste no banco (tabela forecasts) para o backend consumir
4. Salva parquet com as previsões + observado
"""
import json
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import joblib

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA = PROJECT_ROOT / "data" / "processed" / "dataset_treino_era5.parquet"
MODEL_DIR = PROJECT_ROOT / "models" / "era5"
OUT = PROJECT_ROOT / "data" / "processed" / "era5_holdout_forecasts.parquet"
DB = (Path.home() / ".energetico" / "jobs.db") if (Path.home() / ".energetico" / "jobs.db").exists() else (PROJECT_ROOT / "jobs.db")

QUANTILES = {0.1: "q10", 0.5: "q50", 0.9: "q90"}
ALPHA = 0.20


def main():
    df = pd.read_parquet(DATA).sort_values("ts").reset_index(drop=True)
    meta = json.loads((MODEL_DIR / "model_info.json").read_text(encoding="utf-8"))
    feature_cols = meta["feature_columns"]
    Q = meta["conformal_Q_cqr"]

    # mesmos splits do treino (dinâmicos: holdout = últimos 5 meses completos + resto)
    HOLD, CAL = 5, 3
    end = df["ts"].max()
    last_full = pd.Timestamp(f"{end.year:04d}-{end.month:02d}-01")
    SPLIT_TE = last_full - pd.DateOffset(months=HOLD)
    SPLIT_CAL = SPLIT_TE - pd.DateOffset(months=CAL)

    te = df[(df["ts"] >= SPLIT_TE)].dropna(subset=feature_cols + ["target"])
    print(f"Holdout: {len(te)} | {te['ts'].min()} -> {te['ts'].max()}")

    # carrega modelos
    models = {a: joblib.load(MODEL_DIR / f"lightgbm_{n}.pkl") for a, n in QUANTILES.items()}
    Xte = te[feature_cols]
    pred = {a: m.predict(Xte) for a, m in models.items()}

    # bandas: crua e conformal (margem simétrica Q sobre P50)
    lo_raw, hi_raw = pred[0.1], pred[0.9]
    lo_conf = pred[0.5] - Q
    hi_conf = pred[0.5] + Q
    y = te["target"].values

    cov_raw = float(np.mean((y >= lo_raw) & (y <= hi_raw)))
    cov_conf = float(np.mean((y >= lo_conf) & (y <= hi_conf)))
    width_raw = float(np.mean(hi_raw - lo_raw))
    width_conf = float(np.mean(hi_conf - lo_conf))

    print(f"Cobertura crua: {cov_raw:.1%} | largura {width_raw:.1f} MWmed")
    print(f"Cobertura conformal: {cov_conf:.1%} | largura {width_conf:.1f} MWmed")

    # ---- Persistência no banco ----
    n_new = 0
    try:
        import sqlite3
        from datetime import datetime
        conn = sqlite3.connect(DB)
        cur = conn.cursor()
        # já existem previsões p/ esse asset+horizonte? Se sim, substituímos as do período
        cur.execute("DELETE FROM forecasts WHERE asset_id=? AND model=? AND timestamp_utc >= ?",
                    ("NE_WIND_AGG", "era5_quantile_conformal", str(SPLIT_TE)))
        rows = []
        for ts, p10, p50, p90 in zip(te["ts"], lo_conf, pred[0.5], hi_conf):
            rows.append((f"ERA5-{int(pd.Timestamp(ts).timestamp()*1000)}", "NE_WIND_AGG", "WIND", "NE",
                         "1h", "era5_quantile_conformal",
                         pd.Timestamp(ts).to_pydatetime(), float(p10), float(p50), float(p90),
                         None, json.dumps({"conformal": "symmetric", "Q": float(Q)}),
                         datetime.utcnow().isoformat(sep=" ")))
        cur.executemany("INSERT INTO forecasts (id, asset_id, asset_type, subsystem, horizon, model, "
                        "timestamp_utc, p10_mw, p50_mw, p90_mw, quantile_loss, metadata_json, created_at) "
                        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
        conn.commit()
        n_new = len(rows)
        conn.close()
        print(f"Persistidas {n_new} previsões no jobs.db")
    except Exception as e:
        print(f"ERRO banco: {e}")
        n_new = 0

    # ---- parquet final ----
    out = pd.DataFrame({
        "ts": te["ts"].values, "observed_mw": y,
        "p10_raw_mw": lo_raw, "p50_mw": pred[0.5], "p90_raw_mw": hi_raw,
        "p10_conf_mw": lo_conf, "p90_conf_mw": hi_conf,
    })
    out.to_parquet(OUT, index=False)
    print(f"Salvo: {OUT} | {len(out)} linhas")
    print(f"Resumo: cobertura conformal {cov_conf:.1%}, MAE=P50 RMSE_P50=", end="")
    mae = float(np.mean(np.abs(y - pred[0.5])))
    rmse = float(np.sqrt(np.mean((y - pred[0.5]) ** 2)))
    print(f" {mae:.1f} / {rmse:.1f}")


if __name__ == "__main__":
    sys.exit(main())
