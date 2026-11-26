"""
Hermes Orchestrator - Integra ERA5-Land mensal como features auxiliares ao dataset de treino.
Usa t2m, d2m, sp, u10, v10 (limpos, em unidades físicas corretas).
Gera features de CLIMATOLOGIA MENSAL (não usa ssrd diretamente — tem escala incerta,
redundante com ghi do ERA5 horário já presente no dataset):
  - anomaly_t2m   : t2m - média climática mensal no ponto
  - anomaly_sp    : sp  - média climática mensal no ponto
  - anomaly_ws10  : ws10 - velocidade do vento em 10m (m/s), em anomalia
  - month_clim_t2m: média climática de t2m por mês (característica de sazonalidade)
  - month_clim_ws10
  - t2m_median_clim: climatologia mensal do ponto (característica de sazonalidade)
Merge com o dataset de treino por timestamp mensal (cada linha horária recebe o valor
mensal do seu mês, forward-filled).
Usa h5py (netCDF4 não abre em caminhos Windows com 'Área de Trabalho').
"""
import json
from pathlib import Path
import numpy as np
import pandas as pd
import h5py

PROJECT_ROOT = Path(__file__).resolve().parents[1]
LAND_FEAT = PROJECT_ROOT / "data" / "processed" / "features_era5_land_ne.parquet"
DATASET_IN = PROJECT_ROOT / "data" / "processed" / "dataset_treino_era5.parquet"
DATASET_OUT = PROJECT_ROOT / "data" / "processed" / "dataset_treino_era5.parquet"


def load_land_monthly() -> pd.DataFrame:
    """Carrega features mensais ERA5-Land por ativo (já processadas)."""
    df = pd.read_parquet(LAND_FEAT)
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    df["month"] = df["timestamp"].dt.month
    return df


def climatology(df_land: pd.DataFrame) -> dict:
    """Média climática por ativo/mês de t2m, sp, ws10."""
    clim = {}
    for aid in df_land["asset_id"].unique():
        sub = df_land[df_land["asset_id"] == aid]
        for var in ["t2m", "sp", "ws10", "ssrd_mean_Wm2"]:
            if var in sub.columns:
                clim[(aid, var)] = sub.groupby("month")[var].mean().to_dict()
    return clim


def main():
    print("1. Carregando ERA5-Land mensal...")
    land = load_land_monthly()
    print(f"   {len(land)} linhas | {land['timestamp'].min()} -> {land['timestamp'].max()}")

    print("2. Construindo climatologia...")
    clim = climatology(land)
    print(f"   clim entries: {len(clim)} (ativo × variável × mês)")

    print("3. Carregando dataset de treino (horário)...")
    ds = pd.read_parquet(DATASET_IN)
    ds["ts"] = pd.to_datetime(ds["ts"])
    ds["month"] = ds["ts"].dt.month
    n0 = len(ds)
    print(f"   {n0} linhas | {ds['ts'].min()} -> {ds['ts'].max()}")

    # Para cada ativo, calcula anomalia e climatologia
    # O dataset de treino tem colunas para EOLICO_NE e SOLAR_NE mas usa as meteo
    # do EOLICO_NE para o alvo (geração NE agregada).
    # Features ERA5-Land: usamos EOLICO_NE para o ativo principal de vento
    aid_main = "EOLICO_NE"
    aid_sol = "SOLAR_NE"

    def add_features(df: pd.DataFrame, aid: str) -> pd.DataFrame:
        sub = land[land["asset_id"] == aid].set_index("month")
        # cria coluna mensal constante por índice
        month_map = sub["t2m"].to_dict()
        month_map_ws = sub["ws10"].to_dict()

        df = df.copy()
        df["land_t2m_month"] = df["month"].map(month_map)
        df["land_ws10_month"] = df["month"].map(month_map_ws)
        df["land_t2m_anomaly"] = df["t2m"] - df["land_t2m_month"]
        # ws_hub é a velocidade no hub (aprox 120m) do ERA5 horário; land_ws10 é 10m do ERA5-Land
        # ratio como proxy de shear/climatologia
        df["land_ws10_anomaly"] = df["ws_hub"] / df["land_ws10_month"].replace(0, np.nan)
        # climatologia mensal (característica de sazonalidade)
        df["land_clim_t2m"] = df["month"].map(
            {mo: clim[(aid, "t2m")][mo] for mo in clim.get((aid, "t2m"), {})})
        df["land_clim_ws10"] = df["month"].map(
            {mo: clim[(aid, "ws10")][mo] for mo in clim.get((aid, "ws10"), {})})
        return df

    print("4. Adicionando features ERA5-Land...")
    n_cols_before = len(ds.columns)

    # land do EOLICO (vento) para todas as linhas (são features meteorológicas compartilhadas)
    ds = add_features(ds, aid_main)

    n_new = len(ds.columns) - n_cols_before
    print(f"   {n_new} novas colunas: {[c for c in ds.columns if c.startswith('land_')]}")

    # drop colunas temporárias
    ds = ds.drop(columns=["month"])

    # validação
    land_cols = [c for c in ds.columns if c.startswith("land_")]
    for c in land_cols:
        n_nan = ds[c].isna().sum()
        if n_nan:
            print(f"   AVISO: {c} tem {n_nan} NaN ({n_nan/len(ds):.1%})")
        else:
            print(f"   OK {c}: sem NaN")

    print("5. Salvando dataset atualizado...")
    ds.to_parquet(DATASET_OUT, index=False)
    print(f"   {DATASET_OUT} | {ds.shape[0]} linhas, {ds.shape[1]} colunas")

    # info metadata
    info_out = PROJECT_ROOT / "data" / "processed" / "dataset_treino_era5_info.json"
    info = json.loads(info_out.read_text(encoding="utf-8"))
    info["land_features"] = land_cols
    info["land_clim_version"] = "era5-land-monthly-2021-2026-clim"
    info_out.write_text(json.dumps(info, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"   info atualizada: {info_out}")
    print("\n=== Features ERA5-Land integradas ===")


if __name__ == "__main__":
    main()
