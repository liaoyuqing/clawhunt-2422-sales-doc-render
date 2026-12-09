"""Render one quote, one contract and one approval record, printing the results.

    python scripts/demo_render.py

Run app.seed first (or let this script seed when the table is empty).
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.seed import seed  # noqa: E402
from app.services.convert import pdf_extract_text  # noqa: E402
from app.services.quotes import get_quote, quote_to_context  # noqa: E402
from app.services.render import render_document  # noqa: E402
from app.services.storage import build_store  # noqa: E402

CONTRACT = {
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

APPROVAL = {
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


def main() -> int:
    os.environ.setdefault("DATABASE_URL", "sqlite+pysqlite:///./var/demo.db")
    os.environ.setdefault("STORAGE_BACKEND", "local")
    os.environ.setdefault("STORAGE_LOCAL_ROOT", "./var/storage")
    from app.db import make_engine
    from app.models import Base

    Base.metadata.create_all(make_engine(os.environ["DATABASE_URL"]))
    seed()
    store = build_store()
    quote = get_quote("Q-2026-0001")

    results = {}
    for label, template_type, version, context in (
        ("quote", "quote", 1, quote_to_context(quote)),
        ("contract_active", "contract", 1, CONTRACT),
        ("contract_draft", "contract", 2, CONTRACT),
        ("approval_record", "approval_record", 1, APPROVAL),
    ):
        outcome = render_document(template_type, version, context, org_id=quote.org_id)
        results[label] = outcome
        text, tool = pdf_extract_text(store.get(outcome["file_key"]))
        first_line = next((line.strip() for line in text.splitlines() if line.strip()), "")
        print(f"{label:<18} {json.dumps(outcome, ensure_ascii=False)}")
        print(f"{'':<18} text_tool={tool} title={first_line!r} watermark={'草稿' in text}")
    print(json.dumps(results, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
