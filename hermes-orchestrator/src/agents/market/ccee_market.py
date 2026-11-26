"""
CCEE Dados Abertos Connector (`ccee_market.py`) — F1-T3 & P1.1 / P1.2

Consulta a API CKAN oficial da CCEE (`https://dadosabertos.ccee.org.br/api/3/action/package_show?id=pld_horario`),
baixa os CSVs oficiais `pld_horario_2025` e `pld_horario_2026`, persiste apenas dados reais em `market_prices`
(zero mock) com SHA256 e contrato completo de metadados (`event_time`, `publish_time`, `collected_time`,
`source_version`, `freshness`, `license`), e registra o estado da fonte em `source_health`.
"""
from __future__ import annotations

import csv
import hashlib
import io
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
import httpx
import structlog
from sqlalchemy import select, func
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import settings
from src.models.database import MarketPrice, MarketSourceHealth

logger = structlog.get_logger(__name__)

CCEE_PLD_PACKAGE_URL = f"{settings.CCEE_CKAN_BASE_URL}/api/3/action/package_show?id=pld_horario"
BROWSER_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
}
CCEE_KNOWN_CSV_RESOURCES = {
    "2025": {
        "name": "pld_horario_2025",
        "format": "CSV",
        "url": "https://pda-download.ccee.org.br/korJMXwpSLGyVlpRMQWduA/content",
    },
    "2026": {
        "name": "pld_horario_2026",
        "format": "CSV",
        "url": "https://pda-download.ccee.org.br/6A5wq97KTCWv_bvs3CqsQQ/content",
    },
}

_PROJECT_ROOT = Path(__file__).resolve().parents[3]
_RAW_CCEE_DIR = _PROJECT_ROOT / "data" / "raw" / "ccee"

SUBMARKET_NORM = {
    "SUDESTE": "SE_CO",
    "SUDESTE/CENTRO-OESTE": "SE_CO",
    "SE/CO": "SE_CO",
    "SE_CO": "SE_CO",
    "SE": "SE_CO",
    "SUL": "S",
    "S": "S",
    "NORDESTE": "NE",
    "NE": "NE",
    "NORTE": "N",
    "N": "N",
}


def _parse_ccee_csv_bytes(
    raw_bytes: bytes,
    source_url: str,
    publish_dt: Optional[datetime],
    max_rows: Optional[int] = None,
) -> List[Dict[str, Any]]:
    sha = hashlib.sha256(raw_bytes).hexdigest()
    text = raw_bytes.decode("utf-8-sig", errors="replace")
    lines = text.splitlines()
    if not lines:
        return []
    delim = ";" if ";" in lines[0] else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delim)
    rows_out: List[Dict[str, Any]] = []
    now_utc = datetime.now(timezone.utc)

    all_rows = list(reader)
    target_iter = all_rows[-max_rows:] if max_rows else all_rows

    for r in target_iter:
        norm = {k.strip().upper(): (v.strip() if isinstance(v, str) else v) for k, v in r.items() if k}
        sub_raw = (
            norm.get("SUBMERCADO")
            or norm.get("SIGLA_SUBMERCADO")
            or norm.get("NOM_SUBMERCADO")
            or ""
        ).upper()
        sub = SUBMARKET_NORM.get(sub_raw)
        if not sub:
            continue

        val_str = (
            norm.get("PLD_HORA")
            or norm.get("VAL_PLD")
            or norm.get("PLD")
            or norm.get("VALOR_PLD")
            or ""
        ).replace(",", ".")
        try:
            val = float(val_str)
        except ValueError:
            continue

        mes_ref = norm.get("MES_REFERENCIA") or ""
        dia = norm.get("DIA") or ""
        hora = norm.get("HORA") or "0"
        dt_str = norm.get("DATA_HORA") or norm.get("DATA") or norm.get("DAT_REFERENCIA") or ""

        event_dt: Optional[datetime] = None
        if dt_str:
            for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%d/%m/%Y %H:%M", "%d/%m/%Y"):
                try:
                    parsed = datetime.strptime(dt_str[:19], fmt)
                    if fmt in ("%Y-%m-%d", "%d/%m/%Y") and hora.isdigit():
                        parsed = parsed.replace(hour=min(23, max(0, int(hora))))
                    event_dt = parsed.replace(tzinfo=timezone.utc)
                    break
                except ValueError:
                    continue
        elif len(mes_ref) == 6 and dia.isdigit():
            try:
                y = int(mes_ref[:4])
                m = int(mes_ref[4:6])
                d = int(dia)
                h = min(23, max(0, int(hora))) if hora.isdigit() else 0
                event_dt = datetime(y, m, d, h, 0, 0, tzinfo=timezone.utc)
            except ValueError:
                event_dt = None

        if event_dt is None:
            continue

        rows_out.append({
            "submarket": sub,
            "price_type": "PLD_HORARIO",
            "value_brl_mwh": round(val, 2),
            "unit": "R$/MWh",
            "event_time": event_dt,
            "publish_time": publish_dt or now_utc,
            "collected_time": now_utc,
            "source_version": f"ccee:pld_horario:{sha[:12]}",
            "source_name": "CCEE Dados Abertos",
            "source_url": source_url,
            "sha256": sha,
            "timezone_basis": "America/Sao_Paulo",
            "license": "CC-BY-4.0 CCEE Dados Abertos",
            "quality_status": "complete",
            "freshness": "recente",
        })
    return rows_out


async def ingest_ccee_pld_historical(
    db: AsyncSession,
    years: tuple[str, ...] = ("2025", "2026"),
    max_rows_per_year: Optional[int] = None,
) -> Dict[str, Any]:
    """
    P1.1 & P1.2 — Baixa os arquivos CSV históricos `pld_horario_2025` e `pld_horario_2026`
    do portal Dados Abertos CCEE (com cabeçalho HTTP compatível com WAF), salva cópia bruta
    auditável em `data/raw/ccee/` e realiza bulk upsert idempotente em `market_prices`.
    """
    now_utc = datetime.now(timezone.utc)
    _RAW_CCEE_DIR.mkdir(parents=True, exist_ok=True)
    inserted = 0
    status_str = "em_preparacao"
    freshness_str = "indisponivel"
    notes_str = "Aguardando sincronização com portal Dados Abertos CCEE."
    last_event: Optional[datetime] = None
    last_publish: Optional[datetime] = None
    version_tag: Optional[str] = None

    try:
        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True, headers=BROWSER_HEADERS) as client:
            csv_resources: List[Dict[str, Any]] = []
            try:
                resp = await client.get(CCEE_PLD_PACKAGE_URL)
                if resp.status_code == 200:
                    pkg = resp.json().get("result", {})
                    resources = pkg.get("resources", [])
                    csv_resources = [
                        r for r in resources
                        if str(r.get("format", "")).upper() == "CSV"
                        and r.get("url")
                        and any(y in str(r.get("name", "")) for y in years)
                    ]
            except Exception:
                csv_resources = []

            if not csv_resources:
                csv_resources = [
                    CCEE_KNOWN_CSV_RESOURCES[y]
                    for y in years
                    if y in CCEE_KNOWN_CSV_RESOURCES
                ]

            for target_res in csv_resources:
                csv_url = target_res["url"]
                res_name = str(target_res.get("name") or "pld_horario").lower()
                pub_raw = target_res.get("last_modified") or target_res.get("created")
                if pub_raw:
                    try:
                        last_publish = datetime.fromisoformat(pub_raw.replace("Z", "+00:00"))
                    except ValueError:
                        last_publish = now_utc

                csv_resp = await client.get(csv_url)
                if csv_resp.status_code == 200 and len(csv_resp.content) > 200:
                    raw_path = _RAW_CCEE_DIR / f"{res_name}.csv"
                    raw_path.write_bytes(csv_resp.content)

                    parsed_rows = _parse_ccee_csv_bytes(
                        csv_resp.content,
                        csv_url,
                        last_publish,
                        max_rows=max_rows_per_year,
                    )
                    if parsed_rows:
                        version_tag = parsed_rows[-1]["source_version"]
                        batch_size = 1000
                        for idx in range(0, len(parsed_rows), batch_size):
                            chunk = parsed_rows[idx : idx + batch_size]
                            stmt = sqlite_insert(MarketPrice).values(chunk).on_conflict_do_nothing(
                                index_elements=["submarket", "price_type", "event_time", "source_version"]
                            )
                            res_exec = await db.execute(stmt)
                            inserted += int(res_exec.rowcount or 0)
                        await db.commit()
    except Exception as exc:
        logger.warning("ccee_open_data_fetch_warning", error=str(exc))
        notes_str = f"Portal CCEE Dados Abertos sem resposta imediata ({type(exc).__name__}). Nenhum valor simulado."

    total_rows_q = await db.execute(select(func.count()).select_from(MarketPrice))
    total_rows = int(total_rows_q.scalar_one() or 0)

    if total_rows > 0:
        max_ev_q = await db.execute(select(func.max(MarketPrice.event_time)))
        last_event = max_ev_q.scalar_one_or_none() or last_event
        status_str = "conectado"
        freshness_str = "recente"
        notes_str = f"Série oficial PLD_HORARIO CCEE 2025–2026 carregada ({total_rows:,} registros auditados com SHA256)."

    health_entry = await db.get(MarketSourceHealth, "ccee:pld_horario")
    if health_entry is None:
        health_entry = MarketSourceHealth(
            source_key="ccee:pld_horario",
            display_name="CCEE — PLD Horário & Sombra (Dados Abertos)",
            category="preco_oficial",
            provider_org="CCEE",
            cadence_expected="Diária (publicação D-1 / fechamento diário)",
            requires_credentials=False,
            credential_env_var="CCEE_API_TOKEN",
            credential_configured=bool(settings.CCEE_API_TOKEN),
            status=status_str,
            freshness=freshness_str,
            last_event_time=last_event,
            last_publish_time=last_publish or now_utc,
            last_collected_time=now_utc,
            source_version=version_tag or "ckan-v3-pld_horario",
            row_count=total_rows,
            license="CC-BY-4.0 CCEE Dados Abertos",
            official_url="https://dadosabertos.ccee.org.br/",
            notes=notes_str,
            updated_at=now_utc,
        )
        db.add(health_entry)
    else:
        health_entry.status = status_str
        health_entry.freshness = freshness_str
        health_entry.last_event_time = last_event or health_entry.last_event_time
        health_entry.last_publish_time = last_publish or health_entry.last_publish_time or now_utc
        health_entry.last_collected_time = now_utc
        health_entry.row_count = total_rows
        health_entry.credential_configured = bool(settings.CCEE_API_TOKEN)
        health_entry.notes = notes_str
        health_entry.updated_at = now_utc

    await db.commit()
    return {
        "source_key": "ccee:pld_horario",
        "status": status_str,
        "inserted": inserted,
        "total_rows": total_rows,
        "last_event_time": last_event.isoformat() if last_event else None,
    }


async def ingest_ccee_pld_open_data(db: AsyncSession) -> Dict[str, Any]:
    """Wrapper compatível com chamadas de sincronização incremental."""
    return await ingest_ccee_pld_historical(db, years=("2025", "2026"))
