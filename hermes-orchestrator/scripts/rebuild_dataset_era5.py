"""
Hermes Orchestrator - Rebuild training dataset usando features ERA5 (vento 100m/hub + GHI + T2M)
Junta: data/processed/features_era5_ne.parquet (EOLICO_NE + SOLAR_NE) + geração NE (target) + AR features.
Re-executável: basta rodar de novo quando novos trimestres ERA5 forem processados.
Saída: data/processed/dataset_treino_era5.parquet
"""
import json
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import sqlite3

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_PROC = PROJECT_ROOT / "data" / "processed"

Meteo_FE = ["ws_100m", "wd_100m", "ws_10m", "wd_10m", "ws_hub", "ghi", "t2m"]
# lags meteo por ativo
Meteo_LAG = [1, 2, 3]


def load_generation() -> pd.DataFrame:
    conn = sqlite3.connect(str(PROJECT_ROOT / "jobs.db"))
    df = pd.read_sql_query(
        """SELECT source_timestamp AS ts, value_mwmed AS gen_ne
             FROM generation_observations
            WHERE subsystem='NE' AND technology='Eólica'
              AND aggregation_level='subsystem_hourly'
              AND transform_version='ons-ne-wind-hourly-v1'
            ORDER BY source_timestamp ASC""", conn)
    conn.close()
    df["ts"] = pd.to_datetime(df["ts"])
    return df


def load_era5() -> pd.DataFrame:
    f = DATA_PROC / "features_era5_ne.parquet"
    if not f.exists():
        raise FileNotFoundError("features_era5_ne.parquet não existe — rode process_era5_features.py primeiro")
    df = pd.read_parquet(f)
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    # pivota: por timestamp com colunas por fonte meteo mas tomamos o EOLICO como vento
    # e o SOLAR como irradiância; mesmo assim, para features de vento usamos EOLICO.
    eol = df[df["asset_id"] == "EOLICO_NE"].set_index("timestamp")
    sol = df[df["asset_id"] == "SOLAR_NE"].set_index("timestamp")
    out = pd.DataFrame(index=sorted(set(eol.index) | set(sol.index)))
    for c in ["ws_100m", "wd_100m", "ws_10m", "wd_10m", "ws_hub"]:
        out[f"{c}"] = eol[c]  # vento da localização eólica
    out["ghi"] = sol["ghi"]   # irradiância da localização solar? Na verdade GHI no ativo eólico é mais útil p/ cruzamento.
    out["t2m"] = eol["t2m"]
    out["ghi_eol"] = eol["ghi"]
    out["ghi_sol"] = sol["ghi"]
    out = out.rename(columns={"ghi": "ghi_solar_ne"})
    out["ts"] = out.index
    return out.reset_index(drop=True)


def main():
    print("1. Carregando geração NE...")
    gen = load_generation()
    print(f"   {len(gen)} linhas, {gen['ts'].min()} -> {gen['ts'].max()}")

    print("2. Carregando ERA5 processado...")
    era = load_era5()
    print(f"   {len(era)} linhas, {era['ts'].min()} -> {era['ts'].max()}")

    print("3. Merge...")
    df = pd.merge(gen, era, on="ts", how="inner")
    df = df.sort_values("ts").reset_index(drop=True)
    df = df.dropna(subset=["gen_ne"]).reset_index(drop=True)
    print(f"   casadas: {len(df)}")

    df["target"] = df["gen_ne"].shift(-1)
    for lag in [1, 2, 3, 4, 6, 12, 24]:
        df[f"lag_{lag}h"] = df["gen_ne"].shift(lag)
    for d in [1, 2, 3, 4, 6, 12]:
        df[f"delta_{d}h"] = df["gen_ne"].diff(d)
    for w in [3, 6, 12, 24]:
        df[f"roll_{w}h_mean"] = df["gen_ne"].rolling(w, min_periods=1).mean()
        df[f"roll_{w}h_std"] = df["gen_ne"].rolling(w, min_periods=1).std()
        df[f"roll_{w}h_min"] = df["gen_ne"].rolling(w, min_periods=1).min()
        df[f"roll_{w}h_max"] = df["gen_ne"].rolling(w, min_periods=1).max()
    for c in Meteo_FE + ["ghi_solar_ne", "ghi_eol"]:
        if c not in df.columns:
            continue
        for lag in Meteo_LAG:
            df[f"{c}_lag_{lag}"] = df[c].shift(lag)

    df["hour"] = df["ts"].dt.hour
    df["hour_sin"] = np.sin(2 * np.pi * df["hour"] / 24)
    df["hour_cos"] = np.cos(2 * np.pi * df["hour"] / 24)
    df["dow"] = df["ts"].dt.dayofweek
    df["dow_sin"] = np.sin(2 * np.pi * df["dow"] / 7)
    df["dow_cos"] = np.cos(2 * np.pi * df["dow"] / 7)
    df["month"] = df["ts"].dt.month
    df["month_sin"] = np.sin(2 * np.pi * df["month"] / 12)
    df["month_cos"] = np.cos(2 * np.pi * df["month"] / 12)
    df["doy"] = df["ts"].dt.dayofyear
    df["doy_sin"] = np.sin(2 * np.pi * df["doy"] / 365.25)
    df["doy_cos"] = np.cos(2 * np.pi * df["doy"] / 365.25)

    df = df.dropna(subset=["target"]).reset_index(drop=True)

    SPLIT = pd.Timestamp("2026-05-01 00:00:00")
    tr = df[df["ts"] < SPLIT]; te = df[df["ts"] >= SPLIT]

    print(f"\n4. Dataset: {df.shape[0]} linhas | {df['ts'].min()} -> {df['ts'].max()}")
    print(f"   Split: train {len(tr)} ({tr['ts'].min().date()}->{tr['ts'].max().date()}) | "
          f"test {len(te)} ({te['ts'].min().date()}->{te['ts'].max().date()})")
    if "ws_100m" in df:
        print(f"   Corr(target, ws_100m) = {df['target'].corr(df['ws_100m']):.3f}")
        print(f"   Corr(target, ws_hub)  = {df['target'].corr(df['ws_hub']):.3f}")
        print(f"   Corr(target, ghi_eol) = {df['target'].corr(df['ghi_eol']):.3f}")

    out = DATA_PROC / "dataset_treino_era5.parquet"
    df.to_parquet(out, index=False)
    info = {
        "rows": len(df), "start": str(df["ts"].min()), "end": str(df["ts"].max()),
        "split_date": str(SPLIT), "train_rows": len(tr), "test_rows": len(te),
        "corr_ws100m": round(float(df["target"].corr(df["ws_100m"])), 4),
        "corr_ws_hub": round(float(df["target"].corr(df["ws_hub"])), 4),
        "era5_meteo_features": Meteo_FE + ["ghi_solar_ne", "ghi_eol"],
    }
    (DATA_PROC / "dataset_treino_era5_info.json").write_text(
        json.dumps(info, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n5. Salvo: {out}")


if __name__ == "__main__":
    main()
