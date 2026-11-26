"""Add NZB (NetZero Brasil) platform tables

Revision ID: nzb_001
Revises: m4_validation_config
Create Date: 2026-10-23 22:09:34.192482

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'nzb_001'
down_revision: Union[str, None] = 'm4_validation_config'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ### NZB tables ###

    # nzb_scenarios
    op.create_table('nzb_scenarios',
        sa.Column('id', sa.String(length=26), nullable=False),
        sa.Column('scenario_id', sa.String(length=40), nullable=False),
        sa.Column('scenario_name', sa.String(length=255), nullable=False),
        sa.Column('n_rows', sa.Integer(), nullable=False),
        sa.Column('imported_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('source_file_id', sa.String(length=26), nullable=False),
        sa.Column('stored_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('status', sa.String(length=20), nullable=False, server_default='staged'),
        sa.Column('metadata_json', sa.JSON(), nullable=False, server_default='{}'),
        sa.ForeignKeyConstraint(['source_file_id'], ['data_source_files.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('scenario_id', name='uq_nzb_scenarios_scenario_id')
    )
    op.create_index('ix_nzb_scenarios_status', 'nzb_scenarios', ['status'], unique=False)

    # nzb_scenario_selections
    op.create_table('nzb_scenario_selections',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('scenario_id', sa.String(length=40), nullable=False),
        sa.Column('parameter_id', sa.String(length=10), nullable=False),
        sa.Column('option_code', sa.String(length=40), nullable=True),
        sa.Column('option_value', sa.JSON(), nullable=True),
        sa.ForeignKeyConstraint(['scenario_id'], ['nzb_scenarios.scenario_id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('scenario_id', 'parameter_id', name='uq_nzb_scenario_selections_scenario_param')
    )
    op.create_index('ix_nzb_scenario_selections_param', 'nzb_scenario_selections', ['parameter_id'], unique=False)

    # nzb_overview
    op.create_table('nzb_overview',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('scenario_id', sa.String(length=40), nullable=False),
        sa.Column('territory', sa.String(length=5), nullable=False),
        sa.Column('year', sa.Integer(), nullable=False),
        sa.Column('accumulated_emissions_h', sa.Double(), nullable=True),
        sa.Column('gdp_growth', sa.Double(), nullable=True),
        sa.Column('energy_cost_ratio', sa.Double(), nullable=True),
        sa.Column('income_per_job', sa.Double(), nullable=True),
        sa.Column('employed_pop', sa.Double(), nullable=True),
        sa.Column('land_use_json', sa.JSON(), nullable=False, server_default='{}'),
        sa.Column('metadata_json', sa.JSON(), nullable=False, server_default='{}'),
        sa.ForeignKeyConstraint(['scenario_id'], ['nzb_scenarios.scenario_id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('scenario_id', 'territory', name='uq_nzb_overview_scenario_territory')
    )
    op.create_index('ix_nzb_overview_year', 'nzb_overview', ['year'], unique=False)

    # nzb_capacity_series
    op.create_table('nzb_capacity_series',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('scenario_id', sa.String(length=40), nullable=False),
        sa.Column('subsystem', sa.String(length=10), nullable=False),
        sa.Column('technology', sa.String(length=30), nullable=False),
        sa.Column('year', sa.Integer(), nullable=False),
        sa.Column('installed_capacity_mw', sa.Double(), nullable=True),
        sa.Column('generation_mwh', sa.Double(), nullable=True),
        sa.Column('capacity_additions_mw', sa.Double(), nullable=True),
        sa.ForeignKeyConstraint(['scenario_id'], ['nzb_scenarios.scenario_id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('scenario_id', 'subsystem', 'technology', 'year', name='uq_nzb_capacity_series_scenario_tech_year')
    )
    op.create_index('ix_nzb_capacity_series_scenario_tech', 'nzb_capacity_series', ['scenario_id', 'technology'], unique=False)

    # nzb_net_ramp
    op.create_table('nzb_net_ramp',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('scenario_id', sa.String(length=40), nullable=False),
        sa.Column('subsystem', sa.String(length=10), nullable=False),
        sa.Column('horizon_year', sa.Integer(), nullable=False),
        sa.Column('hour_of_day', sa.Integer(), nullable=False),
        sa.Column('g_solar_mw', sa.Double(), nullable=True),
        sa.Column('g_wind_mw', sa.Double(), nullable=True),
        sa.Column('carga_mw', sa.Double(), nullable=True),
        sa.Column('net_ramp_mw', sa.Double(), nullable=True),
        sa.Column('metadata_json', sa.JSON(), nullable=False, server_default='{}'),
        sa.ForeignKeyConstraint(['scenario_id'], ['nzb_scenarios.scenario_id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('scenario_id', 'subsystem', 'horizon_year', 'hour_of_day', name='uq_nzb_net_ramp_scenario_hour')
    )

    # nzb_crosswalk_zone
    op.create_table('nzb_crosswalk_zone',
        sa.Column('nzb_zone_admin', sa.String(length=30), nullable=False),
        sa.Column('nzb_basin', sa.String(length=40), nullable=True),
        sa.Column('sin_subsystem', sa.String(length=10), nullable=False),
        sa.Column('uf', sa.String(length=5), nullable=True),
        sa.Column('mac_from_sin', sa.Boolean(), nullable=False, server_default='0'),
        sa.PrimaryKeyConstraint('nzb_zone_admin')
    )
    op.create_index('ix_nzb_crosswalk_sin', 'nzb_crosswalk_zone', ['sin_subsystem'], unique=False)
    op.create_index('ix_nzb_crosswalk_uf', 'nzb_crosswalk_zone', ['uf'], unique=False)

    # ### end NZB tables ###


def downgrade() -> None:
    # ### NZB tables downgrade (reverse order) ###

    op.drop_index('ix_nzb_crosswalk_uf', table_name='nzb_crosswalk_zone')
    op.drop_index('ix_nzb_crosswalk_sin', table_name='nzb_crosswalk_zone')
    op.drop_table('nzb_crosswalk_zone')

    op.drop_table('nzb_net_ramp')

    op.drop_index('ix_nzb_capacity_series_scenario_tech', table_name='nzb_capacity_series')
    op.drop_table('nzb_capacity_series')

    op.drop_index('ix_nzb_overview_year', table_name='nzb_overview')
    op.drop_table('nzb_overview')

    op.drop_index('ix_nzb_scenario_selections_param', table_name='nzb_scenario_selections')
    op.drop_table('nzb_scenario_selections')

    op.drop_index('ix_nzb_scenarios_status', table_name='nzb_scenarios')
    op.drop_table('nzb_scenarios')

    # ### end NZB tables downgrade ###
