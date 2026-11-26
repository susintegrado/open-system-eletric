"""Add provenance and curated generation-observation tables.

Revision ID: 6f1c2e8a4b90
Revises: 330affd739b9
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "6f1c2e8a4b90"
down_revision: Union[str, None] = "330affd739b9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Older databases may already have these ORM columns without Alembic tracking.
    inspector = sa.inspect(op.get_bind())
    forecast_columns = {column["name"] for column in inspector.get_columns("forecasts")}
    if "asset_id" not in forecast_columns:
        op.add_column(
            "forecasts",
            sa.Column("asset_id", sa.String(length=50), nullable=False, server_default="unknown"),
        )
    if "asset_type" not in forecast_columns:
        op.add_column(
            "forecasts",
            sa.Column("asset_type", sa.String(length=20), nullable=False, server_default="unknown"),
        )

    forecast_indexes = {index["name"] for index in inspector.get_indexes("forecasts")}
    if op.f("ix_forecasts_asset_id") not in forecast_indexes:
        op.create_index(
            op.f("ix_forecasts_asset_id"), "forecasts", ["asset_id"], unique=False
        )
    if "ix_forecasts_asset_time" not in forecast_indexes:
        op.create_index(
            "ix_forecasts_asset_time", "forecasts", ["asset_id", "timestamp_utc"], unique=False
        )

    op.create_table(
        "data_source_files",
        sa.Column("id", sa.String(length=26), nullable=False),
        sa.Column("dataset_key", sa.String(length=100), nullable=False),
        sa.Column("resource_id", sa.String(length=100), nullable=True),
        sa.Column("source_filename", sa.String(length=255), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("file_size_bytes", sa.Integer(), nullable=False),
        sa.Column("source_row_count", sa.Integer(), nullable=True),
        sa.Column("source_updated_at_raw", sa.String(length=40), nullable=True),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source_time_basis", sa.String(length=40), nullable=False),
        sa.Column("load_status", sa.String(length=20), nullable=False),
        sa.Column("metadata_json", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "file_size_bytes >= 0", name="ck_data_source_files_size_nonnegative"
        ),
        sa.CheckConstraint(
            "source_row_count IS NULL OR source_row_count >= 0",
            name="ck_data_source_files_rows_nonnegative",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "dataset_key", "sha256", name="uq_data_source_files_dataset_sha256"
        ),
    )
    op.create_index(
        "ix_data_source_files_dataset_status",
        "data_source_files",
        ["dataset_key", "load_status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_data_source_files_load_status"),
        "data_source_files",
        ["load_status"],
        unique=False,
    )

    op.create_table(
        "generation_observations",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("source_file_id", sa.String(length=26), nullable=False),
        sa.Column("source_timestamp", sa.DateTime(timezone=False), nullable=False),
        sa.Column("subsystem", sa.String(length=10), nullable=False),
        sa.Column("technology", sa.String(length=30), nullable=False),
        sa.Column("aggregation_level", sa.String(length=40), nullable=False),
        sa.Column("transform_version", sa.String(length=40), nullable=False),
        sa.Column("value_mwmed", sa.Float(), nullable=True),
        sa.Column("source_component_count", sa.Integer(), nullable=False),
        sa.Column("missing_component_count", sa.Integer(), nullable=False),
        sa.Column("negative_component_count", sa.Integer(), nullable=False),
        sa.Column("quality_status", sa.String(length=20), nullable=False),
        sa.Column("quality_flags", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "source_component_count >= 0",
            name="ck_generation_observations_source_components_nonnegative",
        ),
        sa.CheckConstraint(
            "missing_component_count >= 0 AND missing_component_count <= source_component_count",
            name="ck_generation_observations_missing_components_valid",
        ),
        sa.CheckConstraint(
            "negative_component_count >= 0 AND negative_component_count <= source_component_count",
            name="ck_generation_observations_negative_components_valid",
        ),
        sa.CheckConstraint(
            "quality_status IN ('complete', 'incomplete')",
            name="ck_generation_observations_quality_status",
        ),
        sa.ForeignKeyConstraint(
            ["source_file_id"], ["data_source_files.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "source_file_id",
            "source_timestamp",
            "subsystem",
            "technology",
            "aggregation_level",
            "transform_version",
            name="uq_generation_observations_source_time_series_version",
        ),
    )
    op.create_index(
        "ix_generation_observations_lookup",
        "generation_observations",
        ["subsystem", "technology", "source_timestamp"],
        unique=False,
    )
    op.create_index(
        "ix_generation_observations_source_time",
        "generation_observations",
        ["source_file_id", "source_timestamp"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_generation_observations_source_time", table_name="generation_observations")
    op.drop_index("ix_generation_observations_lookup", table_name="generation_observations")
    op.drop_table("generation_observations")
    op.drop_index(op.f("ix_data_source_files_load_status"), table_name="data_source_files")
    op.drop_index("ix_data_source_files_dataset_status", table_name="data_source_files")
    op.drop_table("data_source_files")
    # Retain forecast asset columns: they are a compatibility repair and may have
    # existed before Alembic began tracking an application's database.
