from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func, case
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.deps import get_db_session
from src.models.database import GenerationObservation, DataSourceFile

router = APIRouter(tags=["observations"])

TECHNOLOGY_TRANSFORM_VERSION = {
    "Eólica": ("ons-wind-hourly-v1", "ons-ne-wind-hourly-v1"),
    "Solar fotovoltaica": ("ons-solar-hourly-v1",),
    "Hidrelétrica": ("ons-hydro-hourly-v1",),
}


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
            detail="O fuso horário de din_instante ainda não foi confirmado; informe horário sem fuso.",
        )
    return parsed


@router.get("/generation/observations")
async def get_generation_observations(
    subsystem: str = Query("NE", min_length=1, max_length=10),
    technology: str = Query("Eólica", min_length=1, max_length=30),
    start: Optional[str] = Query(None),
    end: Optional[str] = Query(None),
    limit: int = Query(20000, ge=1, le=20000),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db_session),
):
    """Serve the version-pinned observed ONS series, including explicit quality gaps."""
    start_time = _parse_source_datetime(start, "start")
    end_time = _parse_source_datetime(end, "end")
    if start_time and end_time and start_time > end_time:
        raise HTTPException(status_code=422, detail="start precisa ser anterior a end.")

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
            DataSourceFile.dataset_key == "ons:geracao-usina-2",
            DataSourceFile.load_status == "loaded",
        )
        .subquery()
    )

    # Para NE Eólica, caso haja tanto ons-ne-wind-hourly-v1 quanto ons-wind-hourly-v1,
    # verifica qual versão está presente para evitar duplicar horários.
    base_conditions = [
        latest_files.c.version_rank == 1,
        GenerationObservation.subsystem == subsystem,
        GenerationObservation.technology == technology,
        GenerationObservation.aggregation_level == "subsystem_hourly",
    ]
    joins = (
        GenerationObservation.__table__
        .join(DataSourceFile.__table__, GenerationObservation.source_file_id == DataSourceFile.id)
        .join(latest_files, DataSourceFile.id == latest_files.c.source_file_id)
    )

    versions_stmt = (
        select(GenerationObservation.transform_version)
        .select_from(joins)
        .where(*base_conditions)
        .distinct()
    )
    available_versions = [r[0] for r in (await db.execute(versions_stmt)).all()]
    preferred_versions = TECHNOLOGY_TRANSFORM_VERSION.get(technology, ())
    chosen_version = "ons-ne-wind-hourly-v1"
    for candidate in preferred_versions:
        if candidate in available_versions:
            chosen_version = candidate
            break
    else:
        if available_versions:
            chosen_version = available_versions[0]

    conditions = list(base_conditions)
    if available_versions:
        conditions.append(GenerationObservation.transform_version == chosen_version)
    if start_time:
        conditions.append(GenerationObservation.source_timestamp >= start_time)
    if end_time:
        conditions.append(GenerationObservation.source_timestamp <= end_time)

    count_stmt = select(func.count()).select_from(joins).where(*conditions)
    total = int((await db.execute(count_stmt)).scalar_one())

    summary_stmt = select(
        func.coalesce(
            func.sum(case((GenerationObservation.quality_status == "complete", 1), else_=0)),
            0,
        ).label("complete_count"),
        func.coalesce(
            func.sum(case((GenerationObservation.quality_status == "incomplete", 1), else_=0)),
            0,
        ).label("incomplete_count"),
        func.coalesce(func.sum(GenerationObservation.missing_component_count), 0).label(
            "missing_components"
        ),
        func.coalesce(func.sum(GenerationObservation.negative_component_count), 0).label(
            "negative_components"
        ),
        func.min(GenerationObservation.source_timestamp).label("first_timestamp"),
        func.max(GenerationObservation.source_timestamp).label("last_timestamp"),
    ).select_from(joins).where(*conditions)
    quality = (await db.execute(summary_stmt)).one()

    rows_stmt = (
        select(
            GenerationObservation,
            DataSourceFile.source_filename,
            DataSourceFile.source_time_basis,
        )
        .join(DataSourceFile, GenerationObservation.source_file_id == DataSourceFile.id)
        .join(latest_files, DataSourceFile.id == latest_files.c.source_file_id)
        .where(*conditions)
        .order_by(GenerationObservation.source_timestamp.asc())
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
            "technology": technology,
            "unit": "MWmed",
            "frequency": "1h",
            "aggregation_level": "subsystem_hourly",
            "transform_version": chosen_version,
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
