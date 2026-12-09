"""Runtime configuration.

Every value is read from the process environment (12-factor); nothing security
relevant is hard coded and no secret is ever written to the repository.
"""

from __future__ import annotations

import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

ALLOWED_TEMPLATE_TYPES = ("quote", "contract", "approval_record")
ALLOWED_TEMPLATE_STATUSES = ("draft", "active", "retired")
# Only these roles may read quote documents; every other role is rejected 403.
ALLOWED_OPERATOR_ROLES = ("sales", "sales_lead", "viewer", "auditor")
SALES_OPERATOR_ROLES = ("sales", "sales_lead")

# Signed operator identity: the three headers are always required together and
# no configuration switch can disable the signature check.
OPERATOR_ID_HEADER = "X-Operator-Id"
OPERATOR_SIGNATURE_HEADER = "X-Operator-Signature"
OPERATOR_TIMESTAMP_HEADER = "X-Operator-Timestamp"
OPERATOR_SIGNATURE_SKEW_SECONDS = 300


def _get(name: str, default: str | None = None) -> str | None:
    raw = os.environ.get(name)
    if raw is None:
        return default
    raw = raw.strip()
    return raw or default


def _get_int(name: str, default: int) -> int:
    raw = _get(name)
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError as exc:  # pragma: no cover - defensive
        raise ValueError(f"environment variable {name} must be an integer") from exc


def default_soffice_binary() -> str:
    """Locate LibreOffice without hard coding a machine specific absolute path."""
    found = shutil.which("soffice.com") or shutil.which("soffice") or shutil.which("soffice.exe")
    if found:
        return found
    candidates: list[Path] = []
    program_files = os.environ.get("ProgramFiles")
    if program_files:
        # On Windows the console launcher (soffice.com) returns immediately with the
        # conversion log; soffice.exe detaches and can hang a captured subprocess.
        candidates.append(Path(program_files) / "LibreOffice" / "program" / "soffice.com")
        candidates.append(Path(program_files) / "LibreOffice" / "program" / "soffice.exe")
    program_files_x86 = os.environ.get("ProgramFiles(x86)")
    if program_files_x86:
        candidates.append(Path(program_files_x86) / "LibreOffice" / "program" / "soffice.com")
        candidates.append(Path(program_files_x86) / "LibreOffice" / "program" / "soffice.exe")
    if sys.platform == "darwin":
        candidates.append(Path("/Applications/LibreOffice.app/Contents/MacOS/soffice"))
    candidates.extend([Path("/usr/bin/soffice"), Path("/usr/lib/libreoffice/program/soffice")])
    for candidate in candidates:
        if candidate.exists():
            return str(candidate)
    return "soffice"


def default_pdftotext_binary() -> str | None:
    """Locate pdftotext without hard coding a machine specific absolute path.

    PATH is tried first (Linux images install poppler-utils into /usr/bin); on
    Windows the winget package layout is probed relative to LOCALAPPDATA.
    """
    found = shutil.which("pdftotext") or shutil.which("pdftotext.exe")
    if found:
        return found
    candidates: list[Path] = []
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        winget = Path(local_app_data) / "Microsoft" / "WinGet" / "Packages"
        if winget.is_dir():
            candidates.extend(
                sorted(winget.glob("oschwartz10612.Poppler*/poppler-*/Library/bin/pdftotext.exe"))
            )
            candidates.extend(sorted(winget.glob("*Poppler*/**/pdftotext.exe"))[:3])
    candidates.extend([Path("/usr/bin/pdftotext"), Path("/usr/local/bin/pdftotext")])
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return None


@dataclass(frozen=True)
class Settings:
    database_url: str
    database_echo: bool
    template_dir: Path
    storage_backend: str
    storage_bucket: str
    storage_local_root: Path
    s3_endpoint_url: str | None
    s3_region: str | None
    s3_access_key_id: str | None
    s3_secret_access_key: str | None
    s3_prefix: str
    soffice_binary: str
    soffice_profile_dir: Path
    soffice_timeout_seconds: int
    pdftotext_binary: str | None
    default_org_id: str
    operator_hmac_secret: str


def load_settings() -> Settings:
    return Settings(
        database_url=_get("DATABASE_URL", "sqlite+pysqlite:///./var/app.db") or "",
        database_echo=(_get("DATABASE_ECHO", "0") or "0") in ("1", "true", "True"),
        template_dir=Path(_get("TEMPLATE_DIR") or (PROJECT_ROOT / "app" / "templates")),
        storage_backend=(_get("STORAGE_BACKEND", "local") or "local").lower(),
        storage_bucket=_get("STORAGE_BUCKET", "sales-documents") or "sales-documents",
        storage_local_root=Path(_get("STORAGE_LOCAL_ROOT") or (PROJECT_ROOT / "var" / "storage")),
        s3_endpoint_url=_get("STORAGE_S3_ENDPOINT_URL"),
        s3_region=_get("STORAGE_S3_REGION"),
        s3_access_key_id=_get("STORAGE_S3_ACCESS_KEY_ID"),
        s3_secret_access_key=_get("STORAGE_S3_SECRET_ACCESS_KEY"),
        s3_prefix=(_get("STORAGE_S3_PREFIX", "") or "").strip("/"),
        soffice_binary=_get("SOFFICE_BINARY") or default_soffice_binary(),
        # One long lived profile: rebuilding the LibreOffice profile per call costs
        # several seconds on Windows, which alone breaks the 5s render budget.
        soffice_profile_dir=Path(
            _get("SOFFICE_PROFILE_DIR") or (PROJECT_ROOT / "var" / "lo-profile")
        ),
        soffice_timeout_seconds=_get_int("SOFFICE_TIMEOUT_SECONDS", 120),
        pdftotext_binary=_get("PDFTOTEXT_BINARY") or default_pdftotext_binary(),
        default_org_id=_get("DEFAULT_ORG_ID", "00000000-0000-4000-8000-000000000001") or "",
        # Shared secret used to verify the signed operator identity headers.
        # There is deliberately no default and no generated fallback: without
        # this variable the service refuses to start (see require_operator_secret).
        operator_hmac_secret=_get("APP_OPERATOR_HMAC_SECRET", "") or "",
    )


def require_operator_secret(settings: Settings) -> None:
    """Fail fast: the service never runs with unsigned operator identities."""
    if not settings.operator_hmac_secret:
        raise RuntimeError(
            "APP_OPERATOR_HMAC_SECRET must be set: unsigned operator identities are refused "
            "and no default secret is provided"
        )
