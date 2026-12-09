"""AC3: the outward quote PDF never contains internal pricing words."""

from __future__ import annotations

import hashlib

from tests.conftest import QUOTE_PDF_PATH, read_pdf_text, signed_headers

INTERNAL_WORDS = ("底价", "让利", "审批")
INTERNAL_VALUES = ("10,200.00", "68,800.00", "8.5%")


def test_quote_pdf_endpoint(client, soffice) -> None:
    response = client.get(QUOTE_PDF_PATH, headers=signed_headers("sales_01"))
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "application/pdf"
    body = response.content
    assert body.startswith(b"%PDF")
    assert response.headers["x-document-sha256"] == hashlib.sha256(body).hexdigest()
    assert int(response.headers["x-document-page-count"]) >= 1
    assert "quote-YS-2026-0001.pdf" in response.headers["content-disposition"]

    text, tool = read_pdf_text(body)
    assert tool in ("pdftotext", "pymupdf")
    assert "报价单" in text
    assert "独立办公室" in text
    assert "12,800.00" in text
    assert "441,600.00" in text
    assert "25,600.00" in text

    for word in INTERNAL_WORDS:
        assert word not in text, f"internal word leaked into the quote PDF: {word}"
    for value in INTERNAL_VALUES:
        assert value not in text, f"internal value leaked into the quote PDF: {value}"


def test_quote_pdf_contains_only_allow_listed_fields() -> None:
    from app.services.quotes import get_quote, quote_to_context

    context = quote_to_context(get_quote("Q-2026-0002"))
    forbidden = {"floor_price_cents", "discount_rate_bps", "approval_note", "internal_margin_cents"}
    assert forbidden.isdisjoint(context)
    assert set(context) == {
        "quote_no",
        "quote_date",
        "customer_name",
        "project_name",
        "issuer",
        "items",
        "lease_months",
        "free_months",
        "contract_total_cents",
        "deposit_cents",
    }


def test_unknown_quote_returns_404(client, soffice) -> None:
    path = "/api/sales/quotes/Q-9999-9999/pdf"
    response = client.get(path, headers=signed_headers(path=path))
    assert response.status_code == 404
    assert response.json()["code"] == "E_QUOTE_NOT_FOUND"


def test_healthz(client) -> None:
    assert client.get("/healthz").json() == {"status": "ok"}
