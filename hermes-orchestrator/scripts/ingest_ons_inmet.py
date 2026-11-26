"""
Hermes Orchestrator - Ingestão INMET BDMEP (estações automáticas)
URL corrigida: portal.inmet.gov.br/uploads/dadoshistoricos/{ano}.zip
O WAF do INMET bloqueia User-Agent de curl/lib default -> usar UA de navegador.
Cada zip contém 1 CSV por estação automática (ex.: INMET_*_A001_*.CSV).
Baixa os anos do período do pipeline (2023..2026) para data/raw/inmet/.
"""
import json
import logging
import os
import shutil
import urllib.request
import zipfile
from datetime import datetime
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_INMET = PROJECT_ROOT / "data" / "raw" / "inmet"
MANIFEST = PROJECT_ROOT / "data" / "metadata" / "inmet_manifest.json"

BASE = "https://portal.inmet.gov.br/uploads/dadoshistoricos"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36")
YEARS = [2023, 2024, 2025, 2026]


def fetch(url: str, out: Path, timeout: int = 600) -> bool:
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        # valida integridade do zip antes de reusar
        try:
            if zipfile.is_zipfile(out) and out.stat().st_size > 1000:
                logger.info(f"{out.name}: já existe e é zip válido")
                return True
        except Exception:
            pass
        out.unlink(missing_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        tmp = out.with_suffix(".part")
        with open(tmp, "wb") as fh:
            shutil.copyfileobj(r, fh)
        shutil.move(str(tmp), out)
    ok = zipfile.is_zipfile(out)
    logger.info(f"{out.name}: {'OK' if ok else 'FALHA.zip inválido'} ({out.stat().st_size/1e6:.1f} MB)")
    return ok


def main():
    raw_meta = {"source": "INMET BDMEP estações automáticas",
                "base_url": BASE, "user_agent_note": "WAF exige UA navegador",
                "retrieved_at": datetime.utcnow().isoformat(timespec="seconds") + "Z",
                "years": [str(y) for y in YEARS], "files": []}
    for year in YEARS:
        url = f"{BASE}/{year}.zip"
        out = RAW_INMET / f"inmet_bdmep_{year}.zip"
        ok = fetch(url, out)
        raw_meta["files"].append({"year": year, "file": out.name,
                                  "bytes": out.stat().st_size if out.exists() else 0,
                                  "ok": ok, "source_url": url})
    RAW_INMET.mkdir(parents=True, exist_ok=True)
    MANIFEST.write_text(json.dumps(raw_meta, ensure_ascii=False, indent=2), encoding="utf-8")
    ok_n = sum(1 for f in raw_meta["files"] if f["ok"])
    print(f"=== INMET: {ok_n}/{len(YEARS)} anos OK ===")
    for f in raw_meta["files"]:
        print(f"  {f['year']}: {f['file']} ({f['bytes']/1e6:.1f} MB) ok={f['ok']}")


if __name__ == "__main__":
    main()
