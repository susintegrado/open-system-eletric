"""Load observations router — serves the curated ONS curva-carga series (Fase 4).

Mirrors the shape of /generation/observations so the cockpit can render load
with the same quality/provenance treatment. Reads from load_observations
(dataset ons:curva-carga, transform_version ons-load-hourly-v1, AT/total).
"""
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func, case
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.deps import get_db_session
from src.models.database import LoadObservation, DataSourceFile

router = APIRouter(tags=["observations"])


def _parse_source_datetime(value: Optional[str], parameter_name: str) -> Optional[datetime]:
    if value is None:
        return None
    normalized = value.strip().replace(" ", "T")
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError as error:
        raise HTTPException(
            status_code=422,
            detail=f"{parameter_name} deve ser uma data ISO-8601 sem fuso horário.",
        ) from error
    if parsed.tzinfo is not None:
        raise HTTPException(
            status_code=422,
            detail="Informe horário sem fuso (a base ONS usa America/Sao_Paulo sem offset).",
        )
    return parsed


@router.get("/load/observations")
async def get_load_observations(
    subsystem: str = Query("NE", min_length=1, max_length=10),
    start: Optional[str] = Query(None),
    end: Optional[str] = Query(None),
    limit: int = Query(20000, ge=1, le=20000),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db_session),
):
    """Serve the version-pinned observed ONS load series (AT, total class)."""
    start_time = _parse_source_datetime(start, "start")
    end_time = _parse_source_datetime(end, "end")
    if start_time and end_time and start_time > end_time:
        raise HTTPException(status_code=422, detail="start precisa ser anterior a end.")

    # Latest loaded file version per source_filename (same pattern as generation)
    latest_files = (
        select(
            DataSourceFile.id.label("source_file_id"),
            DataSourceFile.source_time_basis.label("source_time_basis"),
            func.row_number()
            .over(
                partition_by=DataSourceFile.source_filename,
                order_by=(DataSourceFile.retrieved_at.desc(), DataSourceFile.id.desc()),
            )
            .label("version_rank"),
        )
        .where(
            DataSourceFile.dataset_key == "ons:curva-carga",
            DataSourceFile.load_status == "loaded",
        )
        .subquery()
    )

    conditions = [
        latest_files.c.version_rank == 1,
        LoadObservation.subsystem == subsystem,
        LoadObservation.voltage_level == "AT",
        LoadObservation.consumer_class == "total",
        LoadObservation.aggregation_level == "subsystem_hourly",
    ]
    if start_time:
        conditions.append(LoadObservation.source_timestamp >= start_time)
    if end_time:
        conditions.append(LoadObservation.source_timestamp <= end_time)

    joins = (
        LoadObservation.__table__
        .join(DataSourceFile.__table__, LoadObservation.source_file_id == DataSourceFile.id)
        .join(latest_files, DataSourceFile.id == latest_files.c.source_file_id)
    )
    count_stmt = select(func.count()).select_from(joins).where(*conditions)
    total = int((await db.execute(count_stmt)).scalar_one())

    summary_stmt = select(
        func.coalesce(
            func.sum(case((LoadObservation.quality_status == "complete", 1), else_=0)),
            0,
        ).label("complete_count"),
        func.coalesce(
            func.sum(case((LoadObservation.quality_status == "incomplete", 1), else_=0)),
            0,
        ).label("incomplete_count"),
        func.coalesce(func.sum(LoadObservation.missing_component_count), 0).label(
            "missing_components"
        ),
        func.coalesce(func.sum(LoadObservation.negative_component_count), 0).label(
            "negative_components"
        ),
        func.min(LoadObservation.source_timestamp).label("first_timestamp"),
        func.max(LoadObservation.source_timestamp).label("last_timestamp"),
    ).select_from(joins).where(*conditions)
    quality = (await db.execute(summary_stmt)).one()

    rows_stmt = (
        select(
            LoadObservation,
            DataSourceFile.source_filename,
            DataSourceFile.source_time_basis,
        )
        .join(DataSourceFile, LoadObservation.source_file_id == DataSourceFile.id)
        .join(latest_files, DataSourceFile.id == latest_files.c.source_file_id)
        .where(*conditions)
        .order_by(LoadObservation.source_timestamp.asc())
        .limit(limit)
        .offset(offset)
    )
    rows = (await db.execute(rows_stmt)).all()
    time_bases = sorted({row[2] for row in rows})
    source_time_basis = (
        time_bases[0] if len(time_bases) == 1 else "mixed" if time_bases else "unconfirmed"
    )

    return {
        "data": [
            {
                "source_timestamp": observation.source_timestamp.isoformat(sep=" "),
                "value_mwmed": observation.value_mwmed,
                "quality_status": observation.quality_status,
                "quality_flags": observation.quality_flags,
                "source_component_count": observation.source_component_count,
                "missing_component_count": observation.missing_component_count,
                "negative_component_count": observation.negative_component_count,
                "source_filename": source_filename,
                "source_time_basis": source_time_basis,
            }
            for observation, source_filename, source_time_basis in rows
        ],
        "page": {
            "total": total,
            "limit": limit,
            "offset": offset,
            "has_more": offset + len(rows) < total,
        },
        "series": {
            "subsystem": subsystem,
            "unit": "MWmed",
            "frequency": "1h",
            "aggregation_level": "subsystem_hourly",
            "voltage_level": "AT",
            "consumer_class": "total",
            "transform_version": "ons-load-hourly-v1",
            "source_time_basis": source_time_basis,
        },
        "quality": {
            "complete_observations": int(quality.complete_count),
            "incomplete_observations": int(quality.incomplete_count),
            "missing_components": int(quality.missing_components),
            "negative_components": int(quality.negative_components),
            "first_timestamp": (
                quality.first_timestamp.isoformat(sep=" ")
                if quality.first_timestamp
                else None
            ),
            "last_timestamp": (
                quality.last_timestamp.isoformat(sep=" ")
                if quality.last_timestamp
                else None
            ),
        },
    }
