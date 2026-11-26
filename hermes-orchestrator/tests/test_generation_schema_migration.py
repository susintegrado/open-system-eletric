import sqlite3
from pathlib import Path

from alembic import command
from alembic.config import Config
from src.config import settings


def test_fresh_alembic_upgrade_creates_research_storage_schema(tmp_path, monkeypatch):
    database = tmp_path / "generation-migration.db"
    database_url = f"sqlite+aiosqlite:///{database.as_posix()}"
    monkeypatch.setattr(settings, "DATABASE_URL", database_url)

    project_root = Path(__file__).resolve().parents[1]
    config = Config(str(project_root / "alembic.ini"))
    config.set_main_option("script_location", str(project_root / "alembic"))
    command.upgrade(config, "head")

    with sqlite3.connect(database) as connection:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        assert {"data_source_files", "generation_observations"} <= tables

        forecast_columns = {
            row[1]
            for row in connection.execute("PRAGMA table_info(forecasts)")
        }
        assert {"asset_id", "asset_type"} <= forecast_columns

        observation_indexes = {
            row[1]
            for row in connection.execute("PRAGMA index_list(generation_observations)")
        }
        assert "ix_generation_observations_lookup" in observation_indexes

        version = connection.execute("SELECT version_num FROM alembic_version").fetchone()
        assert version is not None
        assert len(version[0]) >= 8  # revisões podem ser descritivas (ex: m3_multi_targets) — não apenas 12-char
