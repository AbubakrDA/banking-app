"""Add monotonic chain_seq to audit_logs for deterministic hash-chain ordering

Revision ID: 019_audit_chain_seq
Revises: 018_org_deployment_mode
Create Date: 2026-11-29
"""
from alembic import op
import sqlalchemy as sa

revision = "019_audit_chain_seq"
down_revision = "018_org_deployment_mode"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "audit_logs",
        sa.Column("chain_seq", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_index("ix_audit_logs_chain_seq", "audit_logs", ["chain_seq"])


def downgrade() -> None:
    op.drop_index("ix_audit_logs_chain_seq", table_name="audit_logs")
    op.drop_column("audit_logs", "chain_seq")
