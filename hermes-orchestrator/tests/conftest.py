"""Pytest configuration and shared fixtures for Hermes Orchestrator tests."""
import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.pool import NullPool

from src.database import Base
from src.models.database import Job, AgentState, Forecast, RampEvent, Recommendation, GridBottleneck, DataSourceFile, GenerationObservation, MPCRecommendation
from src.config import settings


# Use SQLite for testing (faster than Postgres)
TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"


@pytest.fixture(scope="session")
def event_loop():
    """Create event loop for async tests."""
    import asyncio
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(scope="function")
async def test_engine():
    """Create test database engine."""
    engine = create_async_engine(TEST_DATABASE_URL, poolclass=NullPool, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture(scope="function")
async def db_session(test_engine) -> AsyncSession:
    """Create database session for tests."""
    async_session = async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)
    async with async_session() as session:
        yield session
        await session.rollback()


@pytest.fixture
def sample_forecast_data():
    """Sample forecast data for tests."""
    return {
        "timestamp_utc": "2026-01-15T10:00:00",
        "asset_id": "UHE_XINGO",
        "subsystem": "NE",
        "asset_type": "Hydro",
        "model": "LightGBM",
        "horizon": "1h",
        "p10_mw": 1000.0,
        "p50_mw": 1500.0,
        "p90_mw": 2000.0,
        "quantile_loss": 50.0,
    }


@pytest.fixture
def sample_ramp_event():
    """Sample ramp event for tests."""
    return {
        "event_id": "RAMP_20260115_001",
        "subsystem": "NE",
        "asset_id": "COMPLEXO_EOLICO_RIACHO_SECO",
        "start_time_utc": "2026-01-15T10:00:00",
        "end_time_utc": "2026-01-15T11:00:00",
        "ramp_mw": 500.0,
        "ramp_rate_mw_min": 8.33,
        "direction": "up",
        "severity": "moderate",
        "detected_by": "OpSDA",
        "status": "detected",
        "event_type": "wind_ramp",
    }


@pytest.fixture
def sample_job():
    """Sample job data."""
    return {
        "domain": "forecasting",
        "agent": "quantile_agent",
        "action": "run_quantile_inference",
        "payload": {"subsystem": "NE", "horizon": "1h"},
    }