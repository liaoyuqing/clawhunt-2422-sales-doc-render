"""FastAPI application entry point."""

from __future__ import annotations

import os
import threading
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .api import sales_docs
from .config import load_settings, require_operator_secret
from .services import convert
from .errors import (
    ConversionError,
    InvalidRenderRequest,
    OperatorForbidden,
    OperatorUnauthenticated,
    SalesDocError,
    StorageError,
    TemplateNotFound,
    TemplateRenderError,
    TemplateValidationError,
    TemplateVariableMissing,
)
from .services.quotes import QuoteNotFound


@asynccontextmanager
async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Optionally warm the shared LibreOffice profile in the background at boot.

    SOFFICE_PREWARM=1 makes the very first render as fast as the rest; it runs in
    a thread so it never delays readiness.
    """
    if os.environ.get("SOFFICE_PREWARM", "").strip() in ("1", "true", "True"):
        threading.Thread(target=convert.prewarm, name="soffice-prewarm", daemon=True).start()
    yield


def create_app() -> FastAPI:
    # Fail fast: no signed identity secret means no service. There is no demo mode
    # and no fallback secret, so a misconfigured deployment never accepts unsigned headers.
    require_operator_secret(load_settings())
    app = FastAPI(
        lifespan=_lifespan,
        title="Sales Document Rendering Service",
        version="1.0.0",
        description=(
            "Renders quote / contract / approval-record DOCX templates to PDF with "
            "LibreOffice headless and stores them in an S3 compatible object store."
        ),
    )
    app.include_router(sales_docs.router)

    @app.exception_handler(TemplateVariableMissing)
    async def _missing(request: Request, exc: TemplateVariableMissing) -> JSONResponse:
        return JSONResponse(status_code=422, content=exc.to_dict())

    @app.exception_handler(TemplateValidationError)
    async def _invalid(request: Request, exc: TemplateValidationError) -> JSONResponse:
        return JSONResponse(status_code=422, content=exc.to_dict())

    @app.exception_handler(TemplateNotFound)
    async def _not_found(request: Request, exc: TemplateNotFound) -> JSONResponse:
        return JSONResponse(status_code=404, content=exc.to_dict())

    @app.exception_handler(InvalidRenderRequest)
    async def _invalid_request(request: Request, exc: InvalidRenderRequest) -> JSONResponse:
        return JSONResponse(status_code=422, content=exc.to_dict())

    @app.exception_handler(OperatorUnauthenticated)
    async def _unauthenticated(request: Request, exc: OperatorUnauthenticated) -> JSONResponse:
        return JSONResponse(
            status_code=401,
            content=exc.to_dict(),
            headers={"WWW-Authenticate": 'Operator realm="sales-documents"'},
        )

    @app.exception_handler(OperatorForbidden)
    async def _forbidden(request: Request, exc: OperatorForbidden) -> JSONResponse:
        return JSONResponse(status_code=403, content=exc.to_dict())

    @app.exception_handler(QuoteNotFound)
    async def _quote_not_found(request: Request, exc: QuoteNotFound) -> JSONResponse:
        return JSONResponse(status_code=404, content=exc.to_dict())

    @app.exception_handler(StorageError)
    async def _storage(request: Request, exc: StorageError) -> JSONResponse:
        return JSONResponse(status_code=500, content={"code": exc.code, "message": str(exc)})

    @app.exception_handler(ConversionError)
    async def _conversion(request: Request, exc: ConversionError) -> JSONResponse:
        return JSONResponse(status_code=500, content={"code": exc.code, "message": str(exc)})

    @app.exception_handler(TemplateRenderError)
    async def _render(request: Request, exc: TemplateRenderError) -> JSONResponse:
        return JSONResponse(status_code=500, content={"code": exc.code, "message": str(exc)})

    @app.exception_handler(SalesDocError)
    async def _generic(request: Request, exc: SalesDocError) -> JSONResponse:
        return JSONResponse(status_code=400, content={"code": exc.code, "message": str(exc)})

    @app.get("/healthz", tags=["ops"])
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
