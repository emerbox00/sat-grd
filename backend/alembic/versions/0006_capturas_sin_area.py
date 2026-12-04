"""Capturas de campo en «sitio nuevo», todavía sin área.

Revision ID: 0006
Revises: 0005
"""
import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "loose_captures",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("org_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("client_uuid", sa.String(64), nullable=False, unique=True),
        sa.Column("captured_at", sa.DateTime(), nullable=False),
        sa.Column("received_at", sa.DateTime(), nullable=False),
        sa.Column("lat", sa.Float(), nullable=False),
        sa.Column("lon", sa.Float(), nullable=False),
        sa.Column("accuracy_m", sa.Float(), nullable=True),
        sa.Column("distance", sa.String(20), nullable=False, server_default=""),
        sa.Column("note", sa.Text(), nullable=False, server_default=""),
        sa.Column("filename", sa.String(300), nullable=False),
        sa.Column("content_type", sa.String(100), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("storage_path", sa.String(500), nullable=False),
        sa.Column("device_sha256", sa.String(64), nullable=False),
        sa.Column("device_record_hash", sa.String(64), nullable=False),
        sa.Column("device_info", sa.Text(), nullable=False, server_default=""),
        sa.Column("integrity_flags", sa.JSON(), nullable=False),
        sa.Column("assigned_area_id", sa.String(36), sa.ForeignKey("areas.id", ondelete="SET NULL"), nullable=True),
        sa.Column("assigned_observation_id", sa.String(36), nullable=True),
        sa.Column("assigned_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_loose_captures_org_id", "loose_captures", ["org_id"])


def downgrade() -> None:
    op.drop_index("ix_loose_captures_org_id", table_name="loose_captures")
    op.drop_table("loose_captures")
