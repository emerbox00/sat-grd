"""Avisos a contactos del área, eventos ocurridos (comunidad y UNGRD) y boletines. Suma a las áreas existentes los
indicadores de fuentes oficiales (IDEAM) y de población (WorldPop) que corresponden a su dominio, con sus fuentes.

Revision ID: 0015
Revises: 0014
"""
import json
from pathlib import Path

import sqlalchemy as sa
from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None

NEW = {"OFI-ALERTA-DESLIZAMIENTO", "OFI-ALERTA-INCENDIO", "OFI-ALERTA-HIDROLOGICA", "OFI-NIVEL-RIO", "EXP-POBLACION",
       "EXP-POB-RONDA"}


def upgrade() -> None:
    op.create_table(
        "disaster_events",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("area_id", sa.String(36), sa.ForeignKey("areas.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("occurred_on", sa.Date(), nullable=False, index=True),
        sa.Column("kind", sa.String(40), nullable=False),
        sa.Column("origin", sa.String(20), nullable=False, server_default="comunidad"),
        sa.Column("status", sa.String(20), nullable=False, server_default="propuesto"),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("people", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("families", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("deaths", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("houses_destroyed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("houses_damaged", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("external_code", sa.String(60), nullable=False, server_default=""),
        sa.Column("details", sa.JSON(), nullable=True),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("reviewed_by", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("area_id", "origin", "occurred_on", "kind", name="uq_event_area_origin_date_kind"),
    )
    op.create_table(
        "area_contacts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("area_id", sa.String(36), sa.ForeignKey("areas.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("role", sa.String(30), nullable=False, server_default="otro"),
        sa.Column("email", sa.String(254), nullable=False, server_default=""),
        sa.Column("phone", sa.String(30), nullable=False, server_default=""),
        sa.Column("min_level", sa.String(20), nullable=False, server_default="prioritaria"),
        sa.Column("consent", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("consent_note", sa.Text(), nullable=False, server_default=""),
        sa.Column("consent_at", sa.DateTime(), nullable=True),
        sa.Column("token", sa.String(64), nullable=False, unique=True),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("unsubscribed_at", sa.DateTime(), nullable=True),
    )
    op.create_table(
        "notices",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("area_id", sa.String(36), sa.ForeignKey("areas.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("level", sa.String(20), nullable=False),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("bulletin", sa.JSON(), nullable=True),
        sa.Column("token", sa.String(64), nullable=False, unique=True),
        sa.Column("trigger", sa.String(20), nullable=False, server_default="automatico"),
        sa.Column("emails_sent", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("emails_failed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True, index=True),
    )
    root = Path(__file__).resolve().parents[2] / "app" / "catalog"
    cat = json.loads((root / "dominios.json").read_text(encoding="utf-8"))
    conn = op.get_bind()
    for aid, domain, inds, srcs in conn.execute(sa.text("SELECT id, domain, indicators, source_codes FROM areas")).fetchall():
        cur = json.loads(inds) if isinstance(inds, str) else list(inds or [])
        cs = json.loads(srcs) if isinstance(srcs, str) else list(srcs or [])
        want = [c for c in cat["base"] + cat["dominios"].get(domain, {}).get("indicadores", []) if c in NEW]
        add = [c for c in want if c not in cur]
        if not add:
            continue
        need = [s for c in add for s in cat["fuentes_por_indicador"].get(c, [])]
        conn.execute(sa.text("UPDATE areas SET indicators = :v, source_codes = :s WHERE id = :id"),
                     {"v": json.dumps(cur + add), "s": json.dumps(cs + [s for s in dict.fromkeys(need) if s not in cs]),
                      "id": aid})


def downgrade() -> None:
    op.drop_table("notices")
    op.drop_table("area_contacts")
    op.drop_table("disaster_events")
