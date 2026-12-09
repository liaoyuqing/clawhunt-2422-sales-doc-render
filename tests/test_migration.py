"""Alembic migration creates the table from scratch."""

from __future__ import annotations

import os
import subprocess
import sys

import sqlalchemy as sa
from sqlalchemy import inspect

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_alembic_upgrade_head_creates_table(tmp_path) -> None:
    database_path = tmp_path / "migration.db"
    url = "sqlite+pysqlite:///" + database_path.as_posix()
    env = {**os.environ, "DATABASE_URL": url}
    completed = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=PROJECT_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert completed.returncode == 0, completed.stderr
    assert "Running upgrade" in completed.stderr or "Running upgrade" in completed.stdout

    engine = sa.create_engine(url)
    inspector = inspect(engine)
    assert "sales_doc_templates" in inspector.get_table_names()
    columns = {column["name"] for column in inspector.get_columns("sales_doc_templates")}
    assert {"id", "org_id", "site_id", "type", "version", "status", "file_key",
            "variables_schema", "created_at", "created_by", "updated_at", "deleted_at"} <= columns
    indexes = {index["name"] for index in inspector.get_indexes("sales_doc_templates")}
    assert "ix_sales_doc_templates_type_status" in indexes

    # 0002 adds the operator directory used for authentication / authorisation.
    assert "operators" in inspector.get_table_names()
    operator_columns = {column["name"] for column in inspector.get_columns("operators")}
    assert {"operator_id", "role", "active", "org_id", "created_at", "deleted_at"} <= operator_columns

    # The migration is idempotent: a second upgrade is a no-op.
    again = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=PROJECT_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert again.returncode == 0, again.stderr
    engine.dispose()
