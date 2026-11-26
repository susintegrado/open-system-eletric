"""Create and populate hourly_net_ramp_snapshots materialized table (Plano Fase 2 v4.0 Sec. 3H)

Revision ID: fase2_003
Revises: fase2_002
Create Date: 2026-10-24
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = "fase2_003"
down_revision: Union[str, Sequence[str], None] = "fase2_002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "hourly_net_ramp_snapshots",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("subsystem", sa.String(length=20), nullable=False),
        sa.Column("source_timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("wind_mwmed", sa.Float(), nullable=True),
        sa.Column("solar_mwmed", sa.Float(), nullable=True),
        sa.Column("hydro_mwmed", sa.Float(), nullable=True),
        sa.Column("load_mwmed", sa.Float(), nullable=True),
        sa.Column("net_mwmed", sa.Float(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("subsystem", "source_timestamp", name="uq_hourly_net_ramp_subsys_ts"),
    )
    op.create_index(
        "ix_hourly_net_ramp_subsys_ts",
        "hourly_net_ramp_snapshots",
        ["subsystem", "source_timestamp"],
        unique=False,
    )

    # Materialize existing generation_observations + load_observations using the exact version-pinned formula
    bind = op.get_bind()
    bind.execute(
        sa.text(
            """
            WITH latest_gen_files AS (
                SELECT id AS source_file_id
                FROM (
                    SELECT id,
                           ROW_NUMBER() OVER (
                               PARTITION BY source_filename
                               ORDER BY retrieved_at DESC, id DESC
                           ) AS rn
                    FROM data_source_files
                    WHERE dataset_key = 'ons:geracao-usina-2'
                      AND load_status = 'loaded'
                )
                WHERE rn = 1
            ),
            latest_load_files AS (
                SELECT id AS source_file_id
                FROM (
                    SELECT id,
                           ROW_NUMBER() OVER (
                               PARTITION BY source_filename
                               ORDER BY retrieved_at DESC, id DESC
                           ) AS rn
                    FROM data_source_files
                    WHERE dataset_key = 'ons:curva-carga'
                      AND load_status = 'loaded'
                )
                WHERE rn = 1
            ),
            gen_pivoted AS (
                SELECT g.subsystem,
                       g.source_timestamp,
                       SUM(CASE WHEN g.technology = 'Eólica' THEN g.value_mwmed END) AS wind_mwmed,
                       SUM(CASE WHEN g.technology IN ('Solar fotovoltaica', 'Solar') THEN g.value_mwmed END) AS solar_mwmed,
                       SUM(CASE WHEN g.technology IN ('Hidrelétrica', 'Hidro') THEN g.value_mwmed END) AS hydro_mwmed
                FROM generation_observations g
                JOIN latest_gen_files lg ON g.source_file_id = lg.source_file_id
                WHERE g.technology IN ('Eólica', 'Solar fotovoltaica', 'Solar', 'Hidrelétrica', 'Hidro')
                  AND g.quality_status = 'complete'
                GROUP BY g.subsystem, g.source_timestamp
            ),
            load_agg AS (
                SELECT l.subsystem,
                       l.source_timestamp,
                       SUM(l.value_mwmed) AS load_mwmed
                FROM load_observations l
                JOIN latest_load_files ll ON l.source_file_id = ll.source_file_id
                WHERE l.voltage_level = 'AT'
                  AND l.consumer_class = 'total'
                  AND l.quality_status = 'complete'
                GROUP BY l.subsystem, l.source_timestamp
            ),
            all_keys AS (
                SELECT subsystem, source_timestamp FROM gen_pivoted
                UNION
                SELECT subsystem, source_timestamp FROM load_agg
            )
            INSERT INTO hourly_net_ramp_snapshots (
                subsystem,
                source_timestamp,
                wind_mwmed,
                solar_mwmed,
                hydro_mwmed,
                load_mwmed,
                net_mwmed,
                updated_at
            )
            SELECT k.subsystem,
                   k.source_timestamp,
                   gp.wind_mwmed,
                   gp.solar_mwmed,
                   gp.hydro_mwmed,
                   la.load_mwmed,
                   CASE
                       WHEN la.load_mwmed IS NOT NULL THEN
                           (COALESCE(gp.wind_mwmed, 0.0) + COALESCE(gp.solar_mwmed, 0.0) + COALESCE(gp.hydro_mwmed, 0.0)) - la.load_mwmed
                       ELSE NULL
                   END AS net_mwmed,
                   CURRENT_TIMESTAMP
            FROM all_keys k
            LEFT JOIN gen_pivoted gp
              ON gp.subsystem = k.subsystem AND gp.source_timestamp = k.source_timestamp
            LEFT JOIN load_agg la
              ON la.subsystem = k.subsystem AND la.source_timestamp = k.source_timestamp
            ORDER BY k.subsystem, k.source_timestamp
            """
        )
    )


def downgrade() -> None:
    op.drop_index("ix_hourly_net_ramp_subsys_ts", table_name="hourly_net_ramp_snapshots")
    op.drop_table("hourly_net_ramp_snapshots")
