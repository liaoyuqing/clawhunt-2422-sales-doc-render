"""Operator authentication (signed headers), authorisation and input validation.

Fixes the platform safety findings: identity used to arrive in a custom header
with no authentication and the quote id path parameter was not validated.  The
current contract is: signed headers are mandatory (401 on any failure), the
operators row decides authorisation (403), and every identifier is validated
(422) before any document work happens.
"""

from __future__ import annotations

import time

import pytest

from app.errors import InvalidRenderRequest
from app.security import OPERATOR_ID_PATTERN, ensure_document_key, ensure_quote_access
from tests.conftest import QUOTE_PDF_PATH, TEST_SECRET, signed_headers


def test_unsigned_identity_is_401(client) -> None:
    response = client.get(QUOTE_PDF_PATH)
    assert response.status_code == 401
    assert response.json()["code"] == "E_OPERATOR_UNAUTHENTICATED"
    assert response.headers["www-authenticate"].startswith("Operator")


def test_identity_without_signature_is_401(client) -> None:
    headers = signed_headers()
    headers.pop("X-Operator-Signature")
    response = client.get(QUOTE_PDF_PATH, headers=headers)
    assert response.status_code == 401
    assert "incomplete" in response.json()["message"]


def test_identity_without_timestamp_is_401(client) -> None:
    headers = signed_headers()
    headers.pop("X-Operator-Timestamp")
    response = client.get(QUOTE_PDF_PATH, headers=headers)
    assert response.status_code == 401


def test_wrong_signature_is_401(client) -> None:
    headers = signed_headers(secret="a-different-secret")
    response = client.get(QUOTE_PDF_PATH, headers=headers)
    assert response.status_code == 401
    assert "signature" in response.json()["message"]


def test_signature_bound_to_path_is_401_elsewhere(client) -> None:
    headers = signed_headers(method="GET", path="/api/sales/quotes/Q-2026-0002/pdf")
    response = client.get(QUOTE_PDF_PATH, headers=headers)
    assert response.status_code == 401


def test_expired_timestamp_is_401(client) -> None:
    headers = signed_headers(timestamp=int(time.time()) - 400)
    response = client.get(QUOTE_PDF_PATH, headers=headers)
    assert response.status_code == 401
    assert "window" in response.json()["message"]


def test_future_timestamp_is_401(client) -> None:
    headers = signed_headers(timestamp=int(time.time()) + 400)
    response = client.get(QUOTE_PDF_PATH, headers=headers)
    assert response.status_code == 401


def test_replayed_signature_is_401(client) -> None:
    headers = signed_headers()
    first = client.get(QUOTE_PDF_PATH, headers=headers)
    assert first.status_code != 401, first.text
    second = client.get(QUOTE_PDF_PATH, headers=dict(headers))
    assert second.status_code == 401
    assert "replay" in second.json()["message"]


@pytest.mark.parametrize("raw", ["", "   ", "Bad-Id", "ab", "has space", "x" * 33, "sales.01"])
def test_malformed_identity_is_401(client, raw: str) -> None:
    headers = signed_headers(raw, path=QUOTE_PDF_PATH)
    response = client.get(QUOTE_PDF_PATH, headers=headers)
    assert response.status_code == 401, response.text
    assert OPERATOR_ID_PATTERN.fullmatch(raw) is None or not raw.strip()


def test_malformed_signature_hex_is_401(client) -> None:
    headers = signed_headers()
    headers["X-Operator-Signature"] = "zz" * 32
    response = client.get(QUOTE_PDF_PATH, headers=headers)
    assert response.status_code == 401


def test_malformed_timestamp_is_401(client) -> None:
    headers = signed_headers()
    headers["X-Operator-Timestamp"] = "not-a-number"
    response = client.get(QUOTE_PDF_PATH, headers=headers)
    assert response.status_code == 401


def test_unknown_operator_is_403(client) -> None:
    response = client.get(QUOTE_PDF_PATH, headers=signed_headers("sales_99"))
    assert response.status_code == 403
    assert response.json()["code"] == "E_OPERATOR_FORBIDDEN"


def test_disabled_operator_is_403(client) -> None:
    response = client.get(QUOTE_PDF_PATH, headers=signed_headers("sales_09"))
    assert response.status_code == 403
    assert "disabled" in response.json()["message"]


def test_viewer_role_is_403(client) -> None:
    response = client.get(QUOTE_PDF_PATH, headers=signed_headers("auditor_01"))
    assert response.status_code == 403
    assert "role" in response.json()["message"]


def test_sales_may_not_read_another_operators_quote(client) -> None:
    response = client.get(QUOTE_PDF_PATH, headers=signed_headers("sales_02"))
    assert response.status_code == 403
    assert "another sales operator" in response.json()["message"]


def test_sales_lead_may_read_any_quote_in_the_org(client, soffice) -> None:
    response = client.get(QUOTE_PDF_PATH, headers=signed_headers("sales_lead_01"))
    assert response.status_code == 200, response.text
    assert response.content.startswith(b"%PDF")


def test_owner_may_read_own_quote(client, soffice) -> None:
    response = client.get(QUOTE_PDF_PATH, headers=signed_headers("sales_01"))
    assert response.status_code == 200, response.text
    assert response.headers["x-document-file-key"].startswith("sales-docs/")


@pytest.mark.parametrize("quote_id", ["Q-2026-0001!", "a" * 65, "quote%20id", "Q;DROP"])
def test_invalid_quote_id_is_422(client, quote_id: str) -> None:
    path = f"/api/sales/quotes/{quote_id}/pdf"
    response = client.get(path, headers=signed_headers(path=path))
    assert response.status_code == 422, response.text


def test_invalid_template_version_query_is_422(client) -> None:
    # Distinct timestamps: one signature may only be used once inside the window.
    bad_type = client.get(
        QUOTE_PDF_PATH, params={"template_version": "abc"}, headers=signed_headers(timestamp=int(time.time()) - 30)
    )
    assert bad_type.status_code == 422
    out_of_range = client.get(
        QUOTE_PDF_PATH, params={"template_version": 0}, headers=signed_headers(timestamp=int(time.time()) - 60)
    )
    assert out_of_range.status_code == 422


def test_no_signature_bypass_switch_exists(client, monkeypatch) -> None:
    """The removed trust switch must stay removed: no env value skips the signature."""
    for name in ("APP_TRUST_OPERATOR_HEADER", "APP_TRUST_HEADER", "AUTH_DISABLED"):
        monkeypatch.setenv(name, "1")
    response = client.get(QUOTE_PDF_PATH, headers={"X-Operator-Id": "sales_01"})
    assert response.status_code == 401
    response = client.get(QUOTE_PDF_PATH, headers=signed_headers())
    assert response.status_code in (200, 401)


def test_missing_secret_refuses_to_start(monkeypatch) -> None:
    from app.config import load_settings, require_operator_secret

    monkeypatch.delenv("APP_OPERATOR_HMAC_SECRET", raising=False)
    with pytest.raises(RuntimeError) as excinfo:
        require_operator_secret(load_settings())
    assert "APP_OPERATOR_HMAC_SECRET" in str(excinfo.value)


def test_signature_helper_matches_documented_canonical_string() -> None:
    from app.security import compute_signature

    headers = signed_headers("sales_01", method="get", path=QUOTE_PDF_PATH, timestamp=1700000000)
    assert headers["X-Operator-Signature"] == compute_signature(
        TEST_SECRET, "sales_01", 1700000000, "GET", QUOTE_PDF_PATH, b""
    )


def test_document_endpoint_requires_signed_identity_and_server_generated_keys(client) -> None:
    key = "sales-docs/11111111-1111-4111-8111-111111111111/quote/v1/" + "a" * 32 + ".pdf"
    assert client.get(f"/api/sales/documents/{key}").status_code == 401
    path = "/api/sales/documents/" + key
    response = client.get(f"{path}", headers=signed_headers(path=path))
    assert response.status_code in (200, 400, 404), response.text
# A non key path is rejected by ensure_document_key (client-side dot
    # segments are normalised away by every HTTP client before signing).
    traversal = "/api/sales/documents/not-a-server-key.txt"
    response = client.get(traversal, headers=signed_headers(path=traversal))
    assert response.status_code in (403, 404, 422), response.text
    foreign_path = (
        "/api/sales/documents/sales-docs/22222222-2222-4222-8222-222222222222"
        "/quote/v1/" + "b" * 32 + ".pdf"
    )
    response = client.get(foreign_path, headers=signed_headers(path=foreign_path))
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
