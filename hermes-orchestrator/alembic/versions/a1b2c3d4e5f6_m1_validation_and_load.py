"""m1_validation_and_load

Adds validation_runs and load_observations (multi-source ecosystem expansion).

Revision ID: a1b2c3d4e5f6
Revises: abece251b86e
Create Date: 2026-10-13 21:50:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'a1b2c3d4e5f6'
down_revision: Union[str, None] = 'abece251b86e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # --- validation_runs: one row per contract execution -------------------
    op.create_table(
        'validation_runs',
        sa.Column('id', sa.String(length=26), nullable=False),
        sa.Column('dataset_key', sa.String(length=100), nullable=False),
        sa.Column('contract_version', sa.String(length=40), nullable=False),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('checks_json', sa.JSON(), nullable=False),
        sa.Column('passed', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(
        op.f('ix_validation_runs_dataset_key'), 'validation_runs', ['dataset_key'], unique=False
    )
    op.create_index(
        op.f('ix_validation_runs_dataset_time'), 'validation_runs', ['dataset_key', 'started_at'], unique=False
    )

    # --- load_observations: demand by voltage level and consumer class -----
    op.create_table(
        'load_observations',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column('source_file_id', sa.String(length=26), nullable=False),
        sa.Column('source_timestamp', sa.DateTime(), nullable=False),
        sa.Column('subsystem', sa.String(length=10), nullable=False),
        sa.Column('voltage_level', sa.String(length=10), nullable=False),
        sa.Column('consumer_class', sa.String(length=30), nullable=False),
        sa.Column('aggregation_level', sa.String(length=40), nullable=False),
        sa.Column('value_mwmed', sa.Float(), nullable=True),
        sa.Column('quality_status', sa.String(length=20), nullable=False),
        sa.Column('quality_flags', sa.JSON(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['source_file_id'], ['data_source_files.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint(
            'source_file_id', 'source_timestamp', 'subsystem', 'voltage_level',
            'consumer_class', 'aggregation_level', name='uq_load_observations_source_time_series'
        ),
        sa.CheckConstraint(
            "quality_status IN ('complete', 'incomplete')", name='ck_load_observations_quality_status'
        ),
    )
    op.create_index(
        op.f('ix_load_observations_lookup'), 'load_observations',
        ['subsystem', 'voltage_level', 'consumer_class', 'source_timestamp'], unique=False
    )
    op.create_index(
        op.f('ix_load_observations_source_file_id'), 'load_observations', ['source_file_id'], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f('ix_load_observations_source_file_id'), table_name='load_observations')
    op.drop_index(op.f('ix_load_observations_lookup'), table_name='load_observations')
    op.drop_table('load_observations')
    op.drop_index(op.f('ix_validation_runs_dataset_time'), table_name='validation_runs')
    op.drop_index(op.f('ix_validation_runs_dataset_key'), table_name='validation_runs')
    op.drop_table('validation_runs')
