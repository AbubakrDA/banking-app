"""Add users.last_login_at and admin_user_change_requests table with PostgreSQL RLS.

Revision ID: 022_user_last_login_and_admin_user_changes
Revises: 021_admin_settings_and_maker_checker
Create Date: 2026-12-03
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "022_user_last_login_and_admin_user_changes"
down_revision: str | None = "021_admin_settings_and_maker_checker"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    user_cols = {c["name"] for c in inspector.get_columns("users")}
    if "last_login_at" not in user_cols:
        op.add_column(
            "users",
            sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        )

    op.create_table(
        "admin_user_change_requests",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("tenant_id", sa.String(length=64), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("target_user_id", sa.String(length=64), nullable=False),
        sa.Column("target_email_masked", sa.String(length=255), nullable=False),
        sa.Column("action_type", sa.String(length=32), nullable=False),
        sa.Column("old_role", sa.String(length=32), nullable=False),
        sa.Column("new_role", sa.String(length=32), nullable=False),
        sa.Column("old_is_active", sa.Boolean(), nullable=False),
        sa.Column("new_is_active", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="pending_approval"),
        sa.Column("reason", sa.String(length=512), nullable=True),
        sa.Column("requested_by_user_id", sa.String(length=64), nullable=False),
        sa.Column("requested_by_role", sa.String(length=32), nullable=False),
        sa.Column("approved_by_user_id", sa.String(length=64), nullable=True),
        sa.Column("decision_reason", sa.String(length=512), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_admin_user_change_requests_id", "admin_user_change_requests", ["id"])
    op.create_index("ix_admin_user_change_requests_tenant_id", "admin_user_change_requests", ["tenant_id"])
    op.create_index("ix_admin_user_change_requests_target_user_id", "admin_user_change_requests", ["target_user_id"])
    op.create_index("ix_admin_user_change_requests_action_type", "admin_user_change_requests", ["action_type"])
    op.create_index("ix_admin_user_change_requests_status", "admin_user_change_requests", ["status"])
    op.create_index(
        "ix_admin_user_change_requests_requested_by_user_id",
        "admin_user_change_requests",
        ["requested_by_user_id"],
    )

    if bind.dialect.name == "postgresql":
        tbl = "admin_user_change_requests"
        op.execute(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {tbl} FORCE ROW LEVEL SECURITY;")
        op.execute(f"DROP POLICY IF EXISTS tenant_rls_policy ON {tbl};")
        op.execute(
            f"CREATE POLICY tenant_rls_policy ON {tbl} "
            f"USING (tenant_id = current_setting('app.tenant_id', true)) "
            f"WITH CHECK (tenant_id = current_setting('app.tenant_id', true));"
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        tbl = "admin_user_change_requests"
        op.execute(f"DROP POLICY IF EXISTS tenant_rls_policy ON {tbl};")
        op.execute(f"ALTER TABLE {tbl} NO FORCE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {tbl} DISABLE ROW LEVEL SECURITY;")

    op.drop_table("admin_user_change_requests")
    inspector = sa.inspect(bind)
    user_cols = {c["name"] for c in inspector.get_columns("users")}
    if "last_login_at" in user_cols:
        op.drop_column("users", "last_login_at")
