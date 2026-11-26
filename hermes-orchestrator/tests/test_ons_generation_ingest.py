from datetime import datetime, timezone

import pandas as pd
import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from src.agents.preprocessing.ons_generation_ingest import (
    build_hourly_observation_payloads,
    load_planned_files,
)
from src.models.database import Base, DataSourceFile, GenerationObservation


def ons_rows():
    columns = [
        "din_instante",
        "id_subsistema",
        "nom_tipocombustivel",
        "cod_modalidadeoperacao",
        "id_ons",
        "ceg",
        "val_geracao",
    ]
    values = [
        ("2025-01-01 00:00:00", "NE", "Eólica", "TIPO I", "A", "-", "10"),
        ("2025-01-01 00:00:00", "NE", "Eólica", "Conjunto de Usinas", "B", "-", "-0.5"),
        (
            "2025-01-01 00:00:00",
            "NE",
            "Eólica",
            "Pequenas Usinas (Tipo III)",
            "C",
            "-",
            "900",
        ),
        ("2025-01-01 01:00:00", "NE", "Eólica", "TIPO I", "D", "-", ""),
        ("2025-01-01 01:00:00", "NE", "Eólica", "TIPO I", "E", "-", "3"),
        ("2025-01-01 02:00:00", "SE", "Eólica", "TIPO I", "F", "-", "8"),
    ]
    return pd.DataFrame(values, columns=columns)


def planned_file(observations):
    return {
        "source_file": {
            "dataset_key": "ons:geracao-usina-2",
            "resource_id": None,
            "source_filename": "GERACAO_USINA-2_2025_01.parquet",
            "source_url": "https://example.invalid/GERACAO_USINA-2_2025_01.parquet",
            "sha256": "a" * 64,
            "file_size_bytes": 1234,
            "source_row_count": 6,
            "source_updated_at_raw": None,
            "retrieved_at": datetime(2026, 10, 6, tzinfo=timezone.utc),
            "source_time_basis": "unconfirmed",
            "load_status": "validated",
            "metadata_json": {"license": "CC-BY"},
        },
        "observations": observations,
    }


def test_payloads_keep_quality_counts_and_never_assume_timezone():
    payloads = build_hourly_observation_payloads(ons_rows())

    # F1.2: ingestão agora é multi-subsistema (N/NE/S/SE) → 4 subsistemas × 3 horas = 12.
    assert len(payloads) == 12
    by_key = {
        (p["subsystem"], p["source_timestamp"]): p
        for p in payloads
    }

    # NE 00:00 — 2 componentes, 1 negativo → complete, sem timezone assumido.
    complete = by_key[("NE", datetime(2025, 1, 1, 0, 0))]
    assert complete["source_timestamp"].tzinfo is None
    assert complete["value_mwmed"] == 9.5
    assert complete["source_component_count"] == 2
    assert complete["negative_component_count"] == 1
    assert complete["quality_status"] == "complete"
    assert complete["quality_flags"] == ["negative_source_values"]

    # NE 01:00 — 2 componentes, 1 em branco → incomplete (não vira zero).
    incomplete = by_key[("NE", datetime(2025, 1, 1, 1, 0))]
    assert incomplete["value_mwmed"] is None
    assert incomplete["source_component_count"] == 2
    assert incomplete["missing_component_count"] == 1
    assert incomplete["quality_status"] == "incomplete"
    assert incomplete["quality_flags"] == ["incomplete_components"]

    # NE 02:00 — sem componentes observados → no_observed_components.
    no_components = by_key[("NE", datetime(2025, 1, 1, 2, 0))]
    assert no_components["value_mwmed"] is None
    assert no_components["source_component_count"] == 0
    assert no_components["quality_status"] == "incomplete"
    assert no_components["quality_flags"] == ["no_observed_components"]

    # SE 02:00 — única hora com dado em SE (TIPO I F=8) → complete com 1 componente.
    se_ok = by_key[("SE", datetime(2025, 1, 1, 2, 0))]
    assert se_ok["value_mwmed"] == 8.0
    assert se_ok["source_component_count"] == 1
    assert se_ok["quality_status"] == "complete"


def test_dry_run_is_read_only_and_apply_is_idempotent():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    payloads = build_hourly_observation_payloads(ons_rows())
    batch = planned_file(payloads)

    # F1.2: 12 observações (4 subsistemas × 3 horas).
    preview = load_planned_files(engine, [batch], dry_run=True)
    assert preview["dry_run"] is True
    assert preview["files_to_insert"] == 1
    assert preview["observations_to_insert"] == 12
    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(DataSourceFile)) == 0
        assert session.scalar(select(func.count()).select_from(GenerationObservation)) == 0

    loaded = load_planned_files(engine, [batch], dry_run=False)
    assert loaded["files_inserted"] == 1
    assert loaded["observations_inserted"] == 12

    repeated = load_planned_files(engine, [batch], dry_run=False)
    assert repeated["files_skipped"] == 1
    assert repeated["observations_skipped"] == 12
    with Session(engine) as session:
        assert session.scalar(select(func.count()).select_from(DataSourceFile)) == 1
        assert session.scalar(select(func.count()).select_from(GenerationObservation)) == 12


def test_partial_existing_import_is_rejected_instead_of_silently_skipped():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    payloads = build_hourly_observation_payloads(ons_rows())
    batch = planned_file(payloads)
    load_planned_files(engine, [batch], dry_run=False)

    with Session(engine) as session:
        last_observation = session.scalar(
            select(GenerationObservation).order_by(GenerationObservation.id.desc())
        )
        assert last_observation is not None
        session.delete(last_observation)
        session.commit()

    with pytest.raises(ValueError, match="partial or inconsistent"):
        load_planned_files(engine, [batch], dry_run=True)
