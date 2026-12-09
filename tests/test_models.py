"""Model and schema shape: unified audit columns and CHECK constraints."""

from __future__ import annotations

import sqlalchemy as sa
import pytest

from app.models import SalesDocTemplate


def test_table_has_unified_columns() -> None:
    columns = set(SalesDocTemplate.__table__.columns.keys())
    required = {
        "id",
        "org_id",
        "site_id",
        "created_at",
        "created_by",
        "updated_at",
        "deleted_at",
        "type",
        "version",
        "status",
        "file_key",
        "variables_schema",
    }
    assert required.issubset(columns)


def test_table_constraints() -> None:
    names = {constraint.name for constraint in SalesDocTemplate.__table__.constraints}
    assert "ck_sales_doc_templates_type" in names
    assert "ck_sales_doc_templates_status" in names
    assert "uq_sales_doc_templates_type_version" in names


def _insert(engine, template_type: str, status: str) -> None:
    with engine.begin() as connection:
        connection.execute(
            sa.text(
                "INSERT INTO sales_doc_templates "
                "(id, org_id, type, version, status, file_key, variables_schema, created_at, updated_at) "
                "VALUES (:id, :org, :type, 1, :status, 'k', '{}', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
            ),
            {
                "id": "00000000-0000-4000-8000-0000000000aa",
                "org": "00000000-0000-4000-8000-0000000000bb",
                "type": template_type,
                "status": status,
            },
        )


def test_check_constraint_rejects_unknown_type(engine) -> None:
    with pytest.raises(Exception):
        _insert(engine, "invoice", "active")


def test_check_constraint_rejects_unknown_status(engine) -> None:
    with pytest.raises(Exception):
        _insert(engine, "quote", "published")


def test_soft_delete_column_is_nullable() -> None:
    assert SalesDocTemplate.__table__.columns["deleted_at"].nullable is True
