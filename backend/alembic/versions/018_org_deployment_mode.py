"""Add deployment_mode to organization_settings

Revision ID: 018_org_deployment_mode
Revises: 017_transfer_idempotency_and_cross_border
Create Date: 2026-11-29
"""
from alembic import op
import sqlalchemy as sa

revision = "018_org_deployment_mode"
down_revision = "017_transfer_idempotency_and_cross_border"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "organization_settings",
        sa.Column("deployment_mode", sa.String(16), nullable=False, server_default="native"),
    )


def downgrade() -> None:
    op.drop_column("organization_settings", "deployment_mode")
