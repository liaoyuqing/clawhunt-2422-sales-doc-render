"""Operator identity: signed headers plus database backed authorisation.

The service accepts no unsigned identity claim.  Every request must carry
X-Operator-Id, X-Operator-Signature and X-Operator-Timestamp; the signature is
HMAC-SHA256 over a canonical request line and the timestamp must stay inside a
\u00b1300s window.  Replays inside that window are rejected as well.  Only after
the signature verifies is the operators row consulted, so an unknown, disabled
or unprivileged operator always ends in 403 and never reaches business code.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import threading
import time
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import (
    OPERATOR_ID_HEADER,
    OPERATOR_SIGNATURE_HEADER,
    OPERATOR_SIGNATURE_SKEW_SECONDS,
    OPERATOR_TIMESTAMP_HEADER,
    SALES_OPERATOR_ROLES,
)
from .errors import InvalidRenderRequest, OperatorForbidden, OperatorUnauthenticated
from .models import Operator

OPERATOR_ID_PATTERN = re.compile(r"^[a-z0-9_]{3,32}$")
SIGNATURE_PATTERN = re.compile(r"^[0-9a-f]{64}$")
# Server generated object keys only: sales-docs/<org uuid>/<type>/v<n>/<hex>.pdf
DOCUMENT_KEY_PATTERN = re.compile(
    r"^sales-docs/[0-9a-fA-F-]{36}/(?:quote|contract|approval_record)/v[0-9]{1,3}/[0-9a-f]{32}\.pdf$"
)
SALES_ROLES = frozenset(SALES_OPERATOR_ROLES)

_REPLAY_LOCK = threading.Lock()
# signature -> expiry (unix seconds); a bounded, self pruning in-process window.
_REPLAY_SEEN: dict[str, float] = {}


def body_sha256(body: bytes | None) -> str:
    return hashlib.sha256(body or b"").hexdigest()


def canonical_request(
    operator_id: str,
    timestamp: int | str,
    method: str,
    path: str,
    body: bytes | None = b"",
) -> str:
    """Canonical string signed by the caller (gateway) and verified here."""
    return "\n".join(
        [operator_id, str(timestamp), (method or "").upper(), path or "", body_sha256(body)]
    )


def compute_signature(
    secret: str,
    operator_id: str,
    timestamp: int | str,
    method: str,
    path: str,
    body: bytes | None = b"",
) -> str:
    """HMAC-SHA256(secret, canonical_request) as lower case hex."""
    message = canonical_request(operator_id, timestamp, method, path, body)
    return hmac.new(secret.encode("utf-8"), message.encode("utf-8"), hashlib.sha256).hexdigest()


def reset_signature_replay_cache() -> None:
    """Test hook: forget every signature remembered by the replay window."""
    with _REPLAY_LOCK:
        _REPLAY_SEEN.clear()


def _remember_signature(signature: str, expires_at: float, now: float) -> bool:
    """Register a signature; return False when it is a replay inside the window."""
    with _REPLAY_LOCK:
        for key in [k for k, exp in _REPLAY_SEEN.items() if exp <= now]:
            _REPLAY_SEEN.pop(key, None)
        if _REPLAY_SEEN.get(signature, 0.0) > now:
            return False
        _REPLAY_SEEN[signature] = expires_at
        return True


def normalize_operator_id(raw: str | None) -> str | None:
    if not isinstance(raw, str):
        return None
    return raw.strip() or None


def verify_operator_signature(
    secret: str,
    *,
    operator_id: str | None,
    signature: str | None,
    timestamp: str | None,
    method: str,
    path: str,
    body: bytes | None = b"",
    now: float | None = None,
) -> str:
    """Verify the signed identity headers; raise 401 on every failure mode.

    There is no bypass: a missing secret is a programming/configuration error
    (the application refuses to start), and no header combination is accepted
    without a valid signature.
    """
    if not secret:
        raise RuntimeError(
            "APP_OPERATOR_HMAC_SECRET is not configured; unsigned operator identities are refused"
        )
    operator = normalize_operator_id(operator_id)
    signature = (signature or "").strip().lower()
    timestamp = (timestamp or "").strip()
    if not operator or not signature or not timestamp:
        raise OperatorUnauthenticated(
            "identity headers are incomplete: X-Operator-Id, X-Operator-Signature and "
            "X-Operator-Timestamp are all required"
        )
    if OPERATOR_ID_PATTERN.fullmatch(operator) is None or SIGNATURE_PATTERN.fullmatch(signature) is None:
        raise OperatorUnauthenticated("operator identity or signature is malformed")
    try:
        issued_at = int(timestamp)
    except ValueError as exc:
        raise OperatorUnauthenticated("operator timestamp is not a unix epoch second") from exc
    current = time.time() if now is None else now
    if abs(current - issued_at) > OPERATOR_SIGNATURE_SKEW_SECONDS:
        raise OperatorUnauthenticated(
            f"operator timestamp is outside the allowed +/-{OPERATOR_SIGNATURE_SKEW_SECONDS}s window"
        )
    expected = compute_signature(secret, operator, issued_at, method, path, body)
    if not hmac.compare_digest(expected, signature):
        raise OperatorUnauthenticated("operator signature does not match the request")
    if not _remember_signature(signature, issued_at + OPERATOR_SIGNATURE_SKEW_SECONDS, current):
        raise OperatorUnauthenticated(
            f"operator signature was already used inside the {OPERATOR_SIGNATURE_SKEW_SECONDS}s replay window"
        )
    return operator


def resolve_operator(
    session: Session,
    *,
    operator_id: str | None,
    signature: str | None,
    timestamp: str | None,
    method: str,
    path: str,
    body: bytes | None = b"",
    secret: str,
    now: float | None = None,
) -> Operator:
    """Authenticate (signature) and then authorise (database row) the caller."""
    operator_id = verify_operator_signature(
        secret,
        operator_id=operator_id,
        signature=signature,
        timestamp=timestamp,
        method=method,
        path=path,
        body=body,
        now=now,
    )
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
        raise OperatorForbidden(f"operator role {operator.role!r} may not read sales documents")


def ensure_quote_access(operator: Operator, quote: Any) -> None:
    """Authorise one operator for one quote: role, organisation and ownership."""
    ensure_sales_role(operator)
    if str(operator.org_id) != str(quote.org_id):
        raise OperatorForbidden("operator and quote belong to different organisations")
    if operator.role == "sales" and operator.operator_id != quote.owner_operator_id:
        raise OperatorForbidden("quote belongs to another sales operator")


def ensure_document_key(operator: Operator, file_key: str) -> None:
    """Only server generated keys inside the operator own organisation may be read."""
    ensure_sales_role(operator)
    if DOCUMENT_KEY_PATTERN.fullmatch(file_key or "") is None:
        raise InvalidRenderRequest(["file_key must be a server generated document key"])
    org_segment = file_key.split("/", 2)[1]
    if org_segment.lower() != str(operator.org_id).lower():
        raise OperatorForbidden("document belongs to another organisation")
