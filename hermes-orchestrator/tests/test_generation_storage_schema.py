from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.models.database import Base, DataSourceFile, GenerationObservation


def source_file(file_id: str, sha: str) -> DataSourceFile:
    return DataSourceFile(
        id=file_id,
        dataset_key="ons:geracao-usina-2",
        source_filename="GERACAO_USINA-2_2025_01.parquet",
        source_url="https://example.invalid/GERACAO_USINA-2_2025_01.parquet",
        sha256=sha,
        file_size_bytes=1234,
        retrieved_at=datetime(2026, 10, 6, tzinfo=timezone.utc),
        source_time_basis="unconfirmed",
        load_status="validated",
    )


def observation(source_id: str, value: float | None, status: str) -> GenerationObservation:
    return GenerationObservation(
        source_file_id=source_id,
        source_timestamp=datetime(2025, 1, 1, 0, 0),
        subsystem="NE",
        technology="Eólica",
        aggregation_level="subsystem_hourly",
        transform_version="ons_ne_wind_aggregate_v1",
        value_mwmed=value,
        source_component_count=10,
        missing_component_count=1 if value is None else 0,
        negative_component_count=0,
        quality_status=status,
        quality_flags=["incomplete_components"] if value is None else [],
    )


def test_source_time_is_naive_and_incomplete_values_are_nullable():
    assert GenerationObservation.__table__.c.source_timestamp.type.timezone is False
    assert GenerationObservation.__table__.c.value_mwmed.nullable is True

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(source_file("file-v1", "a" * 64))
        session.add(observation("file-v1", None, "incomplete"))
        session.commit()

        stored = session.scalar(select(GenerationObservation))
        assert stored is not None
        assert stored.value_mwmed is None
        assert stored.quality_status == "incomplete"
        assert stored.quality_flags == ["incomplete_components"]


def test_unique_source_key_is_idempotent_but_new_source_revision_is_preserved():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add_all(
            [
                source_file("file-v1", "a" * 64),
                source_file("file-v2", "b" * 64),
            ]
        )
        session.add_all(
            [
                observation("file-v1", 100.0, "complete"),
                observation("file-v2", 101.0, "complete"),
            ]
        )
        session.commit()

        assert session.scalar(select(GenerationObservation).where(
            GenerationObservation.source_file_id == "file-v1"
        )).value_mwmed == 100.0
        assert session.scalar(select(GenerationObservation).where(
            GenerationObservation.source_file_id == "file-v2"
        )).value_mwmed == 101.0

        session.add(observation("file-v1", 100.0, "complete"))
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()


def test_same_dataset_file_hash_cannot_be_registered_twice():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add_all(
            [
                source_file("file-v1", "a" * 64),
                source_file("file-v2", "a" * 64),
            ]
        )
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()
