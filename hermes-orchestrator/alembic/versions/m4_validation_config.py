"""m4_validation_config

Revision ID: m4_validation_config
Revises: m3_multi_targets
Create Date: 2026-10-17 22:20:00.000000

F1.5: adiciona `config_json` em `validation_runs` para registrar a definição de
rampa/sção congelada (limiar por quantil de |ΔP| por subsistema×fonte), com data.
Migração ADITIVA — nunca reescreve dados existentes.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'm4_validation_config'
down_revision: Union[str, None] = 'm3_multi_targets'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('validation_runs', sa.Column('config_json', sa.JSON, nullable=True))


def downgrade() -> None:
    op.drop_column('validation_runs', 'config_json')
