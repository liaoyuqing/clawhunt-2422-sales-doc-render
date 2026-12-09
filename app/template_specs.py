"""Fictional sample templates shipped with this order (docx + variables_schema).

The docx files live in app/templates and are produced by
scripts/build_sample_templates.py, so the fixture set is reproducible.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

PLATFORM_ORG_ID = "11111111-1111-4111-8111-111111111111"
SITE_ID = "22222222-2222-4222-8222-222222222222"

QUOTE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": [
        "quote_no",
        "quote_date",
        "customer_name",
        "project_name",
        "items",
        "lease_months",
        "free_months",
        "contract_total_cents",
        "deposit_cents",
    ],
    "properties": {
        "quote_no": {"type": "string", "minLength": 3},
        "quote_date": {"type": "string", "format": "date"},
        "customer_name": {"type": "string", "minLength": 2},
        "project_name": {"type": "string", "minLength": 2},
        "issuer": {"type": "string"},
        "items": {
            "type": "array",
            "minItems": 1,
            "items": {
                "type": "object",
                "required": [
                    "product_name",
                    "monthly_rent_cents",
                    "lease_months",
                    "free_months",
                ],
                "properties": {
                    "product_name": {"type": "string", "minLength": 1},
                    "monthly_rent_cents": {"type": "integer", "minimum": 0},
                    "lease_months": {"type": "integer", "minimum": 1},
                    "free_months": {"type": "integer", "minimum": 0},
                },
            },
        },
        "lease_months": {"type": "integer", "minimum": 1},
        "free_months": {"type": "integer", "minimum": 0},
        "contract_total_cents": {"type": "integer", "minimum": 0},
        "deposit_cents": {"type": "integer", "minimum": 0},
    },
}

CONTRACT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": [
        "contract_no",
        "party_a",
        "party_b",
        "sign_date",
        "start_date",
        "end_date",
        "monthly_rent_cents",
        "deposit_cents",
        "free_months",
        "contract_total_cents",
        "payment_terms",
    ],
    "properties": {
        "contract_no": {"type": "string", "minLength": 3},
        "party_a": {"type": "string", "minLength": 2},
        "party_b": {"type": "string", "minLength": 2},
        "sign_date": {"type": "string", "format": "date"},
        "start_date": {"type": "string", "format": "date"},
        "end_date": {"type": "string", "format": "date"},
        "monthly_rent_cents": {"type": "integer", "minimum": 0},
        "deposit_cents": {"type": "integer", "minimum": 0},
        "free_months": {"type": "integer", "minimum": 0},
        "contract_total_cents": {"type": "integer", "minimum": 0},
        "payment_terms": {"type": "string", "minLength": 2},
    },
}

APPROVAL_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": [
        "approval_no",
        "apply_date",
        "applicant",
        "subject",
        "amount_cents",
        "approvals",
        "conclusion",
    ],
    "properties": {
        "approval_no": {"type": "string", "minLength": 3},
        "apply_date": {"type": "string", "format": "date"},
        "applicant": {"type": "string", "minLength": 2},
        "subject": {"type": "string", "minLength": 2},
        "amount_cents": {"type": "integer", "minimum": 0},
        "approvals": {
            "type": "array",
            "minItems": 1,
            "items": {
                "type": "object",
                "required": ["role", "approver", "decision", "decided_at"],
                "properties": {
                    "role": {"type": "string"},
                    "approver": {"type": "string"},
                    "decision": {"type": "string", "enum": ["同意", "驳回", "待审批"]},
                    "decided_at": {"type": "string"},
                },
            },
        },
        "conclusion": {"type": "string", "minLength": 2},
    },
}


@dataclass(frozen=True)
class TemplateSpec:
    template_type: str
    version: int
    status: str
    filename: str
    variables_schema: dict[str, Any]


TEMPLATE_SPECS: tuple[TemplateSpec, ...] = (
    TemplateSpec("quote", 1, "active", "quote_v1.docx", QUOTE_SCHEMA),
    TemplateSpec("contract", 1, "active", "contract_v1.docx", CONTRACT_SCHEMA),
    TemplateSpec(
        "contract",
        2,
        "draft",
        "contract_v2_draft.docx",
        CONTRACT_SCHEMA,
    ),
    TemplateSpec("approval_record", 1, "active", "approval_record_v1.docx", APPROVAL_SCHEMA),
)


def template_asset_path(filename: str):
    from pathlib import Path

    return Path(__file__).resolve().parent / "templates" / filename
