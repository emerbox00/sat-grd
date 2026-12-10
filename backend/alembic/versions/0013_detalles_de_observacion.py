"""Detalles estructurados de una observación (lluvia por ventana y umbrales, estadísticas de pendiente, señales).

También suma a las áreas de Geodinámica y terreno ya creadas los tres indicadores de deslizamiento
(pendiente, lluvia acumulada y señales de campo), que las áreas nuevas reciben solos.

Revision ID: 0013
Revises: 0012
"""
import json

import sqlalchemy as sa
from alembic import op

NEW = ["GEO-PENDIENTE", "GEO-LLUVIA-ACUM", "GEO-SENALES-CAMPO"]

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("observations", sa.Column("details", sa.JSON(), nullable=True))
    conn = op.get_bind()
    rows = conn.execute(sa.text("SELECT id, indicators FROM areas WHERE domain = 'geodinamica'")).fetchall()
    for aid, inds in rows:
        cur = json.loads(inds) if isinstance(inds, str) else list(inds or [])
        merged = cur + [c for c in NEW if c not in cur]
        if merged != cur:
            conn.execute(sa.text("UPDATE areas SET indicators = :v WHERE id = :id"), {"v": json.dumps(merged), "id": aid})


def downgrade() -> None:
    op.drop_column("observations", "details")
