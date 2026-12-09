"""AC4 benchmark: render one contract 20 times and report the latency distribution."""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

EVIDENCE_DIR = PROJECT_ROOT / "evidence"
SAMPLES = 20
THRESHOLD_SECONDS = 5.0

CONTRACT_CONTEXT = {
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


def run_benchmark(samples: int = SAMPLES, session=None, store=None) -> dict:
    from app.db import session_scope
    from app.services.render import render_document
    from app.services.storage import build_store

    store = store or build_store()
    durations: list[float] = []
    if session is None:
        with session_scope() as own_session:
            for _ in range(samples):
                started = time.perf_counter()
                render_document("contract", 1, CONTRACT_CONTEXT, session=own_session, store=store)
                durations.append(time.perf_counter() - started)
    else:
        for _ in range(samples):
            started = time.perf_counter()
            render_document("contract", 1, CONTRACT_CONTEXT, session=session, store=store)
            durations.append(time.perf_counter() - started)

    ordered = sorted(durations)
    p95 = ordered[max(math.ceil(0.95 * samples) - 1, 0)]
    from app.config import load_settings

    return {
        "document": "contract v1 (样本渲染，单份合同)",
        "samples": samples,
        "durations_seconds": [round(value, 4) for value in durations],
        "min_seconds": round(min(durations), 4),
        "p50_seconds": round(statistics.median(durations), 4),
        "p95_seconds": round(p95, 4),
        "max_seconds": round(max(durations), 4),
        "mean_seconds": round(statistics.fmean(durations), 4),
        "threshold_seconds": THRESHOLD_SECONDS,
        "soffice_binary": Path(load_settings().soffice_binary).name + " (auto-detected)",
        "measured_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "p95_pass": p95 < THRESHOLD_SECONDS,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="render 20 contracts and report P95 latency")
    parser.add_argument("--samples", type=int, default=SAMPLES)
    parser.add_argument("--output-json", default="evidence/render-timings.json")
    parser.add_argument("--output-log", default="evidence/render-bench.log")
    args = parser.parse_args(argv)

    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    from app.services.convert import prewarm

    # Production workers warm the shared LibreOffice profile at boot; do the same
    # here so the 20 samples measure steady state rendering, not profile creation.
    prewarm()
    summary = run_benchmark(samples=args.samples)
    json_path = PROJECT_ROOT / args.output_json
    json_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    lines = [
        "AC4 渲染单份合同 P95 < 5 秒 · 20 次实测",
        f"measured_at: {summary['measured_at']}",
        f"libreoffice: {summary['soffice_binary']}",
        f"samples: {summary['samples']}",
        "",
        "run#  seconds",
    ]
    lines += [f"{index + 1:>4}  {value:.4f}" for index, value in enumerate(summary["durations_seconds"])]
    lines += [
        "",
        f"min   : {summary['min_seconds']:.4f}",
        f"p50   : {summary['p50_seconds']:.4f}",
        f"p95   : {summary['p95_seconds']:.4f}",
        f"max   : {summary['max_seconds']:.4f}",
        f"mean  : {summary['mean_seconds']:.4f}",
        f"threshold: < {summary['threshold_seconds']:.1f} s",
        f"result: {'PASS' if summary['p95_pass'] else 'FAIL'}",
    ]
    log_path = PROJECT_ROOT / args.output_log
    log_path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(lines))
    return 0 if summary["p95_pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
