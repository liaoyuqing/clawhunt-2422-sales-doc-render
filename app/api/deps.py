"""FastAPI dependencies shared by the HTTP layer."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from ..config import (
    OPERATOR_ID_HEADER,
    OPERATOR_SIGNATURE_HEADER,
    OPERATOR_TIMESTAMP_HEADER,
    load_settings,
)
from ..db import get_session
from ..models import Operator
from ..security import resolve_operator


async def get_operator(
    request: Request,
    session: Annotated[Session, Depends(get_session)],
) -> Operator:
    """Verify the signed identity headers and authorise the caller.

    The canonical string covers method, path and the SHA-256 of the request body,
    so a signature cannot be replayed against another route or payload.
    """
    settings = load_settings()
    body = await request.body()
    # Sign the raw request target so percent-encoded paths are covered exactly
    # as they were sent (request.url.path would already be decoded).
    raw_path = request.scope.get("raw_path")
    path = raw_path.decode("latin-1") if isinstance(raw_path, (bytes, bytearray)) else request.url.path
    return resolve_operator(
        session,
        operator_id=request.headers.get(OPERATOR_ID_HEADER),
        signature=request.headers.get(OPERATOR_SIGNATURE_HEADER),
        timestamp=request.headers.get(OPERATOR_TIMESTAMP_HEADER),
        method=request.method,
        path=path,
        body=body,
        secret=settings.operator_hmac_secret,
    )
