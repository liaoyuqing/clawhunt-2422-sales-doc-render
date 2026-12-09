"""Object store: local backend behaviour and S3 environment-only configuration."""

from __future__ import annotations

import pytest

from app.config import load_settings
from app.errors import StorageError
from app.services.storage import LocalObjectStore, S3ObjectStore, build_store


def test_local_store_roundtrip(tmp_path) -> None:
    store = LocalObjectStore(tmp_path, "bucket-a")
    key = "sales-docs/org/quote/v1/abc.pdf"
    store.put(key, b"%PDF-1.4 test", "application/pdf")
    assert store.exists(key)
    assert store.get(key) == b"%PDF-1.4 test"
    assert (tmp_path / "bucket-a" / key).is_file()


def test_local_store_rejects_traversal(tmp_path) -> None:
    store = LocalObjectStore(tmp_path, "bucket-a")
    with pytest.raises(StorageError):
        store.put("../escape.pdf", b"x")


def test_local_store_missing_key(tmp_path) -> None:
    store = LocalObjectStore(tmp_path, "bucket-a")
    with pytest.raises(StorageError):
        store.get("nope.pdf")


def test_s3_backend_requires_environment_credentials(monkeypatch) -> None:
    monkeypatch.setenv("STORAGE_BACKEND", "s3")
    monkeypatch.setenv("STORAGE_BUCKET", "demo-bucket")
    monkeypatch.delenv("STORAGE_S3_ACCESS_KEY_ID", raising=False)
    monkeypatch.delenv("STORAGE_S3_SECRET_ACCESS_KEY", raising=False)
    with pytest.raises(StorageError) as excinfo:
        S3ObjectStore(load_settings())
    message = str(excinfo.value)
    assert "STORAGE_S3_ACCESS_KEY_ID" in message
    assert "STORAGE_S3_SECRET_ACCESS_KEY" in message


def test_unknown_backend_is_rejected(monkeypatch) -> None:
    monkeypatch.setenv("STORAGE_BACKEND", "ftp")
    with pytest.raises(StorageError):
        build_store(load_settings())


def test_build_store_reads_environment(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.setenv("STORAGE_LOCAL_ROOT", str(tmp_path))
    monkeypatch.setenv("STORAGE_BUCKET", "env-bucket")
    store = build_store(load_settings())
    assert isinstance(store, LocalObjectStore)
    assert store.bucket == "env-bucket"
    assert store.root == tmp_path
