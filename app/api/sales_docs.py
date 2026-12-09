"""Sales document HTTP endpoints.

Every endpoint requires an authenticated operator (X-Operator-Id resolved
against the operators table) and rejects malformed identifiers before any
document work happens.  The object store key is always generated server side.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from ..db import get_session
from ..errors import OperatorForbidden, SalesDocError
from ..models import Operator
from ..security import ensure_document_key, ensure_quote_access
from ..services.quotes import get_quote, quote_to_context
from ..services.render import render_document
from ..services.storage import build_store
from .deps import get_operator

router = APIRouter(prefix="/api/sales", tags=["sales-documents"])

# Quote ids and document keys are opaque identifiers: anything else is a 422.
QUOTE_ID_PATTERN = r"^[A-Za-z0-9_-]{1,64}$"


@router.get(
    "/quotes/{quote_id}/pdf",
    response_class=Response,
    responses={
        200: {"content": {"application/pdf": {}}, "description": "Rendered outward quote PDF"},
        401: {"description": "Missing or malformed operator identity"},
        403: {"description": "Operator may not read this quote"},
        404: {"description": "Quote not found"},
        422: {"description": "Invalid quote id, template variables missing or invalid"},
    },
)
def get_quote_pdf(
    quote_id: Annotated[
        str,
        Path(
            pattern=QUOTE_ID_PATTERN,
            description="Quote id: letters, digits, underscore or hyphen (max 64).",
        ),
    ],
    operator: Annotated[Operator, Depends(get_operator)],
    template_version: Annotated[int | None, Query(ge=1, le=999)] = None,
    session: Session = Depends(get_session),
) -> Response:
    """Render the outward facing quote PDF for one quote.

    The context is an allow-list built by quote_to_context(); floor price,
    discount rate and approval data are never passed to the template.
    """
    quote = get_quote(quote_id)
    ensure_quote_access(operator, quote)
    context = quote_to_context(quote)
    result = render_document(
        "quote",
        template_version,
        context,
        session=session,
        org_id=quote.org_id,
    )
    store = build_store()
    pdf_bytes = store.get(result["file_key"])
    filename = f"quote-{quote.quote_no}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{filename}"',
            "X-Document-File-Key": result["file_key"],
            "X-Document-Sha256": result["sha256"],
            "X-Document-Page-Count": str(result["page_count"]),
            "Cache-Control": "no-store",
        },
    )


@router.get("/documents/{file_key:path}", response_class=Response)
def get_document(
    file_key: str,
    operator: Annotated[Operator, Depends(get_operator)],
) -> Response:
    """Stream one stored PDF by its server generated key.

    The key pattern is enforced (no traversal, no foreign paths) and the org
    segment must match the operator's organisation.
    """
    ensure_document_key(operator, file_key)
    store = build_store()
    if not store.exists(file_key):
        raise SalesDocError(f"document not found: {file_key}")
    return Response(
        content=store.get(file_key),
        media_type="application/pdf",
        headers={"Content-Disposition": "inline"},
    )
