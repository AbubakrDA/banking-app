"""Add missing is_active columns to tables inheriting BaseModel

Revision ID: 020_add_missing_is_active_columns
Revises: 019_audit_chain_seq
Create Date: 2026-11-29
"""
from alembic import op
import sqlalchemy as sa

revision = "020_add_missing_is_active_columns"
down_revision = "019_audit_chain_seq"
branch_labels = None
depends_on = None

_TABLES_MISSING_IS_ACTIVE = (
    "ai_insights",
    "audit_logs",
    "documents",
    "executive_reports",
    "kb_chunks",
    "kb_collections",
    "kb_documents",
    "model_routing_configs",
    "organizational_memory",
    "tenant_brandings",
    "tenant_security_policies",
    "tool_executions",
)


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())
    for table in _TABLES_MISSING_IS_ACTIVE:
        if table not in existing_tables:
            continue
        cols = {c["name"] for c in inspector.get_columns(table)}
        if "is_active" not in cols:
            op.add_column(
                table,
                sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
            )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())
    for table in reversed(_TABLES_MISSING_IS_ACTIVE):
        if table not in existing_tables:
            continue
        cols = {c["name"] for c in inspector.get_columns(table)}
        if "is_active" in cols:
            op.drop_column(table, "is_active")
