"""DOCX -> PDF conversion inside the deployment environment (LibreOffice headless).

No remote/online conversion service is used.  A single long lived LibreOffice
user profile is reused across conversions (building a fresh profile costs ~5s on
Windows and would blow the 5s render budget), and conversions are serialised
with an in-process lock because one profile can only be held by one soffice
process at a time.  For multi-worker deployments run one worker per container or
point SOFFICE_PROFILE_DIR at a per-worker directory.
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path

from ..config import load_settings
from ..errors import ConversionError

logger = logging.getLogger(__name__)

_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# One profile, one conversion at a time.  Without this lock two simultaneous
# soffice runs would fight over the profile lock and one of them would fail.
_CONVERSION_LOCK = threading.Lock()
_PREWARMED = False


def soffice_available(binary: str | None = None) -> bool:
    candidate = binary or load_settings().soffice_binary
    if not candidate:
        return False
    if Path(candidate).exists():
        return True
    return shutil.which(candidate) is not None


def _wait_for_file(target: Path, timeout: float) -> bool:
    deadline = time.monotonic() + timeout
    last_size = -1
    stable_since = time.monotonic()
    while time.monotonic() < deadline:
        if target.exists():
            size = target.stat().st_size
            if size > 0 and size == last_size:
                if time.monotonic() - stable_since >= 0.05:
                    return True
            else:
                stable_since = time.monotonic()
                last_size = size
        time.sleep(0.05)
    return target.exists() and target.stat().st_size > 0


def _profile_dir() -> Path:
    profile = Path(load_settings().soffice_profile_dir).expanduser().resolve()
    profile.mkdir(parents=True, exist_ok=True)
    return profile


def _run_soffice(binary: str, profile: Path, docx_path: Path, out_dir: Path, timeout: int) -> None:
    command = [
        binary,
        "--headless",
        "--invisible",
        "--norestore",
        "--nolockcheck",
        "--nodefault",
        f"-env:UserInstallation={profile.as_uri()}",
        "--convert-to",
        "pdf:writer_pdf_Export",
        "--outdir",
        str(out_dir),
        str(docx_path),
    ]
    logger.info("converting %s with %s", docx_path.name, binary)
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=timeout,
            creationflags=_CREATE_NO_WINDOW,
        )
    except subprocess.TimeoutExpired as exc:  # pragma: no cover - environment guard
        raise ConversionError(f"LibreOffice timed out after {timeout}s") from exc
    logger.debug("soffice exit=%s stdout=%s", completed.returncode, (completed.stdout or "")[-400:])


def prewarm(soffice_binary: str | None = None, timeout_seconds: int | None = None) -> bool:
    """Initialise the shared profile once so the first real render is not cold.

    Returns True when the warm-up conversion succeeded.  Failures are logged and
    swallowed: a cold first render still works, it is just slower.
    """
    global _PREWARMED
    if _PREWARMED:
        return True
    settings = load_settings()
    binary = soffice_binary or settings.soffice_binary
    timeout = timeout_seconds or settings.soffice_timeout_seconds
    if not soffice_available(binary):
        return False
    work = Path(settings.soffice_profile_dir).resolve().parent / "_prewarm"
    work.mkdir(parents=True, exist_ok=True)
    sample = work / "prewarm.docx"
    try:
        if not sample.exists():
            from docx import Document

            document = Document()
            document.add_paragraph("prewarm")
            document.save(str(sample))
        with _CONVERSION_LOCK:
            _run_soffice(binary, _profile_dir(), sample, work, timeout)
            target = work / "prewarm.pdf"
            if not _wait_for_file(target, timeout):
                logger.warning("LibreOffice prewarm produced no PDF")
                return False
        _PREWARMED = True
        return True
    except Exception as exc:  # pragma: no cover - environment guard
        logger.warning("LibreOffice prewarm failed: %s", exc)
        return False
    finally:
        target = work / "prewarm.pdf"
        target.unlink(missing_ok=True)


def convert_docx_to_pdf(
    docx_path: Path,
    out_dir: Path,
    *,
    soffice_binary: str | None = None,
    timeout_seconds: int | None = None,
) -> Path:
    """Convert a .docx file to .pdf with LibreOffice headless; return the PDF path."""
    settings = load_settings()
    binary = soffice_binary or settings.soffice_binary
    timeout = timeout_seconds or settings.soffice_timeout_seconds
    docx_path = Path(docx_path)
    out_dir = Path(out_dir)
    if not docx_path.is_file():
        raise ConversionError(f"source document does not exist: {docx_path}")
    if not soffice_available(binary):
        raise ConversionError(
            "LibreOffice (soffice) not found; install it or point SOFFICE_BINARY at the binary"
        )
    out_dir.mkdir(parents=True, exist_ok=True)
    profile_dir = _profile_dir()

    with _CONVERSION_LOCK:
        _run_soffice(binary, profile_dir, docx_path, out_dir, timeout)
        target = out_dir / (docx_path.stem + ".pdf")
        finished = _wait_for_file(target, timeout)
    if not finished:
        raise ConversionError(
            "LibreOffice produced no PDF for " f"{docx_path.name} within {timeout}s"
        )
    logger.info("converted %s -> %s", docx_path.name, target.name)
    return target


def pdf_page_count(pdf_path: Path) -> int:
    """Page count via PyMuPDF, with pdfplumber and a byte-level fallback."""
    pdf_path = Path(pdf_path)
    try:
        import fitz  # type: ignore import-not-found

        with fitz.open(str(pdf_path)) as document:
            return int(document.page_count)
    except Exception:  # pragma: no cover - fallback path
        logger.debug("PyMuPDF unavailable, falling back to pdfplumber")
    try:
        import pdfplumber  # type: ignore import-not-found

        with pdfplumber.open(str(pdf_path)) as document:
            return len(document.pages)
    except Exception:  # pragma: no cover - fallback path
        logger.debug("pdfplumber unavailable, falling back to byte scan")
    data = pdf_path.read_bytes()
    return max(data.count(b"/Type /Page") - data.count(b"/Type /Pages"), 0) or 1


def pdf_extract_text(pdf_bytes: bytes) -> tuple[str, str]:
    """Extract PDF text with pdftotext when installed, PyMuPDF otherwise.

    Returns (text, tool_name) so callers and evidence logs can state which tool
    produced the assertion.
    """
    settings = load_settings()
    binary = settings.pdftotext_binary
    if binary:
        with tempfile_pdf(pdf_bytes) as path:
            completed = subprocess.run(
                [binary, "-enc", "UTF-8", "-layout", str(path), "-"],
                capture_output=True,
                timeout=60,
                creationflags=_CREATE_NO_WINDOW,
            )
            if completed.returncode == 0:
                return completed.stdout.decode("utf-8", errors="replace"), "pdftotext"
            logger.warning("pdftotext failed with exit code %s", completed.returncode)
    return pdf_extract_text_pymupdf(pdf_bytes), "pymupdf"


def pdf_extract_text_pymupdf(pdf_bytes: bytes) -> str:
    """Extract PDF text with PyMuPDF only (independent of pdftotext)."""
    import fitz  # type: ignore import-not-found

    with fitz.open(stream=pdf_bytes, filetype="pdf") as document:
        return "\n".join(page.get_text("text") for page in document)


def pdf_extract_text_pdfplumber(pdf_bytes: bytes) -> str:
    """Extract PDF text with pdfplumber only (second independent cross-check)."""
    import io

    import pdfplumber  # type: ignore import-not-found

    with pdfplumber.open(io.BytesIO(pdf_bytes)) as document:
        return "\n".join(page.extract_text() or "" for page in document.pages).strip()


class tempfile_pdf:
    """Tiny context manager writing PDF bytes to a temporary file."""

    def __init__(self, data: bytes) -> None:
        self._data = data
        self._path: Path | None = None

    def __enter__(self) -> Path:
        import tempfile

        handle, name = tempfile.mkstemp(suffix=".pdf")
        with os.fdopen(handle, "wb") as stream:
            stream.write(self._data)
        self._path = Path(name)
        return self._path

    def __exit__(self, *exc_info: object) -> None:
        if self._path is not None:
            self._path.unlink(missing_ok=True)