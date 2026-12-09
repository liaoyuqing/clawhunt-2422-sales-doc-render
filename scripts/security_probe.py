"""Defect-fix probe: operator auth/authz and request validation."""

from __future__ import annotations

import json
import os

from scripts.ac_probe import CONTRACT_CONTEXT, _write


def probe_security() -> list[tuple[str, str, str, str, str, str]]:
    from fastapi.testclient import TestClient

    from app.errors import InvalidRenderRequest
    from app.main import create_app
    from app.services.render import render_document

    client = TestClient(create_app())
    url = "/api/sales/quotes/Q-2026-0001/pdf"
    cases: list[tuple[str, str, str, dict[str, str] | None, str]] = [
        ("missing_identity_401", url, "", None, "401"),
        ("malformed_identity_401", url, "Bad-Id", {"X-Operator-Id": "Bad-Id"}, "401"),
        ("unknown_operator_403", url, "sales_99", {"X-Operator-Id": "sales_99"}, "403"),
        ("disabled_operator_403", url, "sales_09", {"X-Operator-Id": "sales_09"}, "403"),
        ("viewer_role_403", url, "auditor_01", {"X-Operator-Id": "auditor_01"}, "403"),
        ("cross_owner_403", url, "sales_02", {"X-Operator-Id": "sales_02"}, "403"),
        ("owner_200", url, "sales_01", {"X-Operator-Id": "sales_01"}, "200"),
        ("lead_any_200", url, "sales_lead_01", {"X-Operator-Id": "sales_lead_01"}, "200"),
        (
            "invalid_quote_id_422",
            "/api/sales/quotes/Q-2026-0001!/pdf",
            "sales_01",
            {"X-Operator-Id": "sales_01"},
            "422",
        ),
        (
            "invalid_quote_id_length_422",
            "/api/sales/quotes/" + "a" * 65 + "/pdf",
            "sales_01",
            {"X-Operator-Id": "sales_01"},
            "422",
        ),
        (
            "invalid_template_version_422",
            url + "?template_version=0",
            "sales_01",
            {"X-Operator-Id": "sales_01"},
            "422",
        ),
        (
            "document_key_traversal_403",
            "/api/sales/documents/../../etc/passwd",
            "sales_01",
            {"X-Operator-Id": "sales_01"},
            "403/404/422",
        ),
        (
            "document_key_foreign_org_403",
            "/api/sales/documents/sales-docs/22222222-2222-4222-8222-222222222222/quote/v1/" + "b" * 32 + ".pdf",
            "sales_01",
            {"X-Operator-Id": "sales_01"},
            "403",
        ),
    ]

    log_lines = [
        "SEC operator identity / authorisation / input validation checks",
        "transport: HTTP via fastapi.testclient.TestClient",
        "header: X-Operator-Id (production: gateway injects a signed identity)",
        "",
        "case\tstatus_expected\tstatus_actual\tdetail",
    ]
    rows: list[tuple[str, str, str, str, str, str]] = []
    for name, path, identity, headers, expected in cases:
        response = client.get(path, headers=headers)
        status = str(response.status_code)
        body = response.text[:120].replace("\n", " ")
        ok = status in expected.split("/")
        detail = f"identity={identity or '(absent)'} body={body}"
        log_lines.append(f"{name}\t{expected}\t{status}\t{detail}")
        rows.append(("SEC", name, expected, status, "PASS" if ok else "FAIL", "evidence/auth-checks.log"))

    bad_context = dict(CONTRACT_CONTEXT)
    bad_context["BadKey"] = "x"
    service_cases = [
        ("template_type_whitelist_422", lambda: render_document("invoice", 1, {})),
        ("template_version_range_422", lambda: render_document("contract", 1000, CONTRACT_CONTEXT)),
        ("context_not_object_422", lambda: render_document("contract", 1, ["nope"])),
        ("context_key_pattern_422", lambda: render_document("contract", 1, bad_context)),
    ]
    for name, call in service_cases:
        try:
            call()
        except InvalidRenderRequest as error:
            detail = json.dumps(error.to_dict(), ensure_ascii=False)[:160]
            ok = True
        except Exception as error:  # pragma: no cover - unexpected path
            detail = f"{type(error).__name__}: {error}"
            ok = False
        else:
            detail = "no exception raised"
            ok = False
        log_lines.append(f"{name}\tInvalidRenderRequest\t{detail[:80]}")
        rows.append((
            "SEC",
            name,
            "InvalidRenderRequest",
            "InvalidRenderRequest" if ok else "none",
            "PASS" if ok else "FAIL",
            "evidence/auth-checks.log",
        ))

    os.environ["APP_TRUST_OPERATOR_HEADER"] = "0"
    try:
        response = client.get(url, headers={"X-Operator-Id": "sales_01"})
    finally:
        os.environ.pop("APP_TRUST_OPERATOR_HEADER", None)
    ok = response.status_code == 401
    log_lines.append(f"trust_switch_off_401\t401\t{response.status_code}\t{response.text[:100]}")
    rows.append((
        "SEC",
        "trust_switch_off_401",
        "401",
        str(response.status_code),
        "PASS" if ok else "FAIL",
        "evidence/auth-checks.log",
    ))

    _write("auth-checks.log", "\n".join(log_lines) + "\n")
    return rows
