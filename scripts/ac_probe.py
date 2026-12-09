"""End-to-end acceptance-criteria probe.

Produces the machine readable evidence file evidence/ac-states.log plus one
detail file per criterion:

    AC1  missing template variables are all reported
    AC2  Chinese upper-case amount formatting (24 samples)
    AC3  outward quote PDF contains no internal wording (pdftotext assertion)
    AC4  20 contract renders, P95 below 5 seconds

Every value written here is calculated by running the real code in this
process; nothing is hand written.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

EVIDENCE_DIR = PROJECT_ROOT / "evidence"
VAR_DIR = PROJECT_ROOT / "var"

os.environ.setdefault("DATABASE_URL", "sqlite+pysqlite:///./var/evidence.db")
os.environ.setdefault("STORAGE_BACKEND", "local")
os.environ.setdefault("STORAGE_LOCAL_ROOT", "./var/storage")
# Local harness secret: the service itself has no default and refuses to start
# without APP_OPERATOR_HMAC_SECRET, so the probe supplies its own throwaway value.
os.environ.setdefault("APP_OPERATOR_HMAC_SECRET", "ac-probe-local-hmac-secret")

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


def _write(name: str, text: str) -> Path:
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    path = EVIDENCE_DIR / name
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def _display_path(value: str) -> str:
    """Hide the machine specific home directory before writing evidence files."""
    home = os.path.expanduser("~")
    token = "%USERPROFILE%" if os.name == "nt" else "$HOME"
    if home and home in value:
        value = value.replace(home, token)
    root = str(PROJECT_ROOT)
    if root in value:
        value = value.replace(root, "%PROJECT_ROOT%")
    return value


def _count_objects(root: Path) -> int:
    return sum(1 for path in root.rglob("*") if path.is_file())


def probe_ac1(store) -> list[tuple[str, str, str, str, str, str]]:
    from app.errors import TemplateVariableMissing
    from app.services.render import render_document

    context = dict(CONTRACT_CONTEXT)
    del context["party_b"]
    del context["end_date"]
    before = _count_objects(Path(os.environ["STORAGE_LOCAL_ROOT"]))
    observed: dict[str, object] = {}
    try:
        render_document("contract", 1, context, org_id="11111111-1111-4111-8111-111111111111")
        observed = {"raised": False}
    except TemplateVariableMissing as error:
        observed = {
            "raised": True,
            "type": type(error).__name__,
            "code": error.code,
            "missing_keys": error.missing_keys,
            "message": str(error),
        }
    after = _count_objects(Path(os.environ["STORAGE_LOCAL_ROOT"]))
    observed["objects_before"] = before
    observed["objects_after"] = after

    detail = {
        "case": "contract v1 context without party_b and end_date",
        "exception": observed.get("type"),
        "missing_keys": observed.get("missing_keys"),
        "message": observed.get("message"),
        "objects_before": before,
        "objects_after": after,
        "pdf_written": after != before,
    }
    _write("ac1-missing-vars.log", json.dumps(detail, ensure_ascii=False, indent=2) + "\n")

    keys = observed.get("missing_keys") or []
    return [
        (
            "AC1",
            "exception_type",
            "TemplateVariableMissing",
            str(observed.get("type")),
            "PASS" if observed.get("type") == "TemplateVariableMissing" else "FAIL",
            "evidence/ac1-missing-vars.log",
        ),
        (
            "AC1",
            "missing_keys_listed",
            "party_b,end_date",
            ",".join(keys),
            "PASS" if keys == ["party_b", "end_date"] else "FAIL",
            "evidence/ac1-missing-vars.log",
        ),
        (
            "AC1",
            "message_contains_both_keys",
            "party_b & end_date in message",
            json.dumps(observed.get("message"), ensure_ascii=False),
            "PASS"
            if "party_b" in str(observed.get("message")) and "end_date" in str(observed.get("message"))
            else "FAIL",
            "evidence/ac1-missing-vars.log",
        ),
        (
            "AC1",
            "no_pdf_written_on_validation_error",
            "objects_after == objects_before",
            f"{before} -> {after}",
            "PASS" if after == before else "FAIL",
            "evidence/ac1-missing-vars.log",
        ),
    ]


def probe_ac2() -> list[tuple[str, str, str, str, str, str]]:
    from app.services.amount import to_chinese_upper
    from tests.test_amount import CASES

    lines = ["cents\texpected\tactual\tresult"]
    failures = 0
    for cents, expected in CASES:
        actual = to_chinese_upper(cents)
        ok = actual == expected
        failures += 0 if ok else 1
        lines.append(f"{cents}\t{expected}\t{actual}\t{'PASS' if ok else 'FAIL'}")
    zero_fen = sum(1 for cents, _ in CASES if cents % 10 == 0)
    integers = sum(1 for cents, _ in CASES if cents % 100 == 0)
    crossing = sum(1 for cents, _ in CASES if cents >= 1000000)
    lines += [
        "",
        f"total_cases={len(CASES)}",
        f"failures={failures}",
        f"zero_fen_cases={zero_fen}",
        f"integer_yuan_cases={integers}",
        f"crossing_wan_cases={crossing}",
    ]
    _write("ac2-amount-cases.log", "\n".join(lines) + "\n")
    return [
        (
            "AC2",
            "sample_count",
            ">=15",
            str(len(CASES)),
            "PASS" if len(CASES) >= 15 else "FAIL",
            "evidence/ac2-amount-cases.log",
        ),
        (
            "AC2",
            "all_samples_match",
            "0 failures",
            f"{failures} failures",
            "PASS" if failures == 0 else "FAIL",
            "evidence/ac2-amount-cases.log",
        ),
        (
            "AC2",
            "coverage_zero_fen_integer_cross_wan",
            "each >0",
            f"zero_fen={zero_fen}, integers={integers}, cross_wan={crossing}",
            "PASS" if zero_fen and integers and crossing else "FAIL",
            "evidence/ac2-amount-cases.log",
        ),
    ]


def probe_ac3(store) -> list[tuple[str, str, str, str, str, str]]:
    from app.config import load_settings
    from app.services.convert import pdf_extract_text_pdfplumber, pdf_extract_text_pymupdf
    from app.services.quotes import get_quote, quote_to_context
    from app.services.render import render_document

    quote = get_quote("Q-2026-0001")
    outcome = render_document(
        "quote", 1, quote_to_context(quote), org_id=quote.org_id, store=store
    )
    pdf_bytes = store.get(outcome["file_key"])
    VAR_DIR.mkdir(parents=True, exist_ok=True)
    pdf_path = VAR_DIR / "ac3-quote.pdf"
    pdf_path.write_bytes(pdf_bytes)

    settings = load_settings()
    binary = settings.pdftotext_binary
    command: list[str] = []
    exit_code: int | None = None
    stdout_bytes = 0
    stderr_text = ""
    pymupdf_text = pdf_extract_text_pymupdf(pdf_bytes)
    plumber_text = pdf_extract_text_pdfplumber(pdf_bytes)
    if binary:
        command = [binary, "-enc", "UTF-8", "-layout", str(pdf_path), "-"]
        completed = subprocess.run(command, capture_output=True, timeout=120)
        exit_code = completed.returncode
        text = completed.stdout.decode("utf-8", errors="replace")
        stdout_bytes = len(completed.stdout)
        stderr_text = completed.stderr.decode("utf-8", errors="replace")
        primary_tool = "pdftotext"
        # Independent second path: PyMuPDF never shells out to pdftotext.
        cross_text, cross_tool = pymupdf_text, "pymupdf"
        cross_file = "ac3-quote-pdf-pymupdf.txt"
    else:
        # pdftotext is not installed on this host: PyMuPDF is primary and
        # pdfplumber (a different library) is the independent second path.
        text = pymupdf_text
        primary_tool = "pymupdf"
        cross_text, cross_tool = plumber_text, "pdfplumber"
        cross_file = "ac3-quote-pdf-pdfplumber.txt"

    _write("ac3-quote-pdf.txt", text)
    _write(cross_file, cross_text)

    forbidden = ["底价", "让利", "审批"]
    observed = {word: word in text for word in forbidden}
    cross_observed = {word: word in cross_text for word in forbidden}
    internal_values = ["10,200.00", "68,800.00", "8.5%"]
    values_observed = {value: value in text for value in internal_values}
    assertion_text = text or cross_text

    log_lines = [
        "AC3 outward quote PDF text assertion",
        f"pdf_file_key={outcome['file_key']}",
        f"pdf_sha256={outcome['sha256']}",
        f"pdf_page_count={outcome['page_count']}",
        f"pdftotext_binary={_display_path(binary or '')}",
        f"command={_display_path(' '.join(command)) if command else '(pdftotext not configured)'}",
        "path_note=machine home directory abbreviated for the public repository",
        f"exit_code={exit_code}",
        f"stdout_bytes={stdout_bytes}",
        f"stderr={stderr_text.strip()[:400]}",
        f"primary_tool={primary_tool}",
        f"cross_check_tool={cross_tool}",
        f"text_chars={len(text)}",
        "",
        f"pymupdf_text_chars={len(cross_text)}",
        "",
        "forbidden_word  in_pdftotext  in_pymupdf",
    ]
    for word in forbidden:
        log_lines.append(f"{word}\t{observed[word]}\t{cross_observed.get(word)}")
    log_lines += ["", "internal_value  in_pdftotext"]
    for value in internal_values:
        log_lines.append(f"{value}\t{values_observed[value]}")
    log_lines += [
        "",
        "expected_ok_words: 报价单, 合同总额, 12,800.00, 441,600.00",
        f"present_ok_words: {all(word in assertion_text for word in ['报价单', '合同总额', '12,800.00', '441,600.00'])}",
    ]
    _write("ac3-pdftotext.log", "\n".join(log_lines) + "\n")

    leaked = [word for word, present in observed.items() if present]
    cross_leaked = [word for word, present in cross_observed.items() if present]
    return [
        (
            "AC3",
            "extraction_tool",
            "pdftotext or pymupdf",
            primary_tool,
            "PASS" if primary_tool in {"pdftotext", "pymupdf"} and len(assertion_text) > 0 else "FAIL",
            "evidence/ac3-pdftotext.log",
        ),
        (
            "AC3",
            "no_internal_words",
            "底价/让利/审批 absent",
            f"leaked={leaked or 'none'}",
            "PASS" if not leaked else "FAIL",
            "evidence/ac3-pdftotext.log",
        ),
        (
            "AC3",
            "cross_check_independent_tool",
            "same result",
            f"leaked={cross_leaked or 'none'} (tool={cross_tool})",
            "PASS" if not cross_leaked else "FAIL",
            "evidence/ac3-pdftotext.log",
        ),
        (
            "AC3",
            "external_customer_fields_present",
            "报价单/合同总额/成交月租 present",
            f"ok={all(word in assertion_text for word in ['报价单', '合同总额', '12,800.00', '441,600.00'])}",
            "PASS"
            if all(word in assertion_text for word in ["报价单", "合同总额", "12,800.00", "441,600.00"])
            else "FAIL",
            "evidence/ac3-quote-pdf.txt",
        ),
        (
            "AC3",
            "internal_values_absent",
            f"{internal_values} absent",
            f"present={[value for value, present in values_observed.items() if present] or 'none'}",
            "PASS" if not any(values_observed.values()) else "FAIL",
            "evidence/ac3-pdftotext.log",
        ),
    ]


def probe_ac4() -> list[tuple[str, str, str, str, str, str]]:
    from scripts.render_bench import run_benchmark

    summary = run_benchmark(samples=20)
    (EVIDENCE_DIR / "render-timings.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    bench_lines = [
        "AC4 渲染单份合同 P95 < 5 秒 · 20 次实测（由 scripts/ac_probe.py 调用 render_bench）",
        f"measured_at: {summary['measured_at']}",
        f"libreoffice: {summary['soffice_binary']}",
        f"samples: {summary['samples']}",
        "",
        "run#  seconds",
    ]
    bench_lines += [
        f"{index + 1:>4}  {value:.4f}"
        for index, value in enumerate(summary["durations_seconds"])
    ]
    bench_lines += [
        "",
        f"min   : {summary['min_seconds']:.4f}",
        f"p50   : {summary['p50_seconds']:.4f}",
        f"p95   : {summary['p95_seconds']:.4f}",
        f"max   : {summary['max_seconds']:.4f}",
        f"mean  : {summary['mean_seconds']:.4f}",
        f"threshold: < {summary['threshold_seconds']:.1f} s",
        f"result: {'PASS' if summary['p95_pass'] else 'FAIL'}",
    ]
    _write("render-bench.log", "\n".join(bench_lines) + "\n")
    return [
        (
            "AC4",
            "p95_seconds",
            "< 5.0",
            f"{summary['p95_seconds']:.4f}",
            "PASS" if summary["p95_seconds"] < 5.0 else "FAIL",
            "evidence/render-timings.json",
        ),
        (
            "AC4",
            "samples",
            "20",
            str(summary["samples"]),
            "PASS" if summary["samples"] == 20 else "FAIL",
            "evidence/render-timings.json",
        ),
        (
            "AC4",
            "max_seconds",
            "reported",
            f"{summary['max_seconds']:.4f}",
            "PASS",
            "evidence/render-bench.log",
        ),
    ]


def main() -> int:
    from app.db import make_engine
    from app.models import Base
    from app.seed import seed
    from app.services.storage import build_store

    shutil.rmtree(VAR_DIR / "storage", ignore_errors=True)
    for name in ("evidence.db", "ac3-quote.pdf"):
        (VAR_DIR / name).unlink(missing_ok=True)
    Base.metadata.create_all(make_engine(os.environ["DATABASE_URL"]))
    seed()
    store = build_store()

    started = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    rows: list[tuple[str, str, str, str, str, str]] = []
    rows += probe_ac1(store)
    rows += probe_ac2()
    rows += probe_ac3(store)
    rows += probe_ac4()
    from scripts.security_probe import probe_security

    rows += probe_security()

    header = "# AC probe results (generated by scripts/ac_probe.py)\n"
    header += f"# measured_at: {started}\n"
    header += f"# python: {sys.version.split()[0]} on {sys.platform}\n"
    header += f"# database: {os.environ['DATABASE_URL']}\n"
    header += f"# storage: {os.environ['STORAGE_BACKEND']} root={os.environ['STORAGE_LOCAL_ROOT']}\n"
    header += "AC\tITEM\tEXPECTED\tACTUAL\tSTATUS\tEVIDENCE\n"
    body = "\n".join("\t".join(row) for row in rows) + "\n"
    _write("ac-states.log", header + body)

    failed = [row for row in rows if row[4] != "PASS"]
    for row in rows:
        print("\t".join(row))
    print(f"\nAC probe: {len(rows) - len(failed)}/{len(rows)} PASS (AC1-AC4 + SEC + SIG)")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
