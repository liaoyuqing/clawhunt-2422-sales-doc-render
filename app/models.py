"""SQLAlchemy 2 models for the sales document templates."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Index,
    Integer,
    JSON,
    String,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from .config import ALLOWED_OPERATOR_ROLES, ALLOWED_TEMPLATE_STATUSES, ALLOWED_TEMPLATE_TYPES


class Base(DeclarativeBase):
    pass


class AuditMixin:
    """Columns shared by every business table of the platform."""

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False, index=True)
    site_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )


_TYPES_SQL = ", ".join(f"'{value}'" for value in ALLOWED_TEMPLATE_TYPES)
_STATUSES_SQL = ", ".join(f"'{value}'" for value in ALLOWED_TEMPLATE_STATUSES)
_ROLES_SQL = ", ".join(f"'{value}'" for value in ALLOWED_OPERATOR_ROLES)


class SalesDocTemplate(Base, AuditMixin):
    """A versioned docx template (docxtpl placeholders) plus its variable schema."""

    __tablename__ = "sales_doc_templates"
    __table_args__ = (
        CheckConstraint(f"type in ({_TYPES_SQL})", name="ck_sales_doc_templates_type"),
        CheckConstraint(f"status in ({_STATUSES_SQL})", name="ck_sales_doc_templates_status"),
        UniqueConstraint("type", "version", name="uq_sales_doc_templates_type_version"),
        Index("ix_sales_doc_templates_type_status", "type", "status"),
    )

    template_type: Mapped[str] = mapped_column("type", String(32), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="draft")
    file_key: Mapped[str] = mapped_column(String(512), nullable=False)
    variables_schema: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return f"<SalesDocTemplate {self.template_type}@v{self.version} {self.status}>"


class Operator(Base, AuditMixin):
    """A back office operator allowed to read sales documents.

    The identity header (X-Operator-Id) is only a transport: the row below is the
    authority for whether the operator exists, is active and may read quotes.
    """

    __tablename__ = "operators"
    __table_args__ = (
        CheckConstraint(f"role in ({_ROLES_SQL})", name="ck_operators_role"),
        UniqueConstraint("operator_id", name="uq_operators_operator_id"),
        Index("ix_operators_role_active", "role", "active"),
    )

    operator_id: Mapped[str] = mapped_column(String(32), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False, default="viewer")
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    display_name: Mapped[str | None] = mapped_column(String(128), nullable=True)

    def __repr__(self) -> str:  # pragma: no cover - debug helper
        return f"<Operator {self.operator_id} {self.role} active={self.active}>"
