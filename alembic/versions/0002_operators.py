"""create operators

Revision ID: 0002_operators
Revises: 0001_sales_doc_templates
Create Date: 2026-12-09
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002_operators"
down_revision = "0001_sales_doc_templates"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "operators",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=True),
        sa.Column("operator_id", sa.String(length=32), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("display_name", sa.String(length=128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "role in ('sales', 'sales_lead', 'viewer', 'auditor')",
            name="ck_operators_role",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_operators"),
        sa.UniqueConstraint("operator_id", name="uq_operators_operator_id"),
    )
    op.create_index("ix_operators_org_id", "operators", ["org_id"])
    op.create_index("ix_operators_site_id", "operators", ["site_id"])
    op.create_index("ix_operators_deleted_at", "operators", ["deleted_at"])
    op.create_index("ix_operators_role_active", "operators", ["role", "active"])


def downgrade() -> None:
    op.drop_index("ix_operators_role_active", table_name="operators")
    op.drop_index("ix_operators_deleted_at", table_name="operators")
    op.drop_index("ix_operators_site_id", table_name="operators")
    op.drop_index("ix_operators_org_id", table_name="operators")
    op.drop_table("operators")
