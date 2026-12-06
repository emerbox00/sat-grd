"""Registro propio con correo, roles combinables y relación de quien toma la foto con el lugar.

Roles: administrador, observador, capturador y revisor. Una persona puede tener varios (se guardan
separados por coma en users.role). Equivalencias con los roles anteriores:
admin → administrador,observador,capturador · analista → observador,capturador · observador → revisor.

Revision ID: 0008
Revises: 0007
"""
import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

MAP = {"admin": "administrador,observador,capturador", "analista": "observador,capturador", "observador": "revisor"}


def upgrade() -> None:
    with op.batch_alter_table("users") as b:
        b.alter_column("role", type_=sa.String(100), existing_type=sa.String(20))
        b.add_column(sa.Column("phone", sa.String(40), nullable=False, server_default=""))
        b.add_column(sa.Column("requested_roles", sa.String(100), nullable=False, server_default=""))
        b.add_column(sa.Column("default_relation", sa.String(20), nullable=False, server_default=""))
        b.add_column(sa.Column("consent_version", sa.String(20), nullable=False, server_default=""))
        b.add_column(sa.Column("consent_at", sa.DateTime(), nullable=True))
        b.add_column(sa.Column("contact_consent", sa.Boolean(), nullable=False, server_default=sa.false()))
        b.add_column(sa.Column("self_registered", sa.Boolean(), nullable=False, server_default=sa.false()))
    users = sa.table("users", sa.column("role", sa.String))
    for old, new in MAP.items():
        op.execute(users.update().where(users.c.role == old).values(role=new))
    for t in ("observations", "loose_captures"):
        with op.batch_alter_table(t) as b:
            b.add_column(sa.Column("author_relation", sa.String(20), nullable=False, server_default=""))


def downgrade() -> None:
    for t in ("observations", "loose_captures"):
        with op.batch_alter_table(t) as b:
            b.drop_column("author_relation")
    users = sa.table("users", sa.column("role", sa.String))
    for old, new in MAP.items():
        op.execute(users.update().where(users.c.role == new).values(role=old))
    with op.batch_alter_table("users") as b:
        for c in ("self_registered", "contact_consent", "consent_at", "consent_version", "default_relation",
                  "requested_roles", "phone"):
            b.drop_column(c)
        b.alter_column("role", type_=sa.String(20), existing_type=sa.String(100))
