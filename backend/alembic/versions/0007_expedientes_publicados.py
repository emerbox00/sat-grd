"""Expedientes publicados: copias congeladas y públicas para VERIFICAR.

Revision ID: 0007
Revises: 0006
"""
import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "published_cases",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("slug", sa.String(80), nullable=False, unique=True),
        sa.Column("org_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("area_id", sa.String(36), sa.ForeignKey("areas.id", ondelete="SET NULL"), nullable=True),
        sa.Column("area_code", sa.String(40), nullable=False),
        sa.Column("area_name", sa.String(200), nullable=False),
        sa.Column("area_domain", sa.String(40), nullable=False, server_default=""),
        sa.Column("simulated", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("generated_at", sa.String(40), nullable=False),
        sa.Column("entries", sa.Integer(), nullable=False),
        sa.Column("evidences", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("chain_head", sa.String(64), nullable=False),
        sa.Column("zip_sha256", sa.String(64), nullable=False),
        sa.Column("zip_bytes", sa.Integer(), nullable=False),
        sa.Column("storage_path", sa.String(500), nullable=False),
        sa.Column("note", sa.Text(), nullable=False, server_default=""),
        sa.Column("published_by", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("published_by_name", sa.String(200), nullable=False, server_default=""),
        sa.Column("published_at", sa.DateTime(), nullable=False),
        sa.Column("withdrawn_at", sa.DateTime(), nullable=True),
        sa.Column("withdrawn_reason", sa.Text(), nullable=False, server_default=""),
    )
    op.create_index("ix_published_cases_org_id", "published_cases", ["org_id"])
    op.create_index("ix_published_cases_area_id", "published_cases", ["area_id"])


def downgrade() -> None:
    op.drop_index("ix_published_cases_area_id", table_name="published_cases")
    op.drop_index("ix_published_cases_org_id", table_name="published_cases")
    op.drop_table("published_cases")
