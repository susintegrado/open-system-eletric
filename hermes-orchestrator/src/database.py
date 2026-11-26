"""
Hermes Orchestrator - Database Engine & Session
"""
from contextlib import asynccontextmanager
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from src.config import settings
from src.models.database import Base


# Keep this list additive: it is applied only to tables that already exist in a
# SQLite database, before SQLAlchemy creates any newly declared tables.
_SQLITE_ADDITIVE_COLUMNS: dict[str, dict[str, str]] = {
    "curtailment_events": {
        "reason_code_raw": "VARCHAR(10)",
        "limited_mwmed": "FLOAT",
        "event_duration_minutes": "INTEGER",
        "restriction_origin": "VARCHAR(20)",
        "restriction_description": "TEXT",
        "connection_point": "VARCHAR(120)",
        "compensation_regime": "VARCHAR(40)",
        "eligibility_status": "VARCHAR(30)",
        "eligibility_notes": "TEXT",
        "non_reimbursable_mwh": "FLOAT",
        "reimbursable_mwh": "FLOAT",
        "access_restriction": "BOOLEAN",
        "technical_noncompliance": "BOOLEAN",
    },
    "market_prices": {
        "quantiles_json": "JSON",
    },
    "meteo_runs": {
        "previous_cycle_utc": "VARCHAR(30)",
        "ensemble_member_count": "INTEGER",
    },
    "market_hydrology": {
        "forecast_ear_pct": "FLOAT",
        "forecast_ena_mwmed": "FLOAT",
        "forecast_ena_pct_mlt": "FLOAT",
        "forecast_source_version": "VARCHAR(100)",
    },
    "market_portfolio_contracts": {
        "hourly_profile_json": "JSON",
    },
    "market_decision_journal": {
        "snapshot_json": "JSON",
        "sha256_snapshot": "VARCHAR(64)",
    },
}


def _apply_additive_sqlite_migrations(conn) -> None:
    """Add nullable columns to existing SQLite tables without replacing data."""
    if conn.dialect.name != "sqlite":
        return

    existing_tables = {
        row[0]
        for row in conn.exec_driver_sql(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        ).fetchall()
    }
    for table_name, columns in _SQLITE_ADDITIVE_COLUMNS.items():
        if table_name not in existing_tables:
            continue
        existing_columns = {
            row[1]
            for row in conn.exec_driver_sql(
                f"PRAGMA table_info(\"{table_name}\")"
            ).fetchall()
        }
        for column_name, column_type in columns.items():
            if column_name in existing_columns:
                continue
            conn.exec_driver_sql(
                f'ALTER TABLE "{table_name}" ADD COLUMN "{column_name}" {column_type}'
            )


_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def get_engine() -> AsyncEngine:
    global _engine
    if _engine is None:
        _engine = create_async_engine(
            settings.DATABASE_URL,
            echo=settings.LOG_LEVEL == "DEBUG",
            poolclass=NullPool,
        )
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(
            get_engine(), class_=AsyncSession, expire_on_commit=False
        )
    return _session_factory


@asynccontextmanager
async def get_session() -> AsyncSession:
    """Get a database session with automatic commit/rollback."""
    async with get_session_factory()() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def init_db() -> None:
    """Initialize database tables."""
    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(_apply_additive_sqlite_migrations)
        await conn.run_sync(Base.metadata.create_all)


async def close_db() -> None:
    """Close database connections."""
    global _engine, _session_factory
    if _engine:
        await _engine.dispose()
        _engine = None
        _session_factory = None
