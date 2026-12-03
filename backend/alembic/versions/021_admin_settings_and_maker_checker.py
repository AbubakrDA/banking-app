"""Add admin_settings and admin_setting_changes tables with PostgreSQL RLS.

Revision ID: 021_admin_settings_and_maker_checker
Revises: 020_add_missing_is_active_columns
Create Date: 2026-12-03
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "021_admin_settings_and_maker_checker"
down_revision: str | None = "020_add_missing_is_active_columns"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLES = ("admin_settings", "admin_setting_changes")


def upgrade() -> None:
    op.create_table(
        "admin_settings",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("tenant_id", sa.String(length=64), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("section", sa.String(length=64), nullable=False),
        sa.Column("setting_key", sa.String(length=128), nullable=False),
        sa.Column("value_json", sa.JSON(), nullable=False),
        sa.Column("updated_by_user_id", sa.String(length=64), nullable=True),
        sa.Column("approved_by_user_id", sa.String(length=64), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "section", "setting_key", name="uq_admin_settings_tenant_section_key"),
    )
    op.create_index("ix_admin_settings_id", "admin_settings", ["id"])
    op.create_index("ix_admin_settings_tenant_id", "admin_settings", ["tenant_id"])
    op.create_index("ix_admin_settings_section", "admin_settings", ["section"])
    op.create_index("ix_admin_settings_setting_key", "admin_settings", ["setting_key"])

    op.create_table(
        "admin_setting_changes",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("tenant_id", sa.String(length=64), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("section", sa.String(length=64), nullable=False),
        sa.Column("setting_key", sa.String(length=128), nullable=False),
        sa.Column("old_value_json", sa.JSON(), nullable=False),
        sa.Column("new_value_json", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="pending_approval"),
        sa.Column("reason", sa.String(length=512), nullable=True),
        sa.Column("requested_by_user_id", sa.String(length=64), nullable=False),
        sa.Column("requested_by_role", sa.String(length=32), nullable=False),
        sa.Column("approved_by_user_id", sa.String(length=64), nullable=True),
        sa.Column("decision_reason", sa.String(length=512), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_admin_setting_changes_id", "admin_setting_changes", ["id"])
    op.create_index("ix_admin_setting_changes_tenant_id", "admin_setting_changes", ["tenant_id"])
    op.create_index("ix_admin_setting_changes_section", "admin_setting_changes", ["section"])
    op.create_index("ix_admin_setting_changes_setting_key", "admin_setting_changes", ["setting_key"])
    op.create_index("ix_admin_setting_changes_status", "admin_setting_changes", ["status"])
    op.create_index("ix_admin_setting_changes_requested_by_user_id", "admin_setting_changes", ["requested_by_user_id"])

    if op.get_bind().dialect.name == "postgresql":
        for tbl in _TABLES:
            op.execute(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;")
            op.execute(f"ALTER TABLE {tbl} FORCE ROW LEVEL SECURITY;")
            op.execute(f"DROP POLICY IF EXISTS tenant_rls_policy ON {tbl};")
            op.execute(
                f"CREATE POLICY tenant_rls_policy ON {tbl} "
                f"USING (tenant_id = current_setting('app.tenant_id', true)) "
                f"WITH CHECK (tenant_id = current_setting('app.tenant_id', true));"
            )


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        for tbl in _TABLES:
            op.execute(f"DROP POLICY IF EXISTS tenant_rls_policy ON {tbl};")
            op.execute(f"ALTER TABLE {tbl} NO FORCE ROW LEVEL SECURITY;")
            op.execute(f"ALTER TABLE {tbl} DISABLE ROW LEVEL SECURITY;")

    op.drop_table("admin_setting_changes")
    op.drop_table("admin_settings")
