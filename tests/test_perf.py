"""AC4: P95 of 20 contract renders stays below 5 seconds."""

from __future__ import annotations

import json
import math
import statistics
import time
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
EVIDENCE_DIR = PROJECT_ROOT / "evidence"
SAMPLES = 20
THRESHOLD_SECONDS = 5.0


def _context():
    return {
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


@pytest.mark.perf
def test_contract_render_p95_under_five_seconds(session, store, seeded, soffice) -> None:
    from app.services.render import render_document

    durations: list[float] = []
    for _ in range(SAMPLES):
        started = time.perf_counter()
        render_document("contract", 1, _context(), session=session, store=store)
        durations.append(time.perf_counter() - started)

    ordered = sorted(durations)
    p95 = ordered[max(math.ceil(0.95 * SAMPLES) - 1, 0)]
    summary = {
        "samples": SAMPLES,
        "durations_seconds": [round(value, 4) for value in durations],
        "min_seconds": round(min(durations), 4),
        "p50_seconds": round(statistics.median(durations), 4),
        "p95_seconds": round(p95, 4),
        "max_seconds": round(max(durations), 4),
        "mean_seconds": round(statistics.fmean(durations), 4),
        "threshold_seconds": THRESHOLD_SECONDS,
        "libreoffice": soffice,
        "measured_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    (EVIDENCE_DIR / "render-timings.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    assert p95 < THRESHOLD_SECONDS, f"P95 {p95:.3f}s exceeds {THRESHOLD_SECONDS}s: {summary}"
