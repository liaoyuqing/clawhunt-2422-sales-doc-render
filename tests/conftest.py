"""Shared fixtures: temporary storage, a real database and the seeded template set."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from sqlalchemy.orm import Session, sessionmaker

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

EVIDENCE_DIR = PROJECT_ROOT / "evidence"

# Local test secret: set before any app module is imported. The service itself
# has no default secret and refuses to start without APP_OPERATOR_HMAC_SECRET.
TEST_SECRET = "pytest-only-hmac-secret-not-for-production"
os.environ.setdefault("APP_OPERATOR_HMAC_SECRET", TEST_SECRET)

QUOTE_PDF_PATH = "/api/sales/quotes/Q-2026-0001/pdf"


def signed_headers(
    operator_id: str = "sales_01",
    *,
    method: str = "GET",
    path: str = QUOTE_PDF_PATH,
    body: bytes = b"",
    timestamp: int | None = None,
    secret: str | None = None,
) -> dict[str, str]:
    """Build the three signed identity headers for one request."""
    import time as _time

    from app.security import compute_signature

    issued_at = int(_time.time()) if timestamp is None else int(timestamp)
    signature = compute_signature(
        secret or TEST_SECRET, operator_id, issued_at, method, path, body
    )
    return {
        "X-Operator-Id": operator_id,
        "X-Operator-Signature": signature,
        "X-Operator-Timestamp": str(issued_at),
    }


@pytest.fixture(autouse=True)
def _reset_signature_replay() -> None:
    from app.security import reset_signature_replay_cache

    reset_signature_replay_cache()
    yield
    reset_signature_replay_cache()


@pytest.fixture(scope="session", autouse=True)
def environment(tmp_path_factory):
    """Point the service at a throwaway database and a throwaway object store."""
    workdir = tmp_path_factory.mktemp("salesdoc")
    os.environ["STORAGE_BACKEND"] = "local"
    os.environ["STORAGE_LOCAL_ROOT"] = str(workdir / "storage")
    os.environ.setdefault("STORAGE_BUCKET", "sales-documents")
    database_url = os.environ.get("TEST_DATABASE_URL") or os.environ.get("DATABASE_URL")
    if not database_url:
        database_url = "sqlite+pysqlite:///" + (workdir / "test.db").as_posix()
    os.environ["DATABASE_URL"] = database_url
    yield


@pytest.fixture(scope="session")
def engine(environment):
    from app.db import make_engine
    from app.models import Base

    eng = make_engine(os.environ["DATABASE_URL"])
    Base.metadata.create_all(eng)
    yield eng
    eng.dispose()


@pytest.fixture(scope="session")
def store(environment):
    from app.services.storage import build_store

    return build_store()


@pytest.fixture(scope="session")
def seeded(engine, store):
    from app.seed import seed

    factory = sessionmaker(bind=engine, expire_on_commit=False, future=True)
    session = factory()
    try:
        rows = seed(session=session, store=store)
        session.commit()
        return [
            {
                "type": row.template_type,
                "version": row.version,
                "status": row.status,
                "file_key": row.file_key,
            }
            for row in rows
        ]
    finally:
        session.close()


@pytest.fixture()
def session(engine):
    """One transaction per test, rolled back afterwards."""
    connection = engine.connect()
    transaction = connection.begin()
    sess = Session(bind=connection, expire_on_commit=False, future=True)
    try:
        yield sess
    finally:
        sess.close()
        transaction.rollback()
        connection.close()


@pytest.fixture()
def client(engine, seeded):
    from fastapi.testclient import TestClient

    from app.main import create_app

    with TestClient(create_app()) as test_client:
        yield test_client


@pytest.fixture()
def soffice():
    from app.config import load_settings
    from app.services.convert import soffice_available

    if not soffice_available(load_settings().soffice_binary):
        pytest.skip("LibreOffice is not installed; PDF conversion tests need it")
    return load_settings().soffice_binary


def read_pdf_text(data: bytes) -> tuple[str, str]:
    from app.services.convert import pdf_extract_text

    return pdf_extract_text(data)
