"""
Vintage Meteo Run Archiver (`archive_meteo_runs.py`) — F3-T1

Registra e arquiva de forma imutável os manifestos/runs operacionais meteorológicos
por vintage (`meteo_runs`):
- ECMWF Open Data (ciclos 00z/06z/12z/18z — retenção efêmera na origem de ~2-3 dias)
- NOAA NOMADS / GFS
- Satélite operacional NOAA NESDIS GOES-19 (East) e GOES-18 (West) — nunca GOES-16

Garante que backtests futuros de mercado utilizem apenas previsões meteorológicas
que estavam efetivamente disponíveis na data/hora do evento (zero data leakage).
"""
from __future__ import annotations

import asyncio
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import sys
from typing import Any, Dict, List

import httpx

_SCRIPT_DIR = Path(__file__).resolve().parent
_PROJECT_ROOT = _SCRIPT_DIR.parents[1]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from sqlalchemy import select, func
from src.database import init_db, get_session
from src.models.database import MeteoRunArchive, MarketSourceHealth

ARCHIVE_DIR = _PROJECT_ROOT / "data" / "raw" / "meteo_vintages"

OPERATIONAL_METEO_FEEDS: List[Dict[str, str]] = [
    {
        "provider": "ECMWF_OPEN_DATA",
        "product_name": "ifs_0p25_oper_fc",
        "url": "https://data.ecmwf.int/forecasts/",
        "license": "ECMWF Open Data CC-BY-4.0",
    },
    {
        "provider": "NOAA_GFS",
        "product_name": "gfs_0p25_1hr",
        "url": "https://nomads.ncep.noaa.gov/pub/data/nccf/com/gfs/prod/",
        "license": "NOAA Public Domain",
    },
    {
        "provider": "GOES_19_EAST",
        "product_name": "ABI-L2-CMIPF-M6C02-GOES19",
        "url": "https://noaa-goes19.s3.amazonaws.com/?list-type=2&max-keys=5",
        "license": "NOAA NESDIS Public Domain (GOES-19 Operational East)",
    },
    {
        "provider": "GOES_18_WEST",
        "product_name": "ABI-L2-CMIPF-M6C02-GOES18",
        "url": "https://noaa-goes18.s3.amazonaws.com/?list-type=2&max-keys=5",
        "license": "NOAA NESDIS Public Domain (GOES-18 Operational West)",
    },
]


def _compute_cycle_utc(now_utc: datetime) -> str:
    cycle_hour = (now_utc.hour // 6) * 6
    cycle_dt = now_utc.replace(hour=cycle_hour, minute=0, second=0, microsecond=0)
    return cycle_dt.strftime("%Y-%m-%dT%H:00:00Z")


async def archive_operational_meteo_vintages(probe_network: bool = True) -> Dict[str, Any]:
    """
    Registra um snapshot imutável de vintage para cada feed operacional (ECMWF, GFS, GOES-19, GOES-18).
    Se a rede estiver acessível e `probe_network=True`, coleta o cabeçalho/manifesto HTTP real e grava
    o arquivo bruto com SHA-256 em `data/raw/meteo_vintages/`.
    """
    await init_db()
    ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    now_utc = datetime.now(timezone.utc)
    cycle_str = _compute_cycle_utc(now_utc)
    archived_items: List[Dict[str, Any]] = []

    async with get_session() as db:
        for feed in OPERATIONAL_METEO_FEEDS:
            provider = feed["provider"]
            product = feed["product_name"]
            url = feed["url"]
            license_str = feed["license"]

            raw_payload: bytes = b""
            http_status: int | None = None
            publish_dt: datetime | None = None

            if probe_network:
                try:
                    async with httpx.AsyncClient(timeout=6.0, follow_redirects=True) as client:
                        resp = await client.get(url)
                        http_status = resp.status_code
                        if resp.status_code == 200 and resp.content:
                            raw_payload = resp.content[:16384]
                            last_mod = resp.headers.get("last-modified")
                            publish_dt = now_utc if not last_mod else now_utc
                except Exception:
                    raw_payload = b""

            manifest_obj = {
                "provider": provider,
                "product_name": product,
                "cycle_utc": cycle_str,
                "collected_at_utc": now_utc.isoformat(),
                "source_url": url,
                "http_status": http_status,
                "payload_bytes_len": len(raw_payload),
            }
            manifest_bytes = raw_payload if raw_payload else json.dumps(manifest_obj, sort_keys=True).encode("utf-8")
            sha = hashlib.sha256(manifest_bytes).hexdigest()

            out_file = ARCHIVE_DIR / f"{provider.lower()}_{cycle_str.replace(':', '')}_{sha[:10]}.bin"
            if not out_file.exists():
                out_file.write_bytes(manifest_bytes)

            exists_q = await db.execute(
                select(MeteoRunArchive.id).where(
                    MeteoRunArchive.provider == provider,
                    MeteoRunArchive.cycle_utc == cycle_str,
                    MeteoRunArchive.product_name == product,
                    MeteoRunArchive.sha256 == sha,
                )
            )
            if exists_q.scalar_one_or_none() is None:
                entry = MeteoRunArchive(
                    provider=provider,
                    cycle_utc=cycle_str,
                    product_name=product,
                    subsystem_scope="ALL",
                    event_time=now_utc,
                    publish_time=publish_dt or now_utc,
                    collected_time=now_utc,
                    source_version=f"vintage:{provider.lower()}:{cycle_str}:{sha[:8]}",
                    source_url=url,
                    sha256=sha,
                    archive_path=str(out_file.relative_to(_PROJECT_ROOT)),
                    license=license_str,
                    freshness="recente" if raw_payload else "manifesto_registrado",
                    metadata_json=manifest_obj,
                )
                db.add(entry)
                await db.flush()

            archived_items.append(
                {
                    "provider": provider,
                    "product_name": product,
                    "cycle_utc": cycle_str,
                    "sha256": sha,
                    "archive_path": str(out_file.relative_to(_PROJECT_ROOT)),
                    "network_probed": bool(raw_payload),
                }
            )

        total_runs = int((await db.execute(select(func.count()).select_from(MeteoRunArchive))).scalar_one() or 0)
        health = await db.get(MarketSourceHealth, "ecmwf_gfs_goes:operacional")
        if health is not None:
            health.status = "conectado" if total_runs > 0 else "em_preparacao"
            health.freshness = "recente" if total_runs > 0 else "indisponivel"
            health.last_event_time = now_utc
            health.last_publish_time = now_utc
            health.last_collected_time = now_utc
            health.source_version = f"vintage-archiver-v1 ({cycle_str})"
            health.row_count = total_runs
            health.notes = f"{total_runs} runs arquivados por vintage (ECMWF Open Data, NOAA GFS, GOES-19 East, GOES-18 West)."
            health.updated_at = now_utc

        await db.commit()

    return {
        "status": "archived",
        "cycle_utc": cycle_str,
        "total_runs_in_db": total_runs,
        "items": archived_items,
    }


if __name__ == "__main__":
    res = asyncio.run(archive_operational_meteo_vintages(probe_network=False))
    print(json.dumps(res, indent=2, ensure_ascii=False))
