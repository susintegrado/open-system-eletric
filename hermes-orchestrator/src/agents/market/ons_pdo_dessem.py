"""Ingestion of public ONS PDO and DESSEM operating schedules."""
from __future__ import annotations

import csv
import hashlib
import io
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Iterable, List, Optional
from zoneinfo import ZoneInfo

import httpx
import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.database import MarketOperatorSchedule, MarketSourceHealth

logger = structlog.get_logger(__name__)

ONS_CKAN_PACKAGE_SHOW = "https://dados.ons.org.br/api/3/action/package_show?id={}"
ONS_PROGRAMACAO_URL = "https://dados.ons.org.br/dataset/programacao_diaria"
ONS_CMO_URL = "https://dados.ons.org.br/dataset/cmo-semi-horario"
ONS_TZ = ZoneInfo("America/Sao_Paulo")

_SUBSYSTEMS = {
    "SE": "SE", "SE/CO": "SE", "SE_CO": "SE", "SUDESTE": "SE",
    "S": "S", "SUL": "S", "NE": "NE", "NORDESTE": "NE",
    "N": "N", "NORTE": "N",
}


def _parse_datetime(value: Any) -> Optional[datetime]:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=ONS_TZ)


def _number(value: Any) -> Optional[float]:
    text = str(value or "").strip().replace(" ", "")
    if not text:
        return None
    if "," in text and "." not in text:
        text = text.replace(",", ".")
    try:
        return float(text)
    except ValueError:
        return None


def _integer(value: Any) -> Optional[int]:
    number = _number(value)
    return int(number) if number is not None else None


def _normalize_subsystem(row: Dict[str, Any]) -> Optional[str]:
    raw = (row.get("id_subsistema") or row.get("nom_subsistema") or "").strip().upper()
    return _SUBSYSTEMS.get(raw)


def _generation_type(value: Any) -> str:
    normalized = str(value or "").strip().upper()
    if "EOL" in normalized or "WIND" in normalized:
        return "WIND"
    if "SOLAR" in normalized or "FOTOVOL" in normalized:
        return "SOLAR"
    if "HIDR" in normalized or "HYDRO" in normalized:
        return "HYDRO"
    if "TERM" in normalized or "NUCLEAR" in normalized:
        return "THERMAL"
    return "OTHER"


def _csv_rows(raw_bytes: bytes) -> Iterable[Dict[str, Any]]:
    text = raw_bytes.decode("utf-8-sig", errors="replace")
    first_line = text.splitlines()[0] if text.splitlines() else ""
    delimiter = ";" if first_line.count(";") >= first_line.count(",") else ","
    return csv.DictReader(io.StringIO(text), delimiter=delimiter)


def _parse_programacao_diaria(
    raw_bytes: bytes,
    *,
    source_version: str,
    source_url: str,
    collected_time: datetime,
) -> List[Dict[str, Any]]:
    """Parse ONS Programação Diária rows (one scheduled plant value per patamar)."""
    sha = hashlib.sha256(raw_bytes).hexdigest()
    schedules: List[Dict[str, Any]] = []
    for row in _csv_rows(raw_bytes):
        subsystem = _normalize_subsystem(row)
        scheduled_mwmed = _number(row.get("val_geracaoprogramada"))
        if not subsystem or scheduled_mwmed is None:
            continue

        event_time = _parse_datetime(row.get("din_programacaodia") or row.get("din_instante"))
        period_number = _integer(row.get("num_patamar"))
        if event_time is None:
            continue
        if period_number is not None and not str(row.get("din_instante") or "").strip():
            event_time += timedelta(minutes=max(0, period_number - 1) * 30)

        asset_code = (row.get("cod_exibicaousina") or row.get("nom_usina") or "").strip()
        asset_name = (row.get("nom_usina") or "").strip() or None
        generation_type = _generation_type(row.get("tip_geracao"))
        schedules.append({
            "operator": "ONS",
            "schedule_type": "PDO",
            "subsystem": subsystem,
            "metric_code": "generation_programmed",
            "asset_code": asset_code or "UNKNOWN",
            "asset_name": asset_name,
            "asset_type": generation_type,
            "period_number": period_number,
            "value": scheduled_mwmed,
            "unit": "MWmed",
            "event_time": event_time,
            "publish_time": None,
            "collected_time": collected_time,
            "source_version": source_version,
            "source_name": "ONS Dados Abertos — Programação Diária",
            "source_url": source_url,
            "sha256": sha,
            "freshness": "recente",
            "metadata_json": {
                "generation_type_raw": row.get("tip_geracao"),
                "state": row.get("id_estado"),
                "operation_mode": row.get("nom_modalidadeoperacao"),
                "availability_mwmed": _number(row.get("val_disponibilidade")),
                "merit_order_mwmed": _number(row.get("val_ordemmerito")),
                "inflexibility_mwmed": _number(row.get("val_inflexibilidade")),
                "unit_commitment_mwmed": _number(row.get("val_uc")),
                "electric_reason_mwmed": _number(row.get("val_razaoeletrica")),
                "energy_security_mwmed": _number(row.get("val_geracaoenergetica")),
            },
        })
    return schedules


def _parse_dessem_cmo(
    raw_bytes: bytes,
    *,
    source_version: str,
    source_url: str,
    collected_time: datetime,
) -> List[Dict[str, Any]]:
    """Parse ONS CMO Semi-Horário values published from DESSEM."""
    sha = hashlib.sha256(raw_bytes).hexdigest()
    schedules: List[Dict[str, Any]] = []
    for row in _csv_rows(raw_bytes):
        subsystem = _normalize_subsystem(row)
        event_time = _parse_datetime(row.get("din_instante"))
        cmo = _number(row.get("val_cmo"))
        if not subsystem or event_time is None or cmo is None:
            continue
        schedules.append({
            "operator": "ONS",
            "schedule_type": "DESSEM",
            "subsystem": subsystem,
            "metric_code": "cmo",
            "asset_code": "SUBSYSTEM",
            "asset_name": None,
            "asset_type": None,
            "period_number": None,
            "value": cmo,
            "unit": "R$/MWh",
            "event_time": event_time,
            "publish_time": None,
            "collected_time": collected_time,
            "source_version": source_version,
            "source_name": "ONS Dados Abertos — CMO Semi-Horário (DESSEM)",
            "source_url": source_url,
            "sha256": sha,
            "freshness": "recente",
            "metadata_json": {},
        })
    return schedules


def _parse_dessem_balance(
    raw_bytes: bytes,
    *,
    source_version: str,
    source_url: str,
    collected_time: datetime,
) -> List[Dict[str, Any]]:
    """Parse subsystem demand and generation totals from the ONS DESSEM balance feed."""
    sha = hashlib.sha256(raw_bytes).hexdigest()
    metric_columns = {
        "load_programmed": ("val_demanda", "val_carga", "val_cargaprogramada"),
        "wind_programmed": ("val_geracaoeolica", "val_geracaoeolica_mwmed"),
        "solar_programmed": ("val_geracaosolar", "val_geracaofotovoltaica"),
        "hydro_programmed": ("val_geracaohidraulica", "val_geracaohidreletrica"),
        "thermal_programmed": ("val_geracaotermica", "val_geracaotermoeletrica"),
    }
    schedules: List[Dict[str, Any]] = []
    for row in _csv_rows(raw_bytes):
        subsystem = _normalize_subsystem(row)
        event_time = _parse_datetime(row.get("din_instante"))
        if not subsystem or event_time is None:
            continue
        for metric_code, aliases in metric_columns.items():
            value = next((_number(row.get(name)) for name in aliases if _number(row.get(name)) is not None), None)
            if value is None:
                continue
            schedules.append({
                "operator": "ONS",
                "schedule_type": "DESSEM_BALANCE",
                "subsystem": subsystem,
                "metric_code": metric_code,
                "asset_code": "SUBSYSTEM",
                "asset_name": None,
                "asset_type": metric_code.removesuffix("_programmed").upper(),
                "period_number": None,
                "value": value,
                "unit": "MWmed",
                "event_time": event_time,
                "publish_time": None,
                "collected_time": collected_time,
                "source_version": source_version,
                "source_name": "ONS Dados Abertos — Balanço de Energia DESSEM",
                "source_url": source_url,
                "sha256": sha,
                "freshness": "recente",
                "metadata_json": {},
            })
    return schedules


def _resource_sort_key(resource: Dict[str, Any]) -> tuple[str, str]:
    name = str(resource.get("name") or resource.get("url") or "")
    date_matches = re.findall(r"\d{4}[-_]\d{2}[-_]\d{2}|\d{4}[-_]\d{2}", name)
    sortable_date = date_matches[-1].replace("_", "-") if date_matches else ""
    return sortable_date, name


async def _latest_csv_resources(
    client: httpx.AsyncClient, package_id: str, limit: int
) -> List[Dict[str, Any]]:
    response = await client.get(ONS_CKAN_PACKAGE_SHOW.format(package_id))
    response.raise_for_status()
    payload = response.json()
    if not payload.get("success"):
        raise ValueError(f"ONS CKAN package lookup failed: {package_id}")
    resources = payload.get("result", {}).get("resources", [])
    csv_resources = [
        resource for resource in resources
        if str(resource.get("format") or "").upper() == "CSV"
        and resource.get("url")
        and "dicionario" not in str(resource.get("name") or "").lower()
    ]
    return sorted(csv_resources, key=_resource_sort_key, reverse=True)[:limit]


async def _upsert_health(
    db: AsyncSession,
    *,
    total_rows: int,
    last_event_time: Optional[datetime],
    latest_version: Optional[str],
    collected_time: datetime,
    error_notes: Optional[str] = None,
) -> None:
    source_key = "ons:programacao_dessem_pdo"
    status = "conectado" if total_rows else ("falha" if error_notes else "em_preparacao")
    freshness = "recente" if last_event_time and (collected_time - last_event_time).total_seconds() < 48 * 3600 else "atrasado"
    notes = error_notes or (
        f"{total_rows:,} séries de PDO e CMO do DESSEM ingeridas. PLD CCEE permanece na tabela market_prices."
        if total_rows else "Nenhum arquivo válido encontrado nos feeds públicos do ONS."
    )
    health = await db.get(MarketSourceHealth, source_key)
    values = {
        "display_name": "ONS — Programação Diária da Operação (PDO / CMO DESSEM)",
        "category": "programacao_operador",
        "provider_org": "ONS",
        "cadence_expected": "Diária; arquivos semi-horários",
        "requires_credentials": False,
        "credential_env_var": None,
        "credential_configured": True,
        "status": status,
        "freshness": freshness,
        "last_event_time": last_event_time,
        "last_publish_time": None,
        "last_collected_time": collected_time,
        "source_version": (latest_version[:100] if latest_version else "ons-pdo-dessem-v1"),
        "row_count": total_rows,
        "license": "Dados Abertos ONS (CC-BY)",
        "official_url": ONS_PROGRAMACAO_URL,
        "notes": notes,
        "updated_at": collected_time,
    }
    if health is None:
        db.add(MarketSourceHealth(source_key=source_key, **values))
    else:
        for name, value in values.items():
            setattr(health, name, value)


async def ingest_ons_pdo_dessem(
    db: AsyncSession,
    *,
    daily_files: int = 2,
    cmo_files: int = 2,
) -> Dict[str, Any]:
    """Fetch recent public ONS PDO and DESSEM CMO CSVs into MarketOperatorSchedule.

    CCEE hourly PLD remains ingested by the existing CCEE connector into
    MarketPrice; this connector does not claim to fetch a private CCEE DESSEM deck.
    """
    collected_time = datetime.now(timezone.utc)
    inserted = 0
    updated = 0
    imported_versions: List[str] = []
    errors: List[str] = []
    feeds = (
        ("programacao_diaria", daily_files, _parse_programacao_diaria),
        ("balanco_energia_dessem", cmo_files, _parse_dessem_balance),
        ("cmo-semi-horario", cmo_files, _parse_dessem_cmo),
    )
    headers = {"User-Agent": "Cockpit-SIN/1.0 (ONS Dados Abertos connector)"}

    async with httpx.AsyncClient(timeout=45.0, follow_redirects=True, headers=headers) as client:
        for package_id, resource_limit, parser in feeds:
            try:
                resources = await _latest_csv_resources(client, package_id, resource_limit)
            except Exception as exc:
                errors.append(f"{package_id}: {exc}")
                logger.warning("ons_pdo_package_lookup_failed", package_id=package_id, error=str(exc))
                continue

            for resource in resources:
                url = str(resource["url"])
                name = str(resource.get("name") or url.rsplit("/", 1)[-1])
                try:
                    response = await client.get(url)
                    response.raise_for_status()
                    if len(response.content) < 80:
                        continue
                    sha = hashlib.sha256(response.content).hexdigest()
                    version = f"ons:{package_id}:{name[:70]}:{sha[:12]}"
                    existing = int(
                        (
                            await db.execute(
                                select(func.count()).select_from(MarketOperatorSchedule).where(
                                    MarketOperatorSchedule.source_version == version
                                )
                            )
                        ).scalar_one()
                        or 0
                    )
                    if existing:
                        continue
                    rows = parser(
                        response.content,
                        source_version=version,
                        source_url=url,
                        collected_time=collected_time,
                    )
                    if not rows:
                        logger.warning("ons_pdo_file_no_rows", package_id=package_id, resource=name)
                        continue
                    existing_rows = (
                        await db.execute(
                            select(MarketOperatorSchedule).where(
                                MarketOperatorSchedule.schedule_type == rows[0]["schedule_type"]
                            )
                        )
                    ).scalars().all()

                    def natural_key(operator_row: Dict[str, Any]) -> tuple:
                        event_time = operator_row["event_time"]
                        if event_time.tzinfo is not None:
                            event_time = event_time.astimezone(ONS_TZ).replace(tzinfo=None)
                        return (
                            operator_row["operator"], operator_row["schedule_type"],
                            operator_row["subsystem"], operator_row["metric_code"],
                            operator_row["asset_code"], event_time.isoformat(),
                        )

                    existing_by_key = {natural_key(entity.__dict__): entity for entity in existing_rows}
                    new_rows: List[MarketOperatorSchedule] = []
                    for schedule_row in rows:
                        existing_row = existing_by_key.get(natural_key(schedule_row))
                        if existing_row is None:
                            new_rows.append(MarketOperatorSchedule(**schedule_row))
                            existing_by_key[natural_key(schedule_row)] = new_rows[-1]
                            inserted += 1
                            continue
                        for field, value in schedule_row.items():
                            setattr(existing_row, field, value)
                        updated += 1
                    for offset in range(0, len(new_rows), 1000):
                        db.add_all(new_rows[offset : offset + 1000])
                    await db.flush()
                    imported_versions.append(version)
                    await db.commit()
                except Exception as exc:
                    await db.rollback()
                    errors.append(f"{name}: {exc}")
                    logger.warning("ons_pdo_file_ingest_failed", package_id=package_id, resource=name, error=str(exc))

    total_rows = int((await db.execute(select(func.count()).select_from(MarketOperatorSchedule))).scalar_one() or 0)
    last_event_time = (
        await db.execute(select(func.max(MarketOperatorSchedule.event_time)))
    ).scalar_one_or_none()
    latest_version = imported_versions[-1] if imported_versions else (
        await db.execute(
            select(MarketOperatorSchedule.source_version)
            .order_by(MarketOperatorSchedule.collected_time.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    await _upsert_health(
        db,
        total_rows=total_rows,
        last_event_time=last_event_time,
        latest_version=latest_version,
        collected_time=collected_time,
        error_notes="; ".join(errors) if errors and not total_rows else None,
    )
    await db.commit()
    return {
        "source_key": "ons:programacao_dessem_pdo",
        "status": "conectado" if total_rows else ("falha" if errors else "em_preparacao"),
        "inserted": inserted,
        "updated": updated,
        "total_records": total_rows,
        "versions_imported": imported_versions,
        "errors": errors,
        "last_event_time": last_event_time.isoformat() if last_event_time else None,
    }
