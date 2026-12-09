"""AC1: a context with two missing required keys reports exactly those two keys."""

from __future__ import annotations

import pytest

from app.errors import TemplateValidationError, TemplateVariableMissing
from app.template_specs import CONTRACT_SCHEMA, QUOTE_SCHEMA
from app.validation import validate_context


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


def test_two_missing_keys_are_both_listed() -> None:
    context = contract_context()
    del context["party_b"]
    del context["end_date"]
    with pytest.raises(TemplateVariableMissing) as excinfo:
        validate_context("contract", 1, CONTRACT_SCHEMA, context)
    error = excinfo.value
    assert error.missing_keys == ["party_b", "end_date"]
    assert error.code == "E_TEMPLATE_VARIABLE_MISSING"
    message = str(error)
    assert "party_b" in message and "end_date" in message
    assert error.to_dict()["missing_keys"] == ["party_b", "end_date"]


def test_all_missing_keys_reported_at_once() -> None:
    with pytest.raises(TemplateVariableMissing) as excinfo:
        validate_context("contract", 1, CONTRACT_SCHEMA, {})
    assert excinfo.value.missing_keys == CONTRACT_SCHEMA["required"]


def test_nested_array_items_report_all_missing_keys() -> None:
    context = {
        "quote_no": "YS-2026-0009",
        "quote_date": "2026-12-08",
        "customer_name": "示例客户丁（虚构）",
        "project_name": "示例项目",
        "items": [{"monthly_rent_cents": 100, "lease_months": 12, "free_months": 0}],
        "lease_months": 12,
        "free_months": 0,
        "contract_total_cents": 100,
        "deposit_cents": 100,
    }
    with pytest.raises(TemplateVariableMissing) as excinfo:
        validate_context("quote", 1, QUOTE_SCHEMA, context)
    assert excinfo.value.missing_keys == ["items[0].product_name"]


def test_wrong_type_is_a_validation_error() -> None:
    context = contract_context(monthly_rent_cents="12800.00")
    with pytest.raises(TemplateValidationError) as excinfo:
        validate_context("contract", 1, CONTRACT_SCHEMA, context)
    assert "monthly_rent_cents: expected integer" in str(excinfo.value)


def test_invalid_enum_is_a_validation_error() -> None:
    from app.template_specs import APPROVAL_SCHEMA

    context = {
        "approval_no": "SP-2026-0001",
        "apply_date": "2026-12-08",
        "applicant": "示例申请人（虚构）",
        "subject": "示例招商让价审批",
        "amount_cents": 100000,
        "approvals": [
            {"role": "招商经理", "approver": "示例甲", "decision": "批准", "decided_at": "2026-12-08"}
        ],
        "conclusion": "同意",
    }
    with pytest.raises(TemplateValidationError) as excinfo:
        validate_context("approval_record", 1, APPROVAL_SCHEMA, context)
    assert "is not one of" in str(excinfo.value)


def test_additional_properties_can_be_forbidden() -> None:
    schema = {"type": "object", "required": ["a"], "properties": {"a": {"type": "string"}}, "additionalProperties": False}
    with pytest.raises(TemplateValidationError):
        validate_context("quote", 1, schema, {"a": "x", "b": 1})


def test_valid_context_passes() -> None:
    validate_context("contract", 1, CONTRACT_SCHEMA, contract_context())
