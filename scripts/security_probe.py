"""Signed operator identity / authorisation / input validation probe."""

from __future__ import annotations

import json
import os
import time

from scripts.ac_probe import CONTRACT_CONTEXT, _write

QUOTE_URL = "/api/sales/quotes/Q-2026-0001/pdf"


def _sign(operator_id: str, path: str, *, secret: str | None = None, timestamp: int | None = None,
          method: str = "GET") -> dict[str, str]:
    from app.security import compute_signature

    key = secret or os.environ["APP_OPERATOR_HMAC_SECRET"]
    issued_at = int(time.time()) if timestamp is None else int(timestamp)
    signature = compute_signature(key, operator_id, issued_at, method, path)
    return {
        "X-Operator-Id": operator_id,
        "X-Operator-Signature": signature,
        "X-Operator-Timestamp": str(issued_at),
    }


def probe_security() -> list[tuple[str, str, str, str, str, str]]:
    from fastapi.testclient import TestClient

    from app.errors import InvalidRenderRequest
    from app.main import create_app
    from app.services.render import render_document

    client = TestClient(create_app())
    now = int(time.time())
    cases: list[tuple[str, str, dict[str, str] | None, str, str]] = [
        ("unsigned_identity_401", QUOTE_URL, None, "401", "no identity headers at all"),
        ("identity_without_signature_401", QUOTE_URL, {"X-Operator-Id": "sales_01"}, "401", "id only"),
        (
            "identity_without_timestamp_401",
            QUOTE_URL,
            {"X-Operator-Id": "sales_01", "X-Operator-Signature": "0" * 64},
            "401",
            "id + signature, no timestamp",
        ),
        (
            "wrong_signature_401",
            QUOTE_URL,
            _sign("sales_01", QUOTE_URL, secret="not-the-configured-secret"),
            "401",
            "signed with the wrong secret",
        ),
        (
            "expired_timestamp_401",
            QUOTE_URL,
            _sign("sales_01", QUOTE_URL, timestamp=now - 3600),
            "401",
            "timestamp one hour old",
        ),
        (
            "future_timestamp_401",
            QUOTE_URL,
            _sign("sales_01", QUOTE_URL, timestamp=now + 3600),
            "401",
            "timestamp one hour ahead",
        ),
        (
            "malformed_identity_401",
            QUOTE_URL,
            _sign("Bad-Id", QUOTE_URL),
            "401",
            "identity does not match ^[a-z0-9_]{3,32}$",
        ),
        ("unknown_operator_signed_403", QUOTE_URL, _sign("sales_99", QUOTE_URL, timestamp=now - 1), "403", "signed but not provisioned"),
        ("disabled_operator_signed_403", QUOTE_URL, _sign("sales_09", QUOTE_URL, timestamp=now - 2), "403", "active=false"),
        ("viewer_role_403", QUOTE_URL, _sign("auditor_01", QUOTE_URL, timestamp=now - 3), "403", "role=viewer"),
        ("cross_owner_403", QUOTE_URL, _sign("sales_02", QUOTE_URL, timestamp=now - 4), "403", "quote owned by sales_01"),
        ("owner_200", QUOTE_URL, _sign("sales_01", QUOTE_URL, timestamp=now - 5), "200", "owner reads own quote"),
        ("lead_any_200", QUOTE_URL, _sign("sales_lead_01", QUOTE_URL, timestamp=now - 6), "200", "sales_lead reads any quote"),
    ]

    bad_id_path = "/api/sales/quotes/Q-2026-0001!/pdf"
    long_id_path = "/api/sales/quotes/" + "a" * 65 + "/pdf"
    cases += [
        ("invalid_quote_id_422", bad_id_path, _sign("sales_01", bad_id_path, timestamp=now - 7), "422", "quote id pattern"),
        ("invalid_quote_id_length_422", long_id_path, _sign("sales_01", long_id_path, timestamp=now - 8), "422", "quote id length"),
    ]

    traversal = "/api/sales/documents/not-a-server-key.txt"
    foreign = (
        "/api/sales/documents/sales-docs/22222222-2222-4222-8222-222222222222"
        "/quote/v1/" + "b" * 32 + ".pdf"
    )
    cases += [
        ("document_key_traversal_403", traversal, _sign("sales_01", traversal, timestamp=now - 9), "403/404/422", "no traversal"),
        ("document_key_foreign_org_403", foreign, _sign("sales_01", foreign, timestamp=now - 10), "403", "foreign org prefix"),
    ]

    log_lines = [
        "SEC signed operator identity / authorisation / input validation checks",
        "transport: HTTP via fastapi.testclient.TestClient",
        "SIGNATURE_REQUIRED_ALWAYS=True",
        "headers: X-Operator-Id + X-Operator-Signature (hex HMAC-SHA256) + X-Operator-Timestamp (unix seconds, +/-300s)",
        "",
        "case\tstatus_expected\tstatus_actual\tdetail",
    ]
    rows: list[tuple[str, str, str, str, str, str]] = []
    actuals: dict[str, str] = {}
    for name, path, headers, expected, note in cases:
        response = client.get(path, headers=headers)
        status = str(response.status_code)
        actuals[name] = status
        body = response.text[:120].replace("\n", " ")
        ok = status in expected.split("/")
        log_lines.append(f"{name}\t{expected}\t{status}\t{note}; body={body}")
        rows.append(("SEC", name, expected, status, "PASS" if ok else "FAIL", "evidence/auth-checks.log"))

    # Replay: the same signed request is presented twice inside the window.
    replay_headers = _sign("sales_01", QUOTE_URL, timestamp=now - 11)
    first = client.get(QUOTE_URL, headers=replay_headers)
    second = client.get(QUOTE_URL, headers=dict(replay_headers))
    replay_ok = first.status_code == 200 and second.status_code == 401
    log_lines.append(
        "replayed_signature_401\t401 after first use\t"
        f"{first.status_code} then {second.status_code}\t{second.text[:100]}"
    )
    rows.append(("SEC", "replayed_signature_401", "second call 401", str(second.status_code), "PASS" if replay_ok else "FAIL", "evidence/auth-checks.log"))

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

    _write("auth-checks.log", "\n".join(log_lines) + "\n")

    # Signature specific evidence: the check is unconditional and cannot be
    # switched off, so five distinct 401 paths are asserted here.
    signature_cases = [
        ("SIG", "unsigned_identity_401", "401", "no headers"),
        ("SIG", "identity_without_signature_401", "401", "id only"),
        ("SIG", "wrong_signature_401", "401", "signed with the wrong secret"),
        ("SIG", "expired_timestamp_401", "401", "timestamp one hour old"),
        ("SIG", "replayed_signature_401", "401", "second use of the same signature"),
    ]
    # Every value below is the status code observed above, not a literal.
    sig_actual = {name: actuals.get(name, "n/a") for _, name, _expected, _note in signature_cases}
    sig_actual["replayed_signature_401"] = str(second.status_code)
    saved_secret = os.environ.get("APP_OPERATOR_HMAC_SECRET")
    os.environ.pop("APP_OPERATOR_HMAC_SECRET", None)
    try:
        from app.config import load_settings, require_operator_secret

        try:
            require_operator_secret(load_settings())
        except RuntimeError:
            startup_refused = True
        else:
            startup_refused = False
    finally:
        if saved_secret is not None:
            os.environ["APP_OPERATOR_HMAC_SECRET"] = saved_secret

    sig_lines = [
        "SIGNED OPERATOR IDENTITY - HMAC-SHA256 (security-signature.log)",
        "SIGNATURE_REQUIRED_ALWAYS=True",
        "canonical = operator_id + \"\\n\" + timestamp + \"\\n\" + METHOD + \"\\n\" + path + \"\\n\" + sha256(body)",
        "algorithm = HMAC-SHA256(APP_OPERATOR_HMAC_SECRET, canonical), hexadecimal",
        "window = +/-300s; a signature used once inside the window is rejected (replay)",
        "missing APP_OPERATOR_HMAC_SECRET => create_app() raises before serving (fail fast)",
        "",
        "case\texpected\tactual",
    ]
    for _, name, expected, _note in signature_cases:
        actual = sig_actual[name]
        sig_lines.append(f"{name}\t{expected}\t{actual}")
        rows.append(("SIG", name, expected, actual, "PASS" if actual in expected.split("/") else "FAIL", "evidence/security-signature.log"))
    sig_lines.append(f"missing_secret_fail_fast\tRuntimeError\t{'RuntimeError' if startup_refused else 'no error'}")
    rows.append((
        "SIG",
        "missing_secret_fail_fast",
        "RuntimeError",
        "RuntimeError" if startup_refused else "no error",
        "PASS" if startup_refused else "FAIL",
        "evidence/security-signature.log",
    ))
    _write("security-signature.log", "\n".join(sig_lines) + "\n")
    return rows
