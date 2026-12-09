"""Sales document HTTP endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from ..db import get_session
from ..errors import SalesDocError
from ..services.quotes import get_quote, quote_to_context
from ..services.render import render_document
from ..services.storage import build_store

router = APIRouter(prefix="/api/sales", tags=["sales-documents"])


@router.get(
    "/quotes/{quote_id}/pdf",
    response_class=Response,
    responses={
        200: {"content": {"application/pdf": {}}, "description": "Rendered outward quote PDF"},
        404: {"description": "Quote not found"},
        422: {"description": "Template variables missing or invalid"},
    },
)
def get_quote_pdf(
    quote_id: str,
    template_version: int | None = Query(default=None, ge=1, le=999),
    session: Session = Depends(get_session),
) -> Response:
    """Render the outward facing quote PDF for one quote.

    The context is an allow-list built by quote_to_context(); floor price,
    discount rate and approval data are never passed to the template.
    """
    quote = get_quote(quote_id)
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
def get_document(file_key: str) -> Response:  # pragma: no cover - convenience endpoint
    """Stream a stored PDF by its object key (used by internal workbenches)."""
    store = build_store()
    if not store.exists(file_key):
        raise SalesDocError(f"document not found: {file_key}")
    return Response(
        content=store.get(file_key),
        media_type="application/pdf",
        headers={"Content-Disposition": "inline"},
    )
