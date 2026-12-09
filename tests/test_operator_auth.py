"""Operator authentication, authorisation and input validation (defect fix).

Covers the two findings of the platform safety review:
  * identity came from a custom header with no auth check at all;
  * the quote id path parameter was not validated.
"""

from __future__ import annotations

import pytest

from app.errors import InvalidRenderRequest
from app.security import OPERATOR_ID_PATTERN, ensure_document_key, ensure_quote_access

QUOTE_URL = "/api/sales/quotes/Q-2026-0001/pdf"


def _headers(operator_id: str) -> dict[str, str]:
    return {"X-Operator-Id": operator_id}


def test_missing_identity_is_401(client) -> None:
    response = client.get(QUOTE_URL)
    assert response.status_code == 401
    assert response.json()["code"] == "E_OPERATOR_UNAUTHENTICATED"
    assert response.headers["www-authenticate"].startswith("Operator")


@pytest.mark.parametrize("raw", ["", "   ", "Bad-Id", "ab", "has space", "x" * 33, "sales.01"])
def test_malformed_identity_is_401(client, raw: str) -> None:
    response = client.get(QUOTE_URL, headers=_headers(raw))
    assert response.status_code == 401, response.text
    assert OPERATOR_ID_PATTERN.fullmatch(raw) is None or not raw.strip()


def test_unknown_operator_is_403(client) -> None:
    response = client.get(QUOTE_URL, headers=_headers("sales_99"))
    assert response.status_code == 403
    assert response.json()["code"] == "E_OPERATOR_FORBIDDEN"


def test_disabled_operator_is_403(client) -> None:
    response = client.get(QUOTE_URL, headers=_headers("sales_09"))
    assert response.status_code == 403
    assert "disabled" in response.json()["message"]


def test_viewer_role_is_403(client) -> None:
    response = client.get(QUOTE_URL, headers=_headers("auditor_01"))
    assert response.status_code == 403
    assert "role" in response.json()["message"]


def test_sales_may_not_read_another_operators_quote(client) -> None:
    response = client.get(QUOTE_URL, headers=_headers("sales_02"))
    assert response.status_code == 403
    assert "another sales operator" in response.json()["message"]


def test_sales_lead_may_read_any_quote_in_the_org(client, soffice) -> None:
    response = client.get(QUOTE_URL, headers=_headers("sales_lead_01"))
    assert response.status_code == 200, response.text
    assert response.content.startswith(b"%PDF")


def test_owner_may_read_own_quote(client, soffice) -> None:
    response = client.get(QUOTE_URL, headers=_headers("sales_01"))
    assert response.status_code == 200, response.text
    assert response.headers["x-document-file-key"].startswith("sales-docs/")


@pytest.mark.parametrize("quote_id", ["Q-2026-0001!", "a" * 65, "quote%20id", "Q;DROP"])
def test_invalid_quote_id_is_422(client, quote_id: str) -> None:
    response = client.get(f"/api/sales/quotes/{quote_id}/pdf", headers=_headers("sales_01"))
    assert response.status_code == 422, response.text


def test_invalid_template_version_query_is_422(client) -> None:
    response = client.get(QUOTE_URL, params={"template_version": "abc"}, headers=_headers("sales_01"))
    assert response.status_code == 422
    response = client.get(QUOTE_URL, params={"template_version": 0}, headers=_headers("sales_01"))
    assert response.status_code == 422


def test_trusted_header_can_be_switched_off(client, monkeypatch) -> None:
    monkeypatch.setenv("APP_TRUST_OPERATOR_HEADER", "0")
    response = client.get(QUOTE_URL, headers=_headers("sales_01"))
    assert response.status_code == 401
    assert "APP_TRUST_OPERATOR_HEADER" in response.json()["message"]


def test_document_endpoint_requires_identity_and_server_generated_keys(client) -> None:
    key = "sales-docs/11111111-1111-4111-8111-111111111111/quote/v1/" + "a" * 32 + ".pdf"
    assert client.get(f"/api/sales/documents/{key}").status_code == 401
    traversal = "sales-docs/../secrets.txt"
    response = client.get(f"/api/sales/documents/{traversal}", headers=_headers("sales_01"))
    assert response.status_code in (403, 404, 422), response.text
    foreign = "sales-docs/22222222-2222-4222-8222-222222222222/quote/v1/" + "b" * 32 + ".pdf"
    response = client.get(f"/api/sales/documents/{foreign}", headers=_headers("sales_01"))
    assert response.status_code == 403


def test_quote_access_checks_role_before_ownership(seeded) -> None:
    class Quote:
        org_id = "11111111-1111-4111-8111-111111111111"
        owner_operator_id = "sales_01"

    class Operator:
        role = "viewer"
        org_id = "11111111-1111-4111-8111-111111111111"
        operator_id = "auditor_01"

    with pytest.raises(Exception) as excinfo:
        ensure_quote_access(Operator(), Quote())
    assert "role" in str(excinfo.value)


def test_document_key_must_be_server_generated(seeded) -> None:
    class Operator:
        role = "sales"
        org_id = "11111111-1111-4111-8111-111111111111"
        operator_id = "sales_01"

    with pytest.raises(InvalidRenderRequest):
        ensure_document_key(Operator(), "../../etc/passwd")
