"""Add admin_generated_reports table with PostgreSQL RLS.

Revision ID: 023_admin_generated_reports
Revises: 022_user_last_login_and_admin_user_changes
Create Date: 2026-12-03
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "023_admin_generated_reports"
down_revision: str | None = "022_user_last_login_and_admin_user_changes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    op.create_table(
        "admin_generated_reports",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("tenant_id", sa.String(length=64), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("report_type", sa.String(length=32), nullable=False),
        sa.Column("export_format", sa.String(length=16), nullable=False),
        sa.Column("generated_by_user_id", sa.String(length=64), nullable=False),
        sa.Column("generated_by_role", sa.String(length=32), nullable=False),
        sa.Column("filters_json", sa.JSON(), nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_admin_generated_reports_id", "admin_generated_reports", ["id"])
    op.create_index("ix_admin_generated_reports_tenant_id", "admin_generated_reports", ["tenant_id"])
    op.create_index("ix_admin_generated_reports_report_type", "admin_generated_reports", ["report_type"])
    op.create_index(
        "ix_admin_generated_reports_generated_by_user_id",
        "admin_generated_reports",
        ["generated_by_user_id"],
    )

    if bind.dialect.name == "postgresql":
        tbl = "admin_generated_reports"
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
        tbl = "admin_generated_reports"
        op.execute(f"DROP POLICY IF EXISTS tenant_rls_policy ON {tbl};")
        op.execute(f"ALTER TABLE {tbl} NO FORCE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {tbl} DISABLE ROW LEVEL SECURITY;")
    op.drop_table("admin_generated_reports")
