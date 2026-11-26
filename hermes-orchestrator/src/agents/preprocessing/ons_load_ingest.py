"""Idempotent staging importer for curated ONS hourly load (curva-carga) by subsystem."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy import Engine, func, inspect, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from ulid import ULID

from src.config import settings
from src.models.database import DataSourceFile, LoadObservation

DATASET_KEY = "ons:curva-carga"
TRANSFORM_VERSION = "ons-load-hourly-v1"
PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_RAW_DIR = PROJECT_ROOT / "data" / "raw" / "ons" / "carga"
DEFAULT_MANIFEST = PROJECT_ROOT / "data" / "metadata" / "ons_carga_manifest.json"

SUBSYSTEMS_ORDER = ["NE", "SE", "S", "N"]


def _validate_full_year(data: pd.DataFrame, filename: str) -> None:
    match = re.fullmatch(r"CURVA_CARGA_(\d{4})\.parquet", filename)
    if not match:
        raise ValueError(f"unexpected ONS source filename: {filename}")
    year = int(match.group(1))
    start = pd.Timestamp(year=year, month=1, day=1)
    end = start + pd.offsets.YearEnd(0) + pd.Timedelta(hours=23)
    actual = pd.DatetimeIndex(
        pd.to_datetime(data["din_instante"], errors="coerce").dropna().unique()
    ).sort_values()
    expected = pd.date_range(start, end, freq="h")
    # Allow partial year for current/incomplete year (data up to retrieval date)
    # Check that actual is a prefix of expected (no gaps in the middle)
    if not actual.equals(expected[:len(actual)]):
        raise ValueError(
            f"{filename} has gaps in hourly calendar; refusing partial source with holes"
        )


def build_hourly_load_payloads(
    data: pd.DataFrame,
    transform_version: str = TRANSFORM_VERSION,
) -> list[dict[str, Any]]:
    """Build hourly load records per subsystem with quality flags."""
    timestamps = pd.to_datetime(data["din_instante"], errors="coerce")
    if timestamps.isna().any():
        raise ValueError("invalid din_instante values in source file")
    if timestamps.dt.minute.ne(0).any() or timestamps.dt.second.ne(0).any():
        raise ValueError("source timestamps are not aligned to whole hours")
    if timestamps.empty:
        raise ValueError("source file has no timestamps")

    # Expected index: all hours in the year × all subsystems
    expected_index = pd.date_range(
        timestamps.min(), timestamps.max(), freq="h", name="source_timestamp"
    )

    # Parse load values
    load_values = pd.to_numeric(
        data["val_cargaenergiahomwmed"].astype("string").str.strip(), errors="coerce"
    )
    subsystems = data["id_subsistema"].astype("string").str.strip().str.upper()

    working = pd.DataFrame(
        {
            "source_timestamp": timestamps.to_numpy(),
            "value": load_values.to_numpy(),
            "subsystem": subsystems.to_numpy(),
        }
    )

    grouped = working.groupby(["source_timestamp", "subsystem"])["value"]
    component_counts = grouped.size().reindex(
        pd.MultiIndex.from_product(
            [expected_index, SUBSYSTEMS_ORDER], names=["source_timestamp", "subsystem"]
        ),
        fill_value=0,
    ).astype(int)

    missing_counts = grouped.apply(
        lambda items: int(items.isna().sum())
    ).reindex(
        pd.MultiIndex.from_product(
            [expected_index, SUBSYSTEMS_ORDER], names=["source_timestamp", "subsystem"]
        ),
        fill_value=0,
    ).astype(int)

    negative_counts = grouped.apply(
        lambda items: int(items.lt(0).fillna(False).sum())
    ).reindex(
        pd.MultiIndex.from_product(
            [expected_index, SUBSYSTEMS_ORDER], names=["source_timestamp", "subsystem"]
        ),
        fill_value=0,
    ).astype(int)

    # Sum values per (timestamp, subsystem)
    subsystem_load = grouped.sum().reindex(
        pd.MultiIndex.from_product(
            [expected_index, SUBSYSTEMS_ORDER], names=["source_timestamp", "subsystem"]
        )
    )

    result: list[dict[str, Any]] = []
    for timestamp in expected_index:
        for sub in SUBSYSTEMS_ORDER:
            component_count = int(component_counts.loc[timestamp, sub])
            missing_count = int(missing_counts.loc[timestamp, sub])
            negative_count = int(negative_counts.loc[timestamp, sub])

            flags: list[str] = []
            if component_count == 0:
                flags.append("no_observed_components")
            if missing_count:
                flags.append("incomplete_components")
            if negative_count:
                flags.append("negative_source_values")

            value = subsystem_load.loc[timestamp, sub] if (timestamp, sub) in subsystem_load.index else pd.NA
            incomplete = component_count == 0 or missing_count > 0 or negative_count > 0 or pd.isna(value)

            # voltage_level and consumer_class are not available in ONS curva-carga
            # These would require CEE/ANEEL data for segregation
            result.append(
                {
                    "source_timestamp": timestamp.to_pydatetime(),
                    "subsystem": sub,
                    "voltage_level": "AT",  # curva-carga is transmission-level (AT)
                    "consumer_class": "total",  # aggregate, no class breakdown in this source
                    "aggregation_level": "subsystem_hourly",
                    "transform_version": transform_version,
                    "value_mwmed": None if incomplete else float(value),
                    "source_component_count": component_count,
                    "missing_component_count": missing_count,
                    "negative_component_count": negative_count,
                    "quality_status": "incomplete" if incomplete else "complete",
                    "quality_flags": flags,
                }
            )
    return result


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def build_planned_file(
    path: Path,
    manifest_entry: dict[str, Any],
    transform_version: str = TRANSFORM_VERSION,
) -> dict[str, Any]:
    """Validate one immutable Parquet resource and prepare its DB payload."""
    if not path.is_file():
        raise FileNotFoundError(path)
    if path.name != manifest_entry.get("file"):
        raise ValueError(f"manifest/file name mismatch for {path.name}")
    size_bytes = path.stat().st_size
    if size_bytes != int(manifest_entry.get("bytes", -1)):
        raise ValueError(f"file size differs from manifest: {path.name}")
    digest = _sha256(path)
    if digest != manifest_entry.get("sha256"):
        raise ValueError(f"SHA-256 differs from manifest: {path.name}")

    data = pd.read_parquet(path)
    _validate_full_year(data, path.name)
    observations = build_hourly_load_payloads(data, transform_version)
    source_file = {
        "dataset_key": DATASET_KEY,
        "resource_id": manifest_entry.get("resource_id"),
        "source_filename": path.name,
        "source_url": manifest_entry["source_url"],
        "sha256": digest,
        "file_size_bytes": size_bytes,
        "source_row_count": len(data),
        "source_updated_at_raw": manifest_entry.get("source_updated_at_raw"),
        "retrieved_at": datetime.fromtimestamp(path.stat().st_mtime, timezone.utc),
        "source_time_basis": "America/Sao_Paulo UTC-3 (ONS din_instante)",
        "load_status": "validated",
        "metadata_json": {
            "license": "CC-BY",
            "source_timestamp_field": "din_instante",
            "load_field": "val_cargaenergiahomwmed",
            "load_unit": "MWmed",
            "timezone_status": "confirmed; source timestamps preserved in local Brasilia UTC-3 basis without conversion",
            "note": "ONS curva-carga provides subsystem-level aggregate load only. AT/MT/BT and consumer class (industrial/commercial/residential/event) require CEE/ANEEL data not present in this source.",
        },
    }
    return {"source_file": source_file, "observations": observations}


def build_import_plan(
    raw_dir: Path = DEFAULT_RAW_DIR,
    manifest_path: Path = DEFAULT_MANIFEST,
    transform_version: str = TRANSFORM_VERSION,
) -> list[dict[str, Any]]:
    """Validate all manifest files and build observation payloads without DB writes."""
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    entries = manifest.get("files")
    if not isinstance(entries, list) or not entries:
        raise ValueError("manifest has no source files")
    names = [item.get("file") for item in entries]
    if len(names) != len(set(names)):
        raise ValueError("manifest contains duplicate filenames")

    plan = [
        build_planned_file(raw_dir / item["file"], item, transform_version)
        for item in sorted(entries, key=lambda value: value["file"])
    ]
    return plan


def _existing_observation_count(
    session: Session, source_file_id: str, transform_version: str
) -> int:
    return int(
        session.scalar(
            select(func.count()).select_from(LoadObservation).where(
                LoadObservation.source_file_id == source_file_id,
                LoadObservation.transform_version == transform_version,
            )
        )
        or 0
    )


def load_planned_files(
    engine: Engine,
    planned_files: list[dict[str, Any]],
    dry_run: bool = True,
) -> dict[str, Any]:
    """Load source-file provenance and observations, safely rerunnable by hash."""
    inspector = inspect(engine)
    required_tables = {"data_source_files", "load_observations"}
    missing_tables = required_tables.difference(inspector.get_table_names())
    if missing_tables:
        raise RuntimeError(f"database schema is not migrated: {sorted(missing_tables)}")

    summary: dict[str, Any] = {
        "dry_run": dry_run,
        "files_seen": len(planned_files),
        "files_to_insert": 0,
        "files_inserted": 0,
        "files_skipped": 0,
        "observations_to_insert": 0,
        "observations_inserted": 0,
        "observations_skipped": 0,
        "incomplete_observations_to_insert": 0,
        "negative_source_components_to_insert": 0,
        "first_timestamp": None,
        "last_timestamp": None,
    }

    for planned in planned_files:
        source_values = planned["source_file"]
        observations = planned["observations"]
        transforms = {row["transform_version"] for row in observations}
        if len(transforms) != 1:
            raise ValueError("each source file must use exactly one transform version")
        transform_version = next(iter(transforms))
        expected_count = len(observations)

        with Session(engine) as session:
            with session.begin():
                existing = session.scalar(
                    select(DataSourceFile).where(
                        DataSourceFile.dataset_key == source_values["dataset_key"],
                        DataSourceFile.sha256 == source_values["sha256"],
                    )
                )
                existing_count = (
                    _existing_observation_count(session, existing.id, transform_version)
                    if existing is not None
                    else 0
                )
                if existing is not None and existing_count == expected_count:
                    if not dry_run and existing.load_status != "loaded":
                        existing.load_status = "loaded"
                    summary["files_skipped"] += 1
                    summary["observations_skipped"] += existing_count
                    continue
                if existing is not None and existing_count > 0:
                    raise ValueError(
                        f"partial or inconsistent source import for {source_values['source_filename']}: "
                        f"found {existing_count} rows, expected {expected_count}"
                    )

                summary["files_to_insert"] += 1
                summary["observations_to_insert"] += expected_count
                summary["incomplete_observations_to_insert"] += sum(
                    row["quality_status"] == "incomplete" for row in observations
                )
                summary["negative_source_components_to_insert"] += sum(
                    int(row["negative_component_count"]) for row in observations
                )
                timestamps = [row["source_timestamp"] for row in observations]
                if timestamps:
                    first, last = min(timestamps), max(timestamps)
                    summary["first_timestamp"] = (
                        min(summary["first_timestamp"], first)
                        if summary["first_timestamp"]
                        else first
                    )
                    summary["last_timestamp"] = (
                        max(summary["last_timestamp"], last)
                        if summary["last_timestamp"]
                        else last
                    )

                if dry_run:
                    continue

                if existing is None:
                    existing = DataSourceFile(id=str(ULID()), **source_values)
                    session.add(existing)
                    session.flush()
                else:
                    existing.load_status = "validated"
                    existing.source_row_count = source_values["source_row_count"]

                session.add_all(
                    [
                        LoadObservation(source_file_id=existing.id, **row)
                        for row in observations
                    ]
                )
                session.flush()
                existing.load_status = "loaded"
                summary["files_inserted"] += 1
                summary["observations_inserted"] += expected_count

    return summary


def _sync_database_url(database_url: str) -> str:
    url = make_url(database_url)
    if url.drivername == "sqlite+aiosqlite":
        return str(url.set(drivername="sqlite"))
    if url.drivername == "sqlite":
        return str(url)
    raise ValueError(
        "this backfill command currently supports the project's SQLite database only"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true", help="validate and preview; write nothing")
    mode.add_argument("--apply", action="store_true", help="commit the validated import")
    parser.add_argument("--raw-dir", type=Path, default=DEFAULT_RAW_DIR)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--database-url", default=settings.DATABASE_URL)
    args = parser.parse_args()

    plan = build_import_plan(args.raw_dir, args.manifest)
    engine = __import__("sqlalchemy").create_engine(_sync_database_url(args.database_url))
    try:
        result = load_planned_files(engine, plan, dry_run=args.dry_run)
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()