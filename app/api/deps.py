"""FastAPI dependencies shared by the HTTP layer."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from ..config import load_settings
from ..db import get_session
from ..models import Operator
from ..security import resolve_operator


def get_operator(
    request: Request,
    session: Annotated[Session, Depends(get_session)],
) -> Operator:
    """Authenticate the caller from the configured identity header.

    Production puts a gateway in front of the service; the gateway verifies the
    caller (session cookie / JWT) and injects a signed operator id. Locally the
    same header is used directly, gated by APP_TRUST_OPERATOR_HEADER.
    """
    settings = load_settings()
    raw = request.headers.get(settings.operator_header_name)
    return resolve_operator(session, raw, trusted=settings.trust_operator_header)
