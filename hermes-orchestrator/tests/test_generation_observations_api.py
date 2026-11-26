from datetime import datetime, timezone

import pytest
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from src.api.routers.observations import get_generation_observations
from src.models.database import Base, DataSourceFile, GenerationObservation


def source_file(file_id: str, digest: str, retrieved_at: datetime) -> DataSourceFile:
    return DataSourceFile(
        id=file_id,
        dataset_key="ons:geracao-usina-2",
        source_filename="GERACAO_USINA-2_2025_01.parquet",
        source_url=f"https://example.invalid/{file_id}.parquet",
        sha256=digest,
        file_size_bytes=100,
        source_row_count=200,
        retrieved_at=retrieved_at,
        source_time_basis="unconfirmed",
        load_status="loaded",
    )


def observation(
    source_file_id: str,
    timestamp: datetime,
    value: float | None,
    quality_status: str,
    missing: int = 0,
) -> GenerationObservation:
    return GenerationObservation(
        source_file_id=source_file_id,
        source_timestamp=timestamp,
        subsystem="NE",
        technology="Eólica",
        aggregation_level="subsystem_hourly",
        transform_version="ons-ne-wind-hourly-v1",
        value_mwmed=value,
        source_component_count=10,
        missing_component_count=missing,
        negative_component_count=0,
        quality_status=quality_status,
        quality_flags=["incomplete_components"] if missing else [],
    )


@pytest.mark.asyncio
async def test_generation_endpoint_serves_latest_real_version_and_quality_flags():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    sessions = async_sessionmaker(engine, expire_on_commit=False)

    async with sessions() as session:
        older = source_file("file-old", "a" * 64, datetime(2026, 1, 1, tzinfo=timezone.utc))
        latest = source_file("file-new", "b" * 64, datetime(2026, 2, 1, tzinfo=timezone.utc))
        session.add_all(
            [
                older,
                latest,
                observation("file-old", datetime(2025, 1, 1, 0), 90.0, "complete"),
                observation("file-old", datetime(2025, 1, 1, 1), 95.0, "complete"),
                observation("file-new", datetime(2025, 1, 1, 0), 100.0, "complete"),
                observation("file-new", datetime(2025, 1, 1, 1), None, "incomplete", missing=1),
            ]
        )
        await session.commit()

        result = await get_generation_observations(
            subsystem="NE",
            technology="Eólica",
            start=None,
            end=None,
            limit=100,
            offset=0,
            db=session,
        )

    await engine.dispose()

    assert result["page"]["total"] == 2
    assert [row["value_mwmed"] for row in result["data"]] == [100.0, None]
    assert result["data"][0]["source_filename"] == "GERACAO_USINA-2_2025_01.parquet"
    assert result["data"][1]["quality_status"] == "incomplete"
    assert result["quality"]["incomplete_observations"] == 1
    assert result["series"]["source_time_basis"] == "unconfirmed"


@pytest.mark.asyncio
async def test_generation_endpoint_rejects_timezone_assumptions_in_date_filters():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    sessions = async_sessionmaker(engine, expire_on_commit=False)

    async with sessions() as session:
        with pytest.raises(HTTPException) as error:
            await get_generation_observations(
                subsystem="NE",
                technology="Eólica",
                start="2025-01-01T00:00:00Z",
                end=None,
                limit=100,
                offset=0,
                db=session,
            )

    await engine.dispose()

    assert error.value.status_code == 422
    assert "fuso" in error.value.detail.lower()
