"""Run pytest and persist an UTF-8 (no BOM) log, so evidence stays readable.

Example:
    python scripts/run_tests.py --output evidence/pytest.log
    python scripts/run_tests.py --output evidence/pytest-pg16.log -m "not perf"
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="run pytest and save a UTF-8 log")
    parser.add_argument("--output", default="evidence/pytest.log")
    parser.add_argument("--marker", default=None, help="pytest -m expression")
    parser.add_argument("pytest_args", nargs="*", help="extra pytest arguments")
    args = parser.parse_args(argv)

    command = [sys.executable, "-m", "pytest", "-q", "--durations=10", *args.pytest_args]
    if args.marker:
        command += ["-m", args.marker]

    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
    print("[run_tests] " + " ".join(command), flush=True)
    completed = subprocess.run(
        command,
        cwd=PROJECT_ROOT,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=1800,
    )
    output = completed.stdout + completed.stderr
    target = PROJECT_ROOT / args.output
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(output, encoding="utf-8", newline="\n")
    sys.stdout.write(output)
    print(f"\n[run_tests] exit={completed.returncode} log={args.output} bytes={target.stat().st_size}")
    return completed.returncode


if __name__ == "__main__":
    sys.exit(main())
