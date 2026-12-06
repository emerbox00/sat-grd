"""Lo que la comunidad solicita: texto del observador que va en el expediente.

Revision ID: 0009
Revises: 0008
"""
import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("areas") as b:
        b.add_column(sa.Column("petition", sa.Text(), nullable=False, server_default=""))


def downgrade() -> None:
    with op.batch_alter_table("areas") as b:
        b.drop_column("petition")
