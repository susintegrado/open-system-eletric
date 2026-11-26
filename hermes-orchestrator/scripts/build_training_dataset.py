"""
Hermes Orchestrator - Build Training Dataset (meteo + target)
Monta o dataset de treino integrado: geração eólica NE (target) + features meteo NASA POWER.
Janela: 2023-01-01 -> última observação completa (2026-09-30)
Saída: data/processed/dataset_treino_meteo.parquet + json de validação
"""
import json
from pathlib import Path
import numpy as np
import pandas as pd
import sqlite3

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_PROC = PROJECT_ROOT / "data" / "processed"
DATA_PROC.mkdir(parents=True, exist_ok=True)

Meteo_FEATURES = ["ws50m", "ws10m", "wd50m", "wd10m", "t2m", "rh2m", "ps", "allsky_sfc_sw_dwn", "clrsky_sfc_sw_dwn"]

def load_generation() -> pd.DataFrame:
    conn = sqlite3.connect(str((Path.home() / ".energetico" / "jobs.db") if (Path.home() / ".energetico" / "jobs.db").exists() else (PROJECT_ROOT / "jobs.db")))
    q = """
        SELECT source_timestamp AS ts, value_mwmed AS gen_ne
          FROM generation_observations
         WHERE subsystem='NE' AND technology='Eólica'
           AND aggregation_level='subsystem_hourly'
           AND transform_version='ons-ne-wind-hourly-v1'
         ORDER BY source_timestamp ASC """
    df = pd.read_sql_query(q, conn)
    conn.close()
    df["ts"] = pd.to_datetime(df["ts"])
    return df

def load_meteo() -> pd.DataFrame:
    df = pd.read_parquet(PROJECT_ROOT / "data/raw/nasa_power/nasa_power_hourly_2023_2026.parquet")
    df = df[df["point"] == "EOLICO_NE"].copy()
    df["ts"] = pd.to_datetime(df["datetime"]).dt.floor("h")
    df = df.rename(columns={
        "allsky_sw_dwn": "allsky_sfc_sw_dwn",
        "clrsky_sw_dwn": "clrsky_sfc_sw_dwn",
    })
    keep = ["ts"] + [c for c in Meteo_FEATURES if c in df.columns]
    df = df[keep].sort_values("ts").drop_duplicates("ts")
    return df

def main():
    print("1. Carregando geração NE...")
    gen = load_generation()
    # só janela com horário meteo (2023+)
    gen = gen[gen["ts"] >= "2023-01-01"].copy()
    print(f"   geração: {len(gen)} linhas, {gen['ts'].min()} -> {gen['ts'].max()}")

    print("2. Carregando meteo NASA POWER (EOLICO_NE)...")
    met = load_meteo()
    print(f"   meteo: {len(met)} linhas, {met['ts'].min()} -> {met['ts'].max()}")
    print(f"   features meteo: {[c for c in met.columns if c != 'ts']}")

    print("3. Merge por timestamp...")
    df = pd.merge(gen, met, on="ts", how="inner")
    df = df.sort_values("ts").reset_index(drop=True)
    print(f"   casadas: {len(df)} linhas")

    # remove nulos no target
    df = df.dropna(subset=["gen_ne"]).reset_index(drop=True)
    print(f"   após dropna target: {len(df)}")

    # 4. Target t+1 e features
    df["target"] = df["gen_ne"].shift(-1)

    # lags de potência (autorregressivos)
    for lag in [1, 2, 3, 4, 6, 12, 24]:
        df[f"lag_{lag}h"] = df["gen_ne"].shift(lag)
    for diff in [1, 2, 3, 4, 6, 12]:
        df[f"delta_{diff}h"] = df["gen_ne"].diff(diff)
    for w in [3, 6, 12, 24]:
        df[f"roll_{w}h_mean"] = df["gen_ne"].rolling(w, min_periods=1).mean()
        df[f"roll_{w}h_std"] = df["gen_ne"].rolling(w, min_periods=1).std()
        df[f"roll_{w}h_min"] = df["gen_ne"].rolling(w, min_periods=1).min()
        df[f"roll_{w}h_max"] = df["gen_ne"].rolling(w, min_periods=1).max()

    # lags de meteo (conhecidos em t)
    for col in Meteo_FEATURES:
        if col not in df.columns:
            continue
        for lag in [1, 2, 3]:
            df[f"{col}_lag_{lag}"] = df[col].shift(lag)

    # cíclicas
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

    # drop da última linha (target NaN) e reindex
    df = df.dropna(subset=["target"]).reset_index(drop=True)

    # 5. Validação: correlações
    print("\n4. Validação do dataset:")
    print(f"   shape final: {df.shape}")
    print(f"   período: {df['ts'].min()} -> {df['ts'].max()}")

    corr_ws = df["target"].corr(df["ws50m"]) if "ws50m" in df else np.nan
    corr_ws10 = df["target"].corr(df["ws10m"]) if "ws10m" in df else np.nan
    print(f"   Corr(target, ws50m)  = {corr_ws:.3f}")
    print(f"   Corr(target, ws10m)  = {corr_ws10:.3f}")

    # split cronológico compatível com pipeline
    SPLIT = pd.Timestamp("2026-05-01 00:00:00")
    train = df[df["ts"] < SPLIT]
    test = df[df["ts"] >= SPLIT]
    print(f"   Split {SPLIT.date()}: treino {len(train)} ({train['ts'].min().date()}->{train['ts'].max().date()}), "
          f"teste {len(test)} ({test['ts'].min().date()}->{test['ts'].max().date()})")
    print(f"   Fração teste: {len(test)/len(df):.1%}")

    # completude meteo
    for col in Meteo_FEATURES:
        if col in df.columns:
            print(f"   {col}: não-nulos {df[col].notna().mean():.1%} | min {df[col].min():.2f} | max {df[col].max():.2f}")

    # 6. Salva
    out_path = DATA_PROC / "dataset_treino_meteo.parquet"
    df.to_parquet(out_path, index=False, compression="snappy")
    print(f"\n5. Salvo: {out_path} ({df.shape[0]} rows)")

    info = {
        "rows": len(df), "cols": list(df.columns),
        "start": str(df["ts"].min()), "end": str(df["ts"].max()),
        "split_date": str(SPLIT), "train_rows": len(train), "test_rows": len(test),
        "corr_target_ws50m": round(float(corr_ws), 4),
        "corr_target_ws10m": round(float(corr_ws10), 4),
        "meteo_features": Meteo_FEATURES,
    }
    info_path = DATA_PROC / "dataset_treino_meteo_info.json"
    info_path.write_text(json.dumps(info, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"   info: {info_path}")

if __name__ == "__main__":
    main()
