"""Add SIN 7-zone topology, interties, and 15 hydro basin zones (Fase 2 Sprint 1)

Revision ID: fase2_001
Revises: nzb_001
Create Date: 2026-10-24 18:45:00.000000

Evidence anchors:
- E003: Manual de Arquitetura Metodológica v1.03 (p. 5) & Mass Report Table 39 (p. 125) — 16 bacias (inclui Paraguaçu)
- E004: Mass Report v1.0 (NZB-MASS-DOC-2026-09, p. 22 & Table 67 p. 275) — 15 bacias hidrográficas implementadas no MACRO
- E005: MacroEnergy.jl / Mass Report Tables 45-47 (pp. 142-146) — 7 zonas SIN (N, NE, SE, S, ITA, BM, IMP) e 8 troncos equivalentes
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "fase2_001"
down_revision: Union[str, None] = "nzb_001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


SIN_ZONES_SEED = [
    {
        "id": "N",
        "name": "Norte",
        "zone_type": "SUBSYSTEM",
        "inertia_constant_h": 4.2,
        "max_export_mw": 100000.0,
        "max_import_mw": 100000.0,
    },
    {
        "id": "NE",
        "name": "Nordeste",
        "zone_type": "SUBSYSTEM",
        "inertia_constant_h": 3.6,
        "max_export_mw": 16000.0,  # ExpNE = FNEN (6.089) + FNESE (9.911)
        "max_import_mw": 16000.0,
    },
    {
        "id": "SE",
        "name": "Sudeste/Centro-Oeste",
        "zone_type": "SUBSYSTEM",
        "inertia_constant_h": 5.2,
        "max_export_mw": 30468.0,  # FNESE (9.911) + FNS (9.107) + RSUL (11.450)
        "max_import_mw": 45018.0,  # FNESE (9.911) + FNS (9.107) + FSUL (8.000) + FITSE (10.000) + FBMSE (8.000)
    },
    {
        "id": "S",
        "name": "Sul",
        "zone_type": "SUBSYSTEM",
        "inertia_constant_h": 4.6,
        "max_export_mw": 8000.0,   # FSUL (8.000 MW unidirecional S->SE)
        "max_import_mw": 11450.0,  # RSUL (11.450 MW unidirecional SE->S)
    },
    {
        "id": "IMP",
        "name": "Imperatriz (Nó Virtual MA)",
        "zone_type": "INTERCONNECTION_HUB",
        "inertia_constant_h": 0.0,
        "max_export_mw": 115196.0,
        "max_import_mw": 115196.0,
    },
    {
        "id": "ITA",
        "name": "Itaipu (Complexo Gerador 14 GW)",
        "zone_type": "GENERATION_HUB",
        "inertia_constant_h": 6.0,
        "max_export_mw": 10000.0,  # FITSE (Table 47 p. 146)
        "max_import_mw": 0.0,
    },
    {
        "id": "BM",
        "name": "Belo Monte (Complexo Gerador 11,23 GW)",
        "zone_type": "GENERATION_HUB",
        "inertia_constant_h": 5.5,
        "max_export_mw": 8000.0,   # FBMSE Bipolo HVDC 800 kV (Table 47 p. 146)
        "max_import_mw": 0.0,
    },
]

# Table 47 (p. 146) of Mass Report NZB-MASS-DOC-2026-09
SIN_INTERTIES_SEED = [
    {
        "id": "FNIMP",
        "from_zone": "N",
        "to_zone": "IMP",
        "voltage_kv": 500,
        "capacity_mw": 100000.0,
        "ptdf_factor_ne_export": 0.15,
    },
    {
        "id": "FNEN",
        "from_zone": "NE",
        "to_zone": "IMP",
        "voltage_kv": 500,
        "capacity_mw": 6089.0,
        "ptdf_factor_ne_export": 0.3806,  # 6089 / 16000
    },
    {
        "id": "FNESE",
        "from_zone": "NE",
        "to_zone": "SE",
        "voltage_kv": 500,
        "capacity_mw": 9911.0,
        "ptdf_factor_ne_export": 0.6194,  # 9911 / 16000
    },
    {
        "id": "FNS",
        "from_zone": "IMP",
        "to_zone": "SE",
        "voltage_kv": 500,
        "capacity_mw": 9107.0,
        "ptdf_factor_ne_export": 0.3806,
    },
    {
        "id": "RSUL",
        "from_zone": "SE",
        "to_zone": "S",
        "voltage_kv": 500,
        "capacity_mw": 11450.0,
        "ptdf_factor_ne_export": 0.08,
    },
    {
        "id": "FSUL",
        "from_zone": "S",
        "to_zone": "SE",
        "voltage_kv": 500,
        "capacity_mw": 8000.0,
        "ptdf_factor_ne_export": -0.08,
    },
    {
        "id": "FITSE",
        "from_zone": "ITA",
        "to_zone": "SE",
        "voltage_kv": 765,
        "capacity_mw": 10000.0,
        "ptdf_factor_ne_export": 0.0,
    },
    {
        "id": "FBMSE",
        "from_zone": "BM",
        "to_zone": "SE",
        "voltage_kv": 800,
        "capacity_mw": 8000.0,
        "ptdf_factor_ne_export": 0.0,
    },
]

# 15 canonical river basins in MACRO (Mass Report p. 22 & Table 67 p. 275; security levels in Table 39 p. 125)
# Discrepancy E003 vs E004: Table 39 (p. 125) & Manual v1.03 list a 16th basin (Paraguaçu, NE, 10% security level),
# whereas Table 67 (p. 275) & Section 2.5 (p. 22) implement these 15 basins in MACRO.
HYDRO_BASIN_ZONES_SEED = [
    {
        "id": "bacia_amazonas",
        "display_name": "Bacia do Amazonas",
        "subsystem": "N",
        "installed_capacity_gw": 23.70,
        "storage_capacity_hm3": 58200.0,
        "min_ecological_flow_m3s": 4500.0,
        "max_ramp_rate_mw_h": 3800.0,
    },
    {
        "id": "bacia_parana",
        "display_name": "Bacia do Paraná",
        "subsystem": "SE",
        "installed_capacity_gw": 13.60,
        "storage_capacity_hm3": 74500.0,
        "min_ecological_flow_m3s": 3200.0,
        "max_ramp_rate_mw_h": 2800.0,
    },
    {
        "id": "bacia_tocantins",
        "display_name": "Bacia do Tocantins",
        "subsystem": "N",
        "installed_capacity_gw": 13.00,
        "storage_capacity_hm3": 52400.0,
        "min_ecological_flow_m3s": 1800.0,
        "max_ramp_rate_mw_h": 2600.0,
    },
    {
        "id": "bacia_sao_francisco",
        "display_name": "Bacia do São Francisco",
        "subsystem": "NE",
        "installed_capacity_gw": 10.60,
        "storage_capacity_hm3": 48900.0,
        "min_ecological_flow_m3s": 1100.0,
        "max_ramp_rate_mw_h": 2450.0,
    },
    {
        "id": "bacia_paranaiba",
        "display_name": "Bacia do Paranaíba",
        "subsystem": "SE",
        "installed_capacity_gw": 8.30,
        "storage_capacity_hm3": 62100.0,
        "min_ecological_flow_m3s": 750.0,
        "max_ramp_rate_mw_h": 1900.0,
    },
    {
        "id": "bacia_grande",
        "display_name": "Bacia do Rio Grande",
        "subsystem": "SE",
        "installed_capacity_gw": 7.60,
        "storage_capacity_hm3": 44300.0,
        "min_ecological_flow_m3s": 680.0,
        "max_ramp_rate_mw_h": 1750.0,
    },
    {
        "id": "bacia_iguacu",
        "display_name": "Bacia do Iguaçu",
        "subsystem": "S",
        "installed_capacity_gw": 6.90,
        "storage_capacity_hm3": 26800.0,
        "min_ecological_flow_m3s": 520.0,
        "max_ramp_rate_mw_h": 1600.0,
    },
    {
        "id": "bacia_uruguai",
        "display_name": "Bacia do Uruguai",
        "subsystem": "S",
        "installed_capacity_gw": 5.40,
        "storage_capacity_hm3": 18900.0,
        "min_ecological_flow_m3s": 450.0,
        "max_ramp_rate_mw_h": 1250.0,
    },
    {
        "id": "bacia_paranapanema",
        "display_name": "Bacia do Paranapanema",
        "subsystem": "SE",
        "installed_capacity_gw": 2.65,
        "storage_capacity_hm3": 21400.0,
        "min_ecological_flow_m3s": 280.0,
        "max_ramp_rate_mw_h": 650.0,
    },
    {
        "id": "bacia_tiete",
        "display_name": "Bacia do Tietê",
        "subsystem": "SE",
        "installed_capacity_gw": 2.60,
        "storage_capacity_hm3": 16200.0,
        "min_ecological_flow_m3s": 220.0,
        "max_ramp_rate_mw_h": 620.0,
    },
    {
        "id": "bacia_jacui",
        "display_name": "Bacia do Jacuí",
        "subsystem": "S",
        "installed_capacity_gw": 1.95,
        "storage_capacity_hm3": 6400.0,
        "min_ecological_flow_m3s": 140.0,
        "max_ramp_rate_mw_h": 480.0,
    },
    {
        "id": "bacia_paraiba_do_sul",
        "display_name": "Bacia do Paraíba do Sul",
        "subsystem": "SE",
        "installed_capacity_gw": 1.45,
        "storage_capacity_hm3": 5800.0,
        "min_ecological_flow_m3s": 160.0,
        "max_ramp_rate_mw_h": 350.0,
    },
    {
        "id": "bacia_jequitinhonha",
        "display_name": "Bacia do Jequitinhonha",
        "subsystem": "NE",
        "installed_capacity_gw": 1.20,
        "storage_capacity_hm3": 7100.0,
        "min_ecological_flow_m3s": 95.0,
        "max_ramp_rate_mw_h": 300.0,
    },
    {
        "id": "bacia_doce",
        "display_name": "Bacia do Rio Doce",
        "subsystem": "SE",
        "installed_capacity_gw": 1.15,
        "storage_capacity_hm3": 1800.0,
        "min_ecological_flow_m3s": 120.0,
        "max_ramp_rate_mw_h": 280.0,
    },
    {
        "id": "bacia_capivari",
        "display_name": "Bacia do Capivari",
        "subsystem": "S",
        "installed_capacity_gw": 0.28,
        "storage_capacity_hm3": 950.0,
        "min_ecological_flow_m3s": 25.0,
        "max_ramp_rate_mw_h": 90.0,
    },
]


def upgrade() -> None:
    sin_zones_table = op.create_table(
        "sin_zones",
        sa.Column("id", sa.String(length=10), nullable=False),
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.Column("zone_type", sa.String(length=20), nullable=False),
        sa.Column("inertia_constant_h", sa.Double(), nullable=False, server_default="4.5"),
        sa.Column("max_export_mw", sa.Double(), nullable=False),
        sa.Column("max_import_mw", sa.Double(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )

    sin_interties_table = op.create_table(
        "sin_interties",
        sa.Column("id", sa.String(length=50), nullable=False),
        sa.Column("from_zone", sa.String(length=10), nullable=False),
        sa.Column("to_zone", sa.String(length=10), nullable=False),
        sa.Column("voltage_kv", sa.Integer(), nullable=False),
        sa.Column("capacity_mw", sa.Double(), nullable=False),
        sa.Column("ptdf_factor_ne_export", sa.Double(), nullable=False, server_default="0.0"),
        sa.ForeignKeyConstraint(["from_zone"], ["sin_zones.id"]),
        sa.ForeignKeyConstraint(["to_zone"], ["sin_zones.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_sin_interties_from_zone", "sin_interties", ["from_zone"], unique=False)
    op.create_index("ix_sin_interties_to_zone", "sin_interties", ["to_zone"], unique=False)

    hydro_basin_zones_table = op.create_table(
        "hydro_basin_zones",
        sa.Column("id", sa.String(length=30), nullable=False),
        sa.Column("display_name", sa.String(length=100), nullable=False),
        sa.Column("subsystem", sa.String(length=10), nullable=False),
        sa.Column("installed_capacity_gw", sa.Double(), nullable=False),
        sa.Column("storage_capacity_hm3", sa.Double(), nullable=False),
        sa.Column("min_ecological_flow_m3s", sa.Double(), nullable=False),
        sa.Column("max_ramp_rate_mw_h", sa.Double(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_hydro_basin_zones_subsystem", "hydro_basin_zones", ["subsystem"], unique=False)

    # Seed the 7 SIN zones, 8 interties, and 15 canonical hydro basins
    op.bulk_insert(sin_zones_table, SIN_ZONES_SEED)
    op.bulk_insert(sin_interties_table, SIN_INTERTIES_SEED)
    op.bulk_insert(hydro_basin_zones_table, HYDRO_BASIN_ZONES_SEED)


def downgrade() -> None:
    op.drop_index("ix_hydro_basin_zones_subsystem", table_name="hydro_basin_zones")
    op.drop_table("hydro_basin_zones")

    op.drop_index("ix_sin_interties_to_zone", table_name="sin_interties")
    op.drop_index("ix_sin_interties_from_zone", table_name="sin_interties")
    op.drop_table("sin_interties")

    op.drop_table("sin_zones")
