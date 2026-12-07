"""Inspecciones de campo desde alertas, sellos OpenTimestamps de la cadena, análisis mensual y bandeja de correos.

Revision ID: 0010
Revises: 0009
"""
import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "inspections",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("code", sa.String(20), nullable=False, unique=True),
        sa.Column("area_id", sa.String(36), sa.ForeignKey("areas.id", ondelete="CASCADE"), nullable=False),
        sa.Column("alert_id", sa.String(36), sa.ForeignKey("alerts.id", ondelete="SET NULL"), nullable=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("instructions", sa.Text(), nullable=False, server_default=""),
        sa.Column("lat", sa.Float(), nullable=False),
        sa.Column("lon", sa.Float(), nullable=False),
        sa.Column("radius_m", sa.Float(), nullable=False),
        sa.Column("assignee_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("due_date", sa.DateTime(), nullable=True),
        sa.Column("observation_ids", sa.JSON(), nullable=False),
        sa.Column("photo_checks", sa.JSON(), nullable=False),
        sa.Column("outcome", sa.String(20), nullable=False, server_default=""),
        sa.Column("outcome_comment", sa.Text(), nullable=False, server_default=""),
        sa.Column("is_simulated", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_by", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("closed_by", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("closed_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_inspections_area_id", "inspections", ["area_id"])
    op.create_index("ix_inspections_alert_id", "inspections", ["alert_id"])
    op.create_index("ix_inspections_status", "inspections", ["status"])

    op.create_table(
        "ledger_anchors",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("area_id", sa.String(36), sa.ForeignKey("areas.id", ondelete="CASCADE"), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("chain_head", sa.String(64), nullable=False),
        sa.Column("anchor_text", sa.Text(), nullable=False),
        sa.Column("ots", sa.LargeBinary(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("calendars", sa.JSON(), nullable=False),
        sa.Column("bitcoin_height", sa.Integer(), nullable=True),
        sa.Column("bitcoin_time", sa.DateTime(), nullable=True),
        sa.Column("requested_at", sa.DateTime(), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(), nullable=True),
        sa.Column("last_check_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("area_id", "seq", name="uq_anchor_area_seq"),
    )
    op.create_index("ix_ledger_anchors_area_id", "ledger_anchors", ["area_id"])

    op.create_table(
        "area_subscriptions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("area_id", sa.String(36), sa.ForeignKey("areas.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("area_id", "user_id", name="uq_subscription_area_user"),
    )
    op.create_index("ix_area_subscriptions_area_id", "area_subscriptions", ["area_id"])
    op.create_index("ix_area_subscriptions_user_id", "area_subscriptions", ["user_id"])

    op.create_table(
        "monthly_runs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("area_id", sa.String(36), sa.ForeignKey("areas.id", ondelete="CASCADE"), nullable=False),
        sa.Column("period", sa.String(7), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("history_job_id", sa.String(36), nullable=True),
        sa.Column("summary", sa.JSON(), nullable=False),
        sa.Column("message", sa.Text(), nullable=False, server_default=""),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("area_id", "period", name="uq_monthly_area_period"),
    )
    op.create_index("ix_monthly_runs_area_id", "monthly_runs", ["area_id"])

    op.create_table(
        "notifications",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("org_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("area_id", sa.String(36), sa.ForeignKey("areas.id", ondelete="CASCADE"), nullable=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("kind", sa.String(30), nullable=False),
        sa.Column("period", sa.String(7), nullable=False, server_default=""),
        sa.Column("to_email", sa.String(254), nullable=False),
        sa.Column("subject", sa.String(300), nullable=False),
        sa.Column("body_text", sa.Text(), nullable=False),
        sa.Column("body_html", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("detail", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("sent_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_notifications_org_id", "notifications", ["org_id"])
    op.create_index("ix_notifications_area_id", "notifications", ["area_id"])
    op.create_index("ix_notifications_user_id", "notifications", ["user_id"])
    op.create_index("ix_notifications_created_at", "notifications", ["created_at"])


def downgrade() -> None:
    for t, idx in (("notifications", ["ix_notifications_created_at", "ix_notifications_user_id",
                                      "ix_notifications_area_id", "ix_notifications_org_id"]),
                   ("monthly_runs", ["ix_monthly_runs_area_id"]),
                   ("area_subscriptions", ["ix_area_subscriptions_user_id", "ix_area_subscriptions_area_id"]),
                   ("ledger_anchors", ["ix_ledger_anchors_area_id"]),
                   ("inspections", ["ix_inspections_status", "ix_inspections_alert_id", "ix_inspections_area_id"])):
        for i in idx:
            op.drop_index(i, table_name=t)
        op.drop_table(t)
