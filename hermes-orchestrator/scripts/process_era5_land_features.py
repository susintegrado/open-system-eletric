"""
Hermes Orchestrator - ERA5-Land mensal -> features auxiliares por ativo (parquet)
Lê os 5 arquivos extraídos (data/processed/_era5_land_extract/<década>/data_0.nc)
e extrai t2m, d2m, sp, u10, v10, ssrd nos pontos dos ativos (EOLICO_NE, SOLAR_NE).
Saída mensal: data/processed/features_era5_land_ne.parquet (1 linha por ativo/mês).
Usa h5py (a lib netCDF4 nativa falha em caminhos com 'Área de Trabalho' no Windows).
"""
from pathlib import Path
import numpy as np
import pandas as pd
import h5py

PROJECT_ROOT = Path(__file__).resolve().parents[1]
EXTRACT = PROJECT_ROOT / "data" / "processed" / "_era5_land_extract"
OUT = PROJECT_ROOT / "data" / "processed" / "features_era5_land_ne.parquet"

ASSETS = [
    {"asset_id": "EOLICO_NE", "lat": -9.38, "lon": -40.50},
    {"asset_id": "SOLAR_NE", "lat": -13.25, "lon": -43.44},
]
VARS = ["t2m", "d2m", "sp", "u10", "v10", "ssrd"]


def extract_at(lat, lon, lats, lons, values):
    """Retorna série temporal (1D, por mês) no ponto (lat,lon): nearest primeiro,
    fallback expandindo a janela espacial para pixels NaN (mais robusto que bilinear
    num grid com ~35% de NaN fora da região de interesse do CDS)."""
    li = int(abs(lats - lat).argmin())
    lj = int(abs(lons - lon).argmin())
    out = np.full(values.shape[0], np.nan, dtype=float)
    missing = np.isnan(values[..., li, lj])
    out[~missing] = values[..., li, lj][~missing]
    # para os meses com NaN no pixel central, tenta janelas crescentes
    for r in range(1, 10):
        idx = np.where(np.isnan(out))[0]
        if len(idx) == 0:
            break
        rows = slice(max(li - r, 0), min(li + r + 1, len(lats)))
        cols = slice(max(lj - r, 0), min(lj + r + 1, len(lons)))
        block = values[idx][:, rows, cols]  # (n_miss, R, C), janela ainda intacta nas últimas 2 dims
        bmask = ~np.isnan(block)
        has = bmask.any(axis=(1, 2))
        for k, i in enumerate(idx):
            if has[k] and np.isnan(out[i]):
                out[i] = block[k][bmask[k]].mean()
    return out


def main():
    files = sorted(EXTRACT.glob("*/data_0.nc"))
    if not files:
        print("Nenhum arquivo extraído em", EXTRACT)
        return
    frames = []
    for f in files:
        h = h5py.File(f, "r")
        lats = h["latitude"][:]
        lons = h["longitude"][:]
        vts = pd.to_datetime(h["valid_time"][:], unit="s")
        # dias do mês de cada timestamp (necessário para converter ssrd acumulado em média horária W/m²)
        days = vts.days_in_month.values if hasattr(vts, "days_in_month") else pd.Series(vts).dt.days_in_month.values
        for a in ASSETS:
            lat, lon = a["lat"], a["lon"]
            rec = {"timestamp": vts, "asset_id": a["asset_id"]}
            for var in VARS:
                if var == "ssrd":
                    ssrd_j = extract_at(lat, lon, lats, lons, h[var][:])  # J/m² acumulado no mês
                    rec["ssrd_mean_Wm2"] = ssrd_j / (np.maximum(days, 1) * 24 * 3600)  # W/m² médio no mês
                    rec["ssrd_total_MJ_m2"] = ssrd_j / 1e6  # acumulado total no mês em MJ/m²
                elif var == "t2m":
                    rec["t2m"] = extract_at(lat, lon, lats, lons, h[var][:]) - 273.15
                elif var == "d2m":
                    rec["d2m"] = extract_at(lat, lon, lats, lons, h[var][:]) - 273.15
                elif var == "sp":
                    rec["sp"] = extract_at(lat, lon, lats, lons, h[var][:]) / 100.0
                elif var == "u10":
                    rec["u10"] = extract_at(lat, lon, lats, lons, h[var][:])
                elif var == "v10":
                    rec["v10"] = extract_at(lat, lon, lats, lons, h[var][:])
            frames.append(pd.DataFrame(rec))
        h.close()
        print(f"  ok {files.index(f)+1}/5")

    if not frames:
        return
    feats = pd.concat(frames, ignore_index=True)
    feats["timestamp"] = pd.to_datetime(feats["timestamp"])
    feats["ws10"] = np.sqrt(feats["u10"] ** 2 + feats["v10"] ** 2)
    feats = feats.drop_duplicates(["asset_id", "timestamp"]).sort_values(
        ["asset_id", "timestamp"]).reset_index(drop=True)
    feats.to_parquet(OUT, index=False)
    print(f"\nSalvo: {OUT} | {feats.shape[0]} linhas | cols: {list(feats.columns)}")
    print(f"  por ativo: {feats.groupby('asset_id').size().to_dict()}")
    print(f"  período: {feats['timestamp'].min()} -> {feats['timestamp'].max()}")


if __name__ == "__main__":
    main()
