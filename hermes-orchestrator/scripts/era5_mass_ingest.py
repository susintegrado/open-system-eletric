"""
Hermes Orchestrator - ERA5 Mass Ingestion (scripts/era5_mass_ingest.py)
Baixa ERA5-Land monthly 1981-2026 (climatologia mensal) + ERA5 single-levels hourly 2023-2026
(vento 100m/10m u/v, ssrd, t2m) para os clusters eólico/solar NE + SE/S/N.
Usa a fila CDS do CDS; cada request individual é feito na ordem correta.
"""
import cdsapi
import logging
import os
import sys
import time
from pathlib import Path
from datetime import datetime

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)
logging.getLogger("cdsapi").setLevel(logging.INFO)

RAW = Path("data/raw/era5_land")
RAW_E = Path("data/raw/era5")
RAW.mkdir(parents=True, exist_ok=True)
RAW_E.mkdir(parents=True, exist_ok=True)

key = None
for line in open(".env", encoding="utf-8"):
    k, _, v = line.partition("=")
    if k.strip() == "CDSAPI_KEY":
        key = v.strip()
assert key, "CDSAPI_KEY not found in .env"

c = cdsapi.Client(url="https://cds.climate.copernicus.eu/api", key=key)

# Área do Brasil (N,W,S,E)
BRAZIL_AREA = [5.0, -75.0, -35.0, -30.0]
# Área NE eólica/solar (cluster principal) -> menor volume para horário
NE_AREA = [-1.0, -46.0, -15.0, -37.0]
# Área SE/S (hidro + BESS) para horário complementar
SES_AREA = [-15.0, -55.0, -27.0, -44.0]

def retrieve(dataset, req, out, retries=2):
    for attempt in range(retries):
        try:
            c.retrieve(dataset, req, str(out))
            if out.exists() and out.stat().st_size > 0:
                return True
            print(f"    retry (arquivo nao apareceu), tentativa {attempt+1}")
        except Exception as e:
            print(f"    attempt {attempt+1} falhou: {type(e).__name__}: {str(e)[:300]}")
            time.sleep(10)
    return False

def main():
    start = time.time()

    # ============ 1) ERA5-Land MONTHLY climatologia 1981-2026 ============
    print("=" * 70)
    print("PARTE 1: ERA5-Land MONTHLY MEANS (climatologia mensal)")
    print("=" * 70)
    # annual chunks de 10 anos para não estourar o arquivo
    annual_ranges = [
        (1981, 1990), (1991, 2000), (2001, 2010), (2011, 2020), (2021, 2026),
    ]
    for y0, y1 in annual_ranges:
        out = RAW / f"era5_land_monthly_{y0}_{y1}.nc"
        if out.exists() and out.stat().st_size > 1000:
            print(f"  já existe {out.name} ({out.stat().st_size/1e6:.0f} MB)")
            continue
        req = {
            "product_type": "reanalysis",
            "format": "netcdf",
            "variable": [
                "10m_u_component_of_wind", "10m_v_component_of_wind",
                "surface_solar_radiation_downwards", "2m_temperature", "surface_pressure",
                "2m_dewpoint_temperature",
            ],
            "year": [str(y) for y in range(y0, y1 + 1)],
            "month": [f"{m:02d}" for m in range(1, 13)],
            "area": BRAZIL_AREA,
        }
        t0 = time.time()
        print(f"  [{y0}-{y1}] enfileirando...", flush=True)
        ok = retrieve("reanalysis-era5-land-monthly-means", req, out)
        if ok:
            print(f"    OK em {time.time()-t0:.0f}s -> {out.stat().st_size/1e6:.1f} MB")
        else:
            print(f"    FALHOU [{y0}-{y1}]")

    # ============ 2) ERA5 single-levels HOURLY 2023-2026 NE + SE/S ============
    print("\n" + "=" * 70)
    print("PARTE 2: ERA5 SINGLE-LEVELS HOURLY (vento 100/10m + ssrd + t2m)")
    print("=" * 70)
    variables = [
        "100m_u_component_of_wind", "100m_v_component_of_wind",
        "10m_u_component_of_wind", "10m_v_component_of_wind",
        "surface_solar_radiation_downwards", "2m_temperature",
        "2m_dewpoint_temperature", "surface_pressure",
    ]
    total_dl = 0
    for year in [2023, 2024, 2025, 2026]:
        for area_name, area in [("NE", NE_AREA), ("SES", SES_AREA)]:
            out = RAW_E / f"era5_{year}_{area_name}.nc"
            if out.exists() and out.stat().st_size > 1000:
                print(f"  já existe {out.name} ({out.stat().st_size/1e6:.0f} MB)")
                total_dl += out.stat().st_size
                continue
            req = {
                "product_type": "reanalysis",
                "format": "netcdf",
                "variable": variables,
                "year": [str(year)],
                "month": [f"{m:02d}" for m in range(1, 13)],
                "day": [f"{d:02d}" for d in range(1, 32)],
                "time": [f"{h:02d}:00" for h in range(24)],
                "area": area,
            }
            t0 = time.time()
            print(f"  [{year} {area_name}] enfileirando...", flush=True)
            try:
                c.retrieve("reanalysis-era5-single-levels", req, str(out))
                if out.exists():
                    sz = out.stat().st_size
                    total_dl += sz
                    print(f"    OK em {time.time()-t0:.0f}s -> {sz/1e6:.1f} MB")
                else:
                    print(f"    arquivo nao criado")
            except Exception as e:
                print(f"    FALHOU [{year} {area_name}]: {type(e).__name__}: {str(e)[:300]}")

    # limpeza dos testes
    for f in ["data/raw/_cds_land_test.nc", "data/raw/_cds_era5_test.nc", "data/raw/_cds_month_test.nc"]:
        Path(f).unlink(missing_ok=True)

    print("\n" + "=" * 70)
    print("ERA5 MASS INGESTION CONCLUÍDA")
    print(f"Tempo total: {time.time()-start:.0f}s | Dados baixados: {total_dl/1e9:.2f} GB")
    print("=" * 70)

if __name__ == "__main__":
    main()
