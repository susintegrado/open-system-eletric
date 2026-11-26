"""
Hermes Orchestrator - Massive Historical Data Ingestion (funcionando)
Baixa TODOS os datasets ONS Dados Abertos (dados.ons.org.br) 2023-2026 via
CKAN package_show -> URLs diretas S3 -> data/raw/ons/<key>/ e popula manifestos.

Diferenças vs plano original:
  * Domínio correto: dados.ons.org.br (dadosabertos.ons.org.br NAO resolve neste DNS)
  * IDs reais dos datasets (ear-ena -> ear-diario-por-subsistema, etc.)
  * Download direto do S3 (mesma abordagem que ja funcionou p/ 2025-2026)
"""
import asyncio
import json
import logging
from datetime import datetime
from pathlib import Path

import httpx

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_ROOT = PROJECT_ROOT / "data" / "raw" / "ons"
META_ROOT = PROJECT_ROOT / "data" / "metadata"

# Chave -> (ID real do CKAN, granularidade)
CKAN_DATASETS = {
    "carga":          ("curva-carga", "annual"),
    "geracao":        ("geracao-usina-2", "monthly"),
    "ear":            ("ear-diario-por-subsistema", "annual"),
    "ena":            ("ena-diario-por-subsistema", "annual"),
    "intercambio":    ("intercambio-nacional", "annual"),
    "intercambio_int":("intercambio-internacional", "annual"),
    "cmo_pld":        ("cmo-semi-horario", "annual"),
    "disponibilidade":("disponibilidade_usina", "monthly"),
    "reservatorios":  ("reservatorio", "snapshot"),
}

REFERENCE_YEARS = [2023, 2024, 2025, 2026]


async def discover_resources(client, ckan_id) -> list[dict]:
    """package_show -> resources PARQUET com URL direta S3."""
    url = f"https://dados.ons.org.br/api/3/action/package_show?id={ckan_id}"
    r = await client.get(url, timeout=30)
    r.raise_for_status()
    d = r.json()
    if not d.get("success"):
        raise ValueError(f"CKAN package_show {ckan_id}: {d.get('error')}")
    out = []
    for x in d["result"]["resources"]:
        if (x.get("format") or "").upper() == "PARQUET" and x.get("url"):
            out.append({"name": x.get("name", ""), "url": x["url"]})
    return out


def select_target_resources(resources) -> list[dict]:
    """Filtra recursos cujo nome contenha qualquer ano 2023-2026, dedupe por URL."""
    seen, out = set(), []
    for r in resources:
        nm = r["name"]
        if any(str(y) in nm for y in REFERENCE_YEARS) and r["url"] not in seen:
            seen.add(r["url"])
            out.append(r)
    return out


async def download(client, url: str, dest: Path) -> bool:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    try:
        async with client.stream("GET", url) as resp:
            resp.raise_for_status()
            with tmp.open("wb") as f:
                async for chunk in resp.aiter_bytes(256 * 1024):
                    f.write(chunk)
        tmp.replace(dest)
        return True
    except Exception as e:
        logger.error(f"download failed {url}: {e}")
        tmp.unlink(missing_ok=True)
        return False


async def run_ingestion():
    sem = asyncio.Semaphore(6)
    async with httpx.AsyncClient(
        timeout=httpx.Timeout(connect=15, read=180, write=30, pool=20),
        limits=httpx.Limits(max_connections=12, max_keepalive_connections=8),
        headers={"User-Agent": "Hermes-Orchestrator/1.0"},
    ) as client:
        for key, (ckan_id, _gran) in CKAN_DATASETS.items():
            logger.info(f"--- Dataset {key} ({ckan_id}) ---")
            try:
                resources = await discover_resources(client, ckan_id)
            except Exception as e:
                logger.error(f"  discover failed {key}: {e}")
                continue

            pending = select_target_resources(resources)
            dest_dir = RAW_ROOT / key
            dest_dir.mkdir(parents=True, exist_ok=True)
            new = [r for r in pending if not (dest_dir / r["url"].rsplit("/", 1)[-1]).exists()]
            logger.info(f"  {len(pending)} target resources, {len(new)} to download")

            async def grab(r, dest):
                async with sem:
                    if dest.exists() and dest.stat().st_size > 0:
                        return (r["name"], "exists")
                    ok = await download(client, r["url"], dest)
                    return (r["name"], "downloaded" if ok else "failed")

            results = await asyncio.gather(*(grab(r, dest_dir / r["url"].rsplit("/", 1)[-1]) for r in new))
            ok_count = sum(1 for _, s in results if s in ("downloaded", "exists"))
            fail_count = sum(1 for _, s in results if s == "failed")
            logger.info(f"  {key}: ok={ok_count} failed={fail_count}")

            manifest = {
                "source": f"ONS Dados Abertos, {ckan_id}",
                "dataset_url": f"https://dados.ons.org.br/dataset/{ckan_id}",
                "retrieval_scope": "2023-2026",
                "retrieved_at": datetime.utcnow().isoformat() + "Z",
                "files": [
                    {"file": r["url"].rsplit("/", 1)[-1], "source_url": r["url"]}
                    for r in pending
                ],
            }
            (META_ROOT / f"ons_{key}_manifest.json").write_text(
                json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
            )
            logger.info(f"  manifest -> data/metadata/ons_{key}_manifest.json")

    print("MASSIVE INGESTION FINISHED")


if __name__ == "__main__":
    asyncio.run(run_ingestion())
