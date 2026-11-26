"""
Hermes Orchestrator - Process ERA5 hourly .zip(2 netcdf) -> features por ativo (parquet)
CDS entrega .zip com instant (u100/v100/u10/v10/t2m) + accum (ssrd). Extrai, interpola, salva.
Re-executável: processa apenas os zips ainda não convertidos (manifest incremental).
"""
import json
import zipfile
from pathlib import Path
import numpy as np
import pandas as pd
import xarray as xr

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_E = PROJECT_ROOT / "data" / "raw" / "era5"
OUT = PROJECT_ROOT / "data" / "processed"
# Cache de extração em caminho SEM caracteres não-ASCII: a lib netCDF4 nativa
# não abre arquivos em caminhos com 'Área de Trabalho' no Windows.
_scratch = Path(__import__("os").environ.get("TMPDIR", str(OUT)))
CACHE = _scratch / "era5_extract"
CACHE.mkdir(parents=True, exist_ok=True)
MANIFEST = OUT / "features_era5_ne_manifest.json"

ASSETS = [
    {"asset_id": "EOLICO_NE", "lat": -9.38, "lon": -40.50},
    {"asset_id": "SOLAR_NE", "lat": -13.25, "lon": -43.44},
]
HUB_H = 120.0
ALPHA = 0.14


def open_sources(f: Path):
    """Extrai instant+accum do zip e abre (ou reusa o extraído em cache)."""
    head = f.read_bytes()[:2]
    d_in = CACHE / f"{f.stem}_instant.nc"
    d_ac = CACHE / f"{f.stem}_accum.nc"
    if head == b"PK":
        with zipfile.ZipFile(f) as z:
            names = z.namelist()
            inst = next((n for n in names if "instant" in n), None)
            acc = next((n for n in names if "accum" in n), None)
            if inst and not d_in.exists():
                with z.open(inst) as src, open(d_in, "wb") as dst:
                    dst.write(src.read())
            if acc and not d_ac.exists():
                with z.open(acc) as src, open(d_ac, "wb") as dst:
                    dst.write(src.read())
    ds_i = xr.open_dataset(d_in) if d_in.exists() else None
    ds_a = xr.open_dataset(d_ac) if d_ac.exists() else None
    return ds_i, ds_a


def main():
    files = sorted(RAW_E.glob("era5_hourly_*.nc"))
    files = [f for f in files if f.stat().st_size > 0]
    if not files:
        print("Nenhum arquivo ERA5 hourly ainda")
        return

    # manifest de arquivos já processados
    done = set()
    if MANIFEST.exists():
        done = set(json.loads(MANIFEST.read_text(encoding="utf-8")).get("processed_files", []))
    pending = [f for f in files if f.name not in done]
    print(f"{len(files)} zips, {len(pending)} pendentes (já processados: {len(done)})")

    frames = []
    for f in pending:
        ds_i, ds_a = open_sources(f)
        if ds_i is None:
            print(f"  SKIP {f.name}: não abriu", flush=True)
            continue
        try:
            times = pd.to_datetime(ds_i["valid_time"].values)
            lats, lons = ds_i["latitude"].values, ds_i["longitude"].values
            n = len(times)
            has_ssrd = ds_a is not None and "ssrd" in ds_a.variables
            for a in ASSETS:
                lat, lon = a["lat"], a["lon"]
                li = int(abs(lats - lat).argmin())
                ji = int(abs(lons - lon).argmin())
                u100 = ds_i["u100"].values[:n, li, ji]
                v100 = ds_i["v100"].values[:n, li, ji]
                u10 = ds_i["u10"].values[:n, li, ji]
                v10 = ds_i["v10"].values[:n, li, ji]
                t2m = ds_i["t2m"].values[:n, li, ji]
                if has_ssrd:
                    ta = pd.to_datetime(ds_a["valid_time"].values)
                    # alinha ssrd no índice real (assume mesmo eixo)
                    ssrd = ds_a["ssrd"].values[:n, li, ji]
                else:
                    ssrd = np.zeros(n)
                ws100 = np.sqrt(u100**2 + v100**2)
                wd100 = (np.degrees(np.arctan2(-u100, -v100)) + 360) % 360
                ws10 = np.sqrt(u10**2 + v10**2)
                wd10 = (np.degrees(np.arctan2(-u10, -v10)) + 360) % 360
                ghi = ssrd / 3600.0
                t2m_c = t2m - 273.15
                ws_hub = ws100 * (HUB_H / 100.0) ** ALPHA
                frames.append(pd.DataFrame({
                    "timestamp": times,
                    "asset_id": a["asset_id"],
                    "ws_100m": ws100, "wd_100m": wd100,
                    "ws_10m": ws10, "wd_10m": wd10,
                    "ws_hub": ws_hub,
                    "ghi": ghi, "t2m": t2m_c,
                }))
            print(f"  OK {f.name}: {n} timestamps", flush=True)
        finally:
            if ds_i is not None:
                ds_i.close()
            if ds_a is not None:
                ds_a.close()

    if frames:
        feats = pd.concat(frames, ignore_index=True)
        out = OUT / "features_era5_ne.parquet"
        # merge com existente
        if out.exists():
            old = pd.read_parquet(out)
            feats = pd.concat([old, feats], ignore_index=True)
        feats = feats.drop_duplicates(["asset_id", "timestamp"]).sort_values(
            ["asset_id", "timestamp"]).reset_index(drop=True)
        feats.to_parquet(out, index=False)
        print(f"\nSalvo: {out} | {feats.shape[0]} rows | cols: {list(feats.columns)}")
        print(f"  por ativo: {feats.groupby('asset_id').size().to_dict()}")
        print(f"  período: {feats['timestamp'].min()} -> {feats['timestamp'].max()}")

    # atualiza manifest com todos os processados (incluindo os novos)
    all_done = sorted(set(done) | {f.name for f in pending if f.name not in done})
    MANIFEST.write_text(json.dumps({"processed_files": all_done}, indent=2), encoding="utf-8")
    print(f"  manifest atualizado: {len(all_done)} arquivos")


if __name__ == "__main__":
    main()
