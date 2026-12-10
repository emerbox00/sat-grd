"""Texto humano del informe del área y, además, suma a las áreas existentes los indicadores nuevos de su dominio y los de exposición, que las áreas nuevas
reciben solos (catálogo dominios.json). No quita nada de lo que cada área ya seguía.

Revision ID: 0014
Revises: 0013
"""
import json
from pathlib import Path

import sqlalchemy as sa
from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("areas", sa.Column("report_note", sa.Text(), nullable=False, server_default=""))
    op.add_column("areas", sa.Column("report_note_by", sa.String(200), nullable=True))
    op.add_column("areas", sa.Column("report_note_at", sa.DateTime(), nullable=True))
    cat = json.loads((Path(__file__).resolve().parents[2] / "app" / "catalog" / "dominios.json").read_text(encoding="utf-8"))
    conn = op.get_bind()
    for aid, domain, inds in conn.execute(sa.text("SELECT id, domain, indicators FROM areas")).fetchall():
        cur = json.loads(inds) if isinstance(inds, str) else list(inds or [])
        want = cat["base"] + cat["dominios"].get(domain, {}).get("indicadores", [])
        # Las señales de deslizamiento ahora se guardan con las de los demás dominios.
        merged = cur + [c for c in want if c not in cur]
        if merged != cur:
            conn.execute(sa.text("UPDATE areas SET indicators = :v WHERE id = :id"), {"v": json.dumps(merged), "id": aid})
    conn.execute(sa.text("UPDATE observations SET variable = 'senales_campo' WHERE variable = 'senales_deslizamiento'"))


def downgrade() -> None:
    op.drop_column("areas", "report_note_at")
    op.drop_column("areas", "report_note_by")
    op.drop_column("areas", "report_note")
