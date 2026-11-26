"""
Hermes Orchestrator - Pipeline completo ERA5 (a ser rodado quando o download terminar)
1. Valida que os 15 trimestres 2023Q1..2026Q3 estão presentes em data/raw/era5/
2. process_era5_features.py  (incremental - só processa os novos)
3. rebuild_dataset_era5.py   (regenera dataset_treino_era5.parquet)
4. train_quantile_era5.py    (P10/P50/P90 + conformal)
Uso:  PYTHONPATH=. uv run python scripts/run_full_era5_pipeline.py [--method cqr|symmetric] [--force]
"""
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_E = PROJECT_ROOT / "data" / "raw" / "era5"

# trimestres esperados 2023Q1..2026Q3 (15)
QUARTERS = []
for year in [2023, 2024, 2025, 2026]:
    last = 4 if year < 2026 else 3
    for q in range(1, last + 1):
        m0 = (q - 1) * 3 + 1
        m1 = q * 3
        QUARTERS.append(f"era5_hourly_{year}_{m0:02d}to{m1:02d}_NE.nc")

def main():
    method = "symmetric"
    force = False
    for i, a in enumerate(sys.argv):
        if a == "--method" and i + 1 < len(sys.argv):
            method = sys.argv[i + 1]
        if a == "--force":
            force = True

    present = [q for q in QUARTERS if (RAW_E / q).exists()]
    missing = [q for q in QUARTERS if q not in present]
    print(f"Trimestres ERA5: {len(present)}/{len(QUARTERS)} presentes")
    if missing:
        print(f"FALTANDO ({len(missing)}):")
        for m in missing:
            print(f"  - {m}")
        if not force:
            print("\nParei: download ainda não completou. Re-rodar quando terminar.")
            return 1

    print("\n[1/3] Processando features ERA5...")
    r = subprocess.run([sys.executable, "scripts/process_era5_features.py"])
    if r.returncode != 0:
        print("FALHA em process_era5_features")
        return r.returncode

    print("\n[2/3] Rebuild dataset de treino...")
    r = subprocess.run([sys.executable, "scripts/rebuild_dataset_era5.py"])
    if r.returncode != 0:
        print("FALHA em rebuild_dataset_era5")
        return r.returncode

    print(f"\n[3/3] Treino quantílico (método: {method})...")
    r = subprocess.run([sys.executable, "scripts/train_quantile_era5.py", "--method", method])
    if r.returncode != 0:
        print("FALHA em train_quantile_era5")
        return r.returncode

    print("\n=== PIPELINE ERA5 COMPLETO ===")
    dset = PROJECT_ROOT / "data" / "processed" / "dataset_treino_era5.parquet"
    print(f"Dataset final: {dset}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
