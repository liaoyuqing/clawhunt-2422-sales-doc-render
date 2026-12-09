"""render_document contract: validation -> docx -> LibreOffice -> storage."""

from __future__ import annotations

import hashlib

import pytest

from app.errors import (
    InvalidRenderRequest,
    TemplateNotFound,
    TemplateValidationError,
    TemplateVariableMissing,
)
from app.services.render import render_document
from tests.conftest import read_pdf_text


def contract_context(**overrides):
    context = {
        "contract_no": "HT-2026-0001",
        "party_a": "示例会员空间运营有限公司（虚构）",
        "party_b": "示例客户甲有限公司（虚构）",
        "sign_date": "2026-12-08",
        "start_date": "2027-01-01",
        "end_date": "2028-12-31",
        "monthly_rent_cents": 1280000,
        "deposit_cents": 2560000,
        "free_months": 2,
        "contract_total_cents": 44160000,
        "payment_terms": "押二付一，每月 5 日前支付当月租金。",
    }
    context.update(overrides)
    return context


def approval_context():
    return {
        "approval_no": "SP-2026-0001",
        "apply_date": "2026-12-08",
        "applicant": "示例申请人（虚构）",
        "subject": "示例招商让价审批",
        "amount_cents": 10500005,
        "approvals": [
            {"role": "招商经理", "approver": "示例甲", "decision": "同意", "decided_at": "2026-12-08 10:00"},
            {"role": "招商总监", "approver": "示例乙", "decision": "同意", "decided_at": "2026-12-08 11:30"},
        ],
        "conclusion": "同意按报价执行",
    }


def quote_context():
    from app.services.quotes import get_quote, quote_to_context

    return quote_to_context(get_quote("Q-2026-0001"))


def test_render_contract_returns_three_fields(session, store, seeded, soffice) -> None:
    result = render_document("contract", 1, contract_context(), session=session, store=store)
    assert set(result) == {"file_key", "sha256", "page_count"}
    assert result["page_count"] >= 1
    assert len(result["sha256"]) == 64
    pdf_bytes = store.get(result["file_key"])
    assert pdf_bytes.startswith(b"%PDF")
    assert hashlib.sha256(pdf_bytes).hexdigest() == result["sha256"]


def test_render_quote_and_approval(session, store, seeded, soffice) -> None:
    quote = render_document("quote", 1, quote_context(), session=session, store=store)
    approval = render_document("approval_record", 1, approval_context(), session=session, store=store)
    assert quote["page_count"] >= 1 and approval["page_count"] >= 1
    quote_text, _ = read_pdf_text(store.get(quote["file_key"]))
    assert "报价单" in quote_text
    assert "441,600.00" in quote_text
    approval_text, _ = read_pdf_text(store.get(approval["file_key"]))
    assert "审批记录" in approval_text
    assert "壹拾万伍仟元零伍分" in approval_text


def test_draft_contract_has_watermark_and_active_does_not(session, store, seeded, soffice) -> None:
    draft = render_document("contract", 2, contract_context(), session=session, store=store)
    active = render_document("contract", 1, contract_context(), session=session, store=store)
    draft_text, tool = read_pdf_text(store.get(draft["file_key"]))
    active_text, _ = read_pdf_text(store.get(active["file_key"]))
    assert tool in ("pdftotext", "pymupdf")
    assert "草稿" in draft_text
    assert "草稿" not in active_text


def test_file_key_is_namespaced_by_org_and_version(session, store, seeded, soffice) -> None:
    org = "11111111-1111-4111-8111-111111111111"
    result = render_document("contract", 2, contract_context(), session=session, store=store, org_id=org)
    assert result["file_key"].startswith(f"sales-docs/{org}/contract/v2/")
    assert result["file_key"].endswith(".pdf")


def test_missing_variables_raise_before_any_conversion(session, store, seeded) -> None:
    context = contract_context()
    del context["party_b"]
    del context["end_date"]
    with pytest.raises(TemplateVariableMissing) as excinfo:
        render_document("contract", 1, context, session=session, store=store)
    assert excinfo.value.missing_keys == ["party_b", "end_date"]


def test_unknown_version_raises_template_not_found(session, store, seeded) -> None:
    with pytest.raises(TemplateNotFound):
        render_document("contract", 99, contract_context(), session=session, store=store)


def test_unknown_type_is_rejected(session, store, seeded) -> None:
    with pytest.raises(InvalidRenderRequest) as excinfo:
        render_document("invoice", 1, {}, session=session, store=store)
    assert "template_type" in excinfo.value.errors[0]


def test_out_of_range_version_is_rejected(session, store, seeded) -> None:
    for version in (0, -1, 1000):
        with pytest.raises(InvalidRenderRequest):
            render_document("contract", version, contract_context(), session=session, store=store)


def test_context_must_be_an_object_with_safe_keys(session, store, seeded) -> None:
    with pytest.raises(InvalidRenderRequest) as excinfo:
        render_document("contract", 1, ["not", "a", "dict"], session=session, store=store)  # type: ignore[arg-type]
    assert any("context must be a JSON object" in item for item in excinfo.value.errors)

    bad = contract_context()
    bad["BadKey"] = "x"
    with pytest.raises(InvalidRenderRequest) as excinfo:
        render_document("contract", 1, bad, session=session, store=store)
    assert any("BadKey" in item for item in excinfo.value.errors)

    nested = contract_context()
    nested["lines"] = [{"Sneaky Key": 1}]
    with pytest.raises(InvalidRenderRequest) as excinfo:
        render_document("contract", 1, nested, session=session, store=store)
    assert any("Sneaky Key" in item for item in excinfo.value.errors)
