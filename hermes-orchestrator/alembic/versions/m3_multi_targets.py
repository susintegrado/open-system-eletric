"""m3_multi_targets

Revision ID: m3_multi_targets
Revises: abece251b86e
Create Date: 2026-10-17 22:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'm3_multi_targets'
down_revision: Union[str, None] = 'a1b2c3d4e5f6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Índice composto para consultas multi-target em forecasts (F1.4).
    # Substitui/auxilia o ix_forecasts_subsys_horizon_time existente.
    # NOTA: ix_forecasts_asset_id JÁ é criado pela migração 6f1c2e8a4b90
    # (com guarda condicional) e pelo modelo (index=True) — NÃO recriar aqui
    # para evitar duplicação em banco fresco.
    op.create_index(
        'ix_forecasts_subsystem_asset_type_timestamp',
        'forecasts',
        ['subsystem', 'asset_type', 'timestamp_utc'],
        unique=False
    )


def downgrade() -> None:
    op.drop_index('ix_forecasts_subsystem_asset_type_timestamp', table_name='forecasts')
    # ix_forecasts_asset_id é gerenciado pela 6f1c2e8a4b90 e pelo modelo — não dropar aqui.