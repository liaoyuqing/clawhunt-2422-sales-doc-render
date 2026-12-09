"""Operator identity and authorisation rules.

The HTTP header only *transports* an identity (X-Operator-Id). The database row
is the authority: unknown, inactive or unprivileged operators are rejected here,
so a stale or tampered header can never read another sales rep's quote.
"""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import SALES_OPERATOR_ROLES
from .errors import InvalidRenderRequest, OperatorForbidden, OperatorUnauthenticated
from .models import Operator

OPERATOR_ID_PATTERN = re.compile(r"^[a-z0-9_]{3,32}$")
# Server generated object keys only: sales-docs/<org uuid>/<type>/v<n>/<hex>.pdf
DOCUMENT_KEY_PATTERN = re.compile(
    r"^sales-docs/[0-9a-fA-F-]{36}/(?:quote|contract|approval_record)/v[0-9]{1,3}/[0-9a-f]{32}\.pdf$"
)
SALES_ROLES = frozenset(SALES_OPERATOR_ROLES)


def normalize_operator_id(raw: str | None) -> str | None:
    if not isinstance(raw, str):
        return None
    return raw.strip() or None


def resolve_operator(session: Session, raw: str | None, *, trusted: bool) -> Operator:
    """Return the authenticated operator or raise 401 / 403.

    Args:
        session: database session used for the lookup.
        raw: value of the operator identity header (may be absent).
        trusted: whether this deployment accepts the header as identity.
    """
    if not trusted:
        raise OperatorUnauthenticated(
            "header based operator identity is disabled (APP_TRUST_OPERATOR_HEADER=0)"
        )
    operator_id = normalize_operator_id(raw)
    if operator_id is None:
        raise OperatorUnauthenticated()
    if OPERATOR_ID_PATTERN.fullmatch(operator_id) is None:
        raise OperatorUnauthenticated("operator identity header is missing or malformed")
    operator = session.scalars(
        select(Operator).where(
            Operator.operator_id == operator_id,
            Operator.deleted_at.is_(None),
        )
    ).first()
    if operator is None:
        raise OperatorForbidden("operator is not provisioned")
    if not operator.active:
        raise OperatorForbidden("operator is disabled")
    return operator


def ensure_sales_role(operator: Operator) -> None:
    if operator.role not in SALES_ROLES:
        raise OperatorForbidden(
            f"operator role {operator.role!r} may not read sales documents"
        )


def ensure_quote_access(operator: Operator, quote: Any) -> None:
    """Authorise one operator for one quote: role, organisation and ownership."""
    ensure_sales_role(operator)
    if str(operator.org_id) != str(quote.org_id):
        raise OperatorForbidden("operator and quote belong to different organisations")
    if operator.role == "sales" and operator.operator_id != quote.owner_operator_id:
        raise OperatorForbidden("quote belongs to another sales operator")


def ensure_document_key(operator: Operator, file_key: str) -> None:
    """Only server generated keys inside the operator's own organisation may be read."""
    ensure_sales_role(operator)
    if DOCUMENT_KEY_PATTERN.fullmatch(file_key or "") is None:
        raise InvalidRenderRequest(["file_key must be a server generated document key"])
    org_segment = file_key.split("/", 2)[1]
    if org_segment.lower() != str(operator.org_id).lower():
        raise OperatorForbidden("document belongs to another organisation")
