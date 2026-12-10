"""Retira de la vista las áreas de ejemplo (simuladas) y el área «Prueba de persistencia (borrar)».

Se archivan, no se borran: siguen en «Áreas archivadas» y la administración las puede restaurar. Se pidió así
porque no conviene que el sitio público muestre datos de ejemplo junto a los reales. Cada una deja su registro
en la bitácora.

Revision ID: 0012
Revises: 0011
"""
import json
import uuid
from datetime import datetime, timezone

import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None

PRUEBA = "4c94bf4b-a25f-4617-835b-8b44bc4815d0"
CODIGOS = ("AR-EC9913E2", "AR-7A354205")  # Arroyo de la 84 (ejemplo), Puente Pumarejo (ejemplo)


def upgrade() -> None:
    bind = op.get_bind()
    rows = bind.execute(sa.text(
        "SELECT id, org_id, code, name FROM areas WHERE archived = :f AND "
        "(is_simulated = :t OR id = :p OR code IN (:c1, :c2))"),
        {"f": False, "t": True, "p": PRUEBA, "c1": CODIGOS[0], "c2": CODIGOS[1]}).fetchall()
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    for r in rows:
        bind.execute(sa.text("UPDATE areas SET archived = :t WHERE id = :id"), {"t": True, "id": r.id})
        bind.execute(sa.text(
            "INSERT INTO audit_log (id, org_id, area_id, at, user_id, user_name, entity, entity_id, action, details) "
            "VALUES (:id, :org, :area, :at, NULL, 'sistema', 'area', :area, 'archivada', :d)"),
            {"id": str(uuid.uuid4()), "org": r.org_id, "area": r.id, "at": now,
             "d": json.dumps({"por": "sistema", "motivo": "retirar áreas de ejemplo y de prueba del sitio público",
                              "codigo": r.code, "nombre": r.name}, ensure_ascii=False)})


def downgrade() -> None:
    # No se restauran solas: la administración puede hacerlo desde «Áreas archivadas».
    pass
