"""Add admin_data_copy_records table with PostgreSQL RLS.

Revision ID: 024_admin_data_copy_records
Revises: 023_admin_generated_reports
Create Date: 2026-12-03
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "024_admin_data_copy_records"
down_revision: str | None = "023_admin_generated_reports"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    op.create_table(
        "admin_data_copy_records",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("tenant_id", sa.String(length=64), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("resource_type", sa.String(length=32), nullable=False),
        sa.Column("action", sa.String(length=16), nullable=False, server_default="copy"),
        sa.Column("target_name", sa.String(length=128), nullable=False),
        sa.Column("storage_label", sa.String(length=512), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("is_encrypted", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("sha256_checksum", sa.String(length=64), nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("requested_by_user_id", sa.String(length=64), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_admin_data_copy_records_id", "admin_data_copy_records", ["id"])
    op.create_index("ix_admin_data_copy_records_tenant_id", "admin_data_copy_records", ["tenant_id"])
    op.create_index("ix_admin_data_copy_records_resource_type", "admin_data_copy_records", ["resource_type"])
    op.create_index("ix_admin_data_copy_records_target_name", "admin_data_copy_records", ["target_name"])
    op.create_index(
        "ix_admin_data_copy_records_requested_by_user_id",
        "admin_data_copy_records",
        ["requested_by_user_id"],
    )

    if bind.dialect.name == "postgresql":
        tbl = "admin_data_copy_records"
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
        tbl = "admin_data_copy_records"
        op.execute(f"DROP POLICY IF EXISTS tenant_rls_policy ON {tbl};")
        op.execute(f"ALTER TABLE {tbl} NO FORCE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {tbl} DISABLE ROW LEVEL SECURITY;")
    op.drop_table("admin_data_copy_records")
