"""Drop empty legacy_* tables after backtest_engine refactoring (Plano Fase 2 v4.0 Sec. 3F)

Revision ID: fase2_002
Revises: fase2_001
Create Date: 2026-10-24
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = "fase2_002"
down_revision: Union[str, Sequence[str], None] = "fase2_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing = set(inspector.get_table_names())

    for tbl in ("legacy_recommendations", "legacy_ramp_events", "legacy_forecasts"):
        if tbl in existing:
            op.drop_table(tbl)


def downgrade() -> None:
    op.create_table(
        "legacy_forecasts",
        sa.Column("id", sa.String(length=26), nullable=False),
        sa.Column("subsystem", sa.String(length=20), nullable=False),
        sa.Column("horizon", sa.String(length=10), nullable=False),
        sa.Column("model", sa.String(length=50), nullable=False),
        sa.Column("timestamp_utc", sa.DateTime(timezone=True), nullable=False),
        sa.Column("p10_mw", sa.Float(), nullable=False),
        sa.Column("p50_mw", sa.Float(), nullable=False),
        sa.Column("p90_mw", sa.Float(), nullable=False),
        sa.Column("quantile_loss", sa.Float(), nullable=True),
        sa.Column("metadata_json", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "legacy_ramp_events",
        sa.Column("id", sa.String(length=26), nullable=False),
        sa.Column("subsystem", sa.String(length=20), nullable=False),
        sa.Column("event_type", sa.String(length=20), nullable=False),
        sa.Column("severity", sa.String(length=20), nullable=False),
        sa.Column("start_time_utc", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_time_utc", sa.DateTime(timezone=True), nullable=False),
        sa.Column("delta_power_mw", sa.Float(), nullable=False),
        sa.Column("ramp_rate_mw_min", sa.Float(), nullable=False),
        sa.Column("primary_driver", sa.Text(), nullable=True),
        sa.Column("suggested_actions", sa.JSON(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "legacy_recommendations",
        sa.Column("id", sa.String(length=26), nullable=False),
        sa.Column("ramp_event_id", sa.String(length=26), nullable=False),
        sa.Column("asset_id", sa.String(length=50), nullable=False),
        sa.Column("asset_name", sa.String(length=100), nullable=False),
        sa.Column("asset_type", sa.String(length=20), nullable=False),
        sa.Column("action", sa.String(length=50), nullable=False),
        sa.Column("mw", sa.Float(), nullable=False),
        sa.Column("response_time_min", sa.Float(), nullable=False),
        sa.Column("cost_estimate", sa.Float(), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("executed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["ramp_event_id"], ["legacy_ramp_events.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
