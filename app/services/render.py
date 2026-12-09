"""The shared document rendering pipeline.

render_document(template_type, template_version, context) renders one docx
template to PDF and stores the result:

    validate context against variables_schema
    -> fill docxtpl placeholders
    -> (draft contract only) add the "草稿" watermark
    -> convert with LibreOffice headless inside this deployment
    -> upload to the object store
    -> return file_key / sha256 / page_count
"""

from __future__ import annotations

import hashlib
import logging
import shutil
import tempfile
import uuid
from pathlib import Path
from typing import Any

from docxtpl import DocxTemplate
from jinja2 import Environment
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import ALLOWED_TEMPLATE_TYPES, Settings, load_settings
from ..db import session_scope
from ..errors import InvalidRenderRequest, TemplateNotFound, TemplateRenderError
from ..models import SalesDocTemplate
from ..validation import validate_context, validate_render_request
from .amount import format_cents, to_chinese_upper
from .convert import convert_docx_to_pdf, pdf_page_count
from .storage import ObjectStore, build_store
from .watermark import add_draft_watermark

logger = logging.getLogger(__name__)


def build_jinja_env() -> Environment:
    """Jinja environment exposing the formatting filters used inside templates."""
    env = Environment(autoescape=False, keep_trailing_newline=True)
    env.filters["money"] = lambda value: format_cents(int(value))
    env.filters["rmb_upper"] = lambda value: to_chinese_upper(int(value))
    return env


def _xml_safe(value: Any) -> Any:
    """Escape XML special characters so untrusted context cannot break the docx."""
    if isinstance(value, str):
        return (
            value.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
        )
    if isinstance(value, dict):
        return {key: _xml_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_xml_safe(item) for item in value]
    return value


def load_template(
    session: Session, template_type: str, version: int | None = None
) -> SalesDocTemplate:
    """Load one template row: an explicit version, or the latest active version."""
    if template_type not in ALLOWED_TEMPLATE_TYPES:
        raise InvalidRenderRequest(
            [f"template_type must be one of {list(ALLOWED_TEMPLATE_TYPES)}: got {template_type!r}"]
        )
    statement = select(SalesDocTemplate).where(
        SalesDocTemplate.template_type == template_type,
        SalesDocTemplate.deleted_at.is_(None),
    )
    if version is None:
        statement = statement.where(SalesDocTemplate.status == "active")
    else:
        statement = statement.where(SalesDocTemplate.version == version)
    statement = statement.order_by(SalesDocTemplate.version.desc()).limit(1)
    template = session.scalars(statement).first()
    if template is None:
        raise TemplateNotFound(template_type, version)
    return template


def _object_key(org_id: str, template: SalesDocTemplate) -> str:
    return (
        f"sales-docs/{org_id}/{template.template_type}/v{template.version}/"
        f"{uuid.uuid4().hex}.pdf"
    )


def _render_with_template(
    template: SalesDocTemplate,
    context: dict[str, Any],
    store: ObjectStore,
    org_id: str,
    settings: Settings,
) -> dict[str, Any]:
    validate_context(template.template_type, template.version, template.variables_schema or {}, context)

    template_bytes = store.get(template.file_key)
    workdir = Path(tempfile.mkdtemp(prefix="salesdoc-"))
    try:
        source_path = workdir / "template.docx"
        source_path.write_bytes(template_bytes)
        rendered_path = workdir / "rendered.docx"
        try:
            document = DocxTemplate(str(source_path))
            document.render(_xml_safe(context), build_jinja_env())
            document.save(str(rendered_path))
        except Exception as exc:
            raise TemplateRenderError(
                f"failed to fill template {template.template_type}@{template.version}: {exc}"
            ) from exc

        if template.template_type == "contract" and template.status == "draft":
            add_draft_watermark(rendered_path)
            logger.info("draft watermark applied to contract v%s", template.version)

        pdf_path = convert_docx_to_pdf(
            rendered_path,
            workdir,
            soffice_binary=settings.soffice_binary,
            timeout_seconds=settings.soffice_timeout_seconds,
        )
        pdf_bytes = pdf_path.read_bytes()
        digest = hashlib.sha256(pdf_bytes).hexdigest()
        page_count = pdf_page_count(pdf_path)

        key = _object_key(org_id, template)
        store.put(key, pdf_bytes, "application/pdf")
        logger.info(
            "rendered %s@v%s -> %s (%s pages, sha256=%s)",
            template.template_type,
            template.version,
            key,
            page_count,
            digest,
        )
        return {"file_key": key, "sha256": digest, "page_count": page_count}
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


def render_document(
    template_type: str,
    template_version: int | None,
    context: dict[str, Any],
    *,
    session: Session | None = None,
    store: ObjectStore | None = None,
    org_id: str | None = None,
) -> dict[str, Any]:
    """Render a template to PDF and store it.

    Args:
        template_type: quote / contract / approval_record.
        template_version: explicit version, or None for the active one.
        context: values used to fill the docxtpl placeholders.
        session: optional SQLAlchemy session (the service opens its own otherwise).
        store: optional object store (defaults to the environment configured one).
        org_id: owning organisation, used as the storage namespace.

    Returns:
        {"file_key": str, "sha256": str, "page_count": int}
    """
    settings = load_settings()
    validate_render_request(
        template_type, template_version, context, ALLOWED_TEMPLATE_TYPES
    )
    store = store or build_store(settings)
    namespace = str(org_id or settings.default_org_id)

    if session is not None:
        template = load_template(session, template_type, template_version)
        return _render_with_template(template, context, store, namespace, settings)

    with session_scope() as own_session:
        template = load_template(own_session, template_type, template_version)
    return _render_with_template(template, context, store, namespace, settings)
