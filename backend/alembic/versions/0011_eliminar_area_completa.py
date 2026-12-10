"""La cadena sigue siendo de solo anexión, salvo cuando se elimina un área entera.

Quien creó un área puede eliminarla para siempre (con sus fotos y su cadena). Para eso el borrado en
ledger_entries se permite solo dentro de la transacción que elimina esa área, que lo marca con
set_config('satgrd.eliminar_area', <id del área>, true). Modificar un registro sigue prohibido siempre.

Revision ID: 0011
Revises: 0010
"""
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    op.execute("""
        CREATE OR REPLACE FUNCTION ts_ledger_append_only() RETURNS trigger AS $$
        BEGIN
            IF TG_OP = 'DELETE' AND current_setting('satgrd.eliminar_area', true) = OLD.area_id THEN
                RETURN OLD;
            END IF;
            RAISE EXCEPTION 'ledger_entries es de solo anexión';
        END; $$ LANGUAGE plpgsql;
    """)


def downgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    op.execute("""
        CREATE OR REPLACE FUNCTION ts_ledger_append_only() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'ledger_entries es de solo anexión';
        END; $$ LANGUAGE plpgsql;
    """)
