"""create sales_doc_templates

Revision ID: 0001_sales_doc_templates
Revises:
Create Date: 2026-12-09
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0001_sales_doc_templates"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "sales_doc_templates",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=True),
        sa.Column("type", sa.String(length=32), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("file_key", sa.String(length=512), nullable=False),
        sa.Column("variables_schema", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "type in ('quote', 'contract', 'approval_record')",
            name="ck_sales_doc_templates_type",
        ),
        sa.CheckConstraint(
            "status in ('draft', 'active', 'retired')",
            name="ck_sales_doc_templates_status",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_sales_doc_templates"),
        sa.UniqueConstraint("type", "version", name="uq_sales_doc_templates_type_version"),
    )
    op.create_index("ix_sales_doc_templates_org_id", "sales_doc_templates", ["org_id"])
    op.create_index("ix_sales_doc_templates_site_id", "sales_doc_templates", ["site_id"])
    op.create_index("ix_sales_doc_templates_deleted_at", "sales_doc_templates", ["deleted_at"])
    op.create_index(
        "ix_sales_doc_templates_type_status", "sales_doc_templates", ["type", "status"]
    )


def downgrade() -> None:
    op.drop_index("ix_sales_doc_templates_type_status", table_name="sales_doc_templates")
    op.drop_index("ix_sales_doc_templates_deleted_at", table_name="sales_doc_templates")
    op.drop_index("ix_sales_doc_templates_site_id", table_name="sales_doc_templates")
    op.drop_index("ix_sales_doc_templates_org_id", table_name="sales_doc_templates")
    op.drop_table("sales_doc_templates")
