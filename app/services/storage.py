"""Object storage abstraction.

Two backends are provided:

* local  - writes objects below STORAGE_LOCAL_ROOT/<bucket>/ (used by tests and
           by single-node demos, no credentials needed);
* s3     - any S3 compatible endpoint (AWS S3, MinIO, OSS, COS ...).  Bucket and
           credentials are read from the environment only.

The rest of the service only talks to the ObjectStore protocol, so switching
backends is a configuration change.
"""

from __future__ import annotations

import os
import tempfile
from abc import ABC, abstractmethod
from pathlib import Path

from ..config import Settings, load_settings
from ..errors import StorageError


class ObjectStore(ABC):
    backend = "abstract"

    @abstractmethod
    def put(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        """Store bytes under key and return the key."""

    @abstractmethod
    def get(self, key: str) -> bytes:
        """Return the stored bytes."""

    @abstractmethod
    def exists(self, key: str) -> bool: ...

    def describe(self) -> str:  # pragma: no cover - informational
        return f"{self.backend}:{self.bucket}"


def _validate_key(key: str) -> str:
    normalised = key.replace("\\", "/").strip("/")
    if not normalised:
        raise StorageError("object key must not be empty")
    if ".." in normalised.split("/"):
        raise StorageError(f"object key must not contain '..': {key!r}")
    if normalised.startswith("/"):
        raise StorageError(f"object key must be relative: {key!r}")
    return normalised


class LocalObjectStore(ObjectStore):
    """Filesystem backend with atomic writes; used for local runs and tests."""

    backend = "local"

    def __init__(self, root: Path | str, bucket: str) -> None:
        self.bucket = bucket
        self.root = Path(root)

    def _target(self, key: str) -> Path:
        return self.root / self.bucket / _validate_key(key)

    def put(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        normalised = _validate_key(key)
        target = self._target(normalised)
        target.parent.mkdir(parents=True, exist_ok=True)
        handle, tmp_name = tempfile.mkstemp(dir=str(target.parent), suffix=".part")
        try:
            with os.fdopen(handle, "wb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(tmp_name, target)
        except BaseException:
            Path(tmp_name).unlink(missing_ok=True)
            raise
        return normalised

    def get(self, key: str) -> bytes:
        target = self._target(key)
        try:
            return target.read_bytes()
        except FileNotFoundError as exc:
            raise StorageError(f"object not found: {key}") from exc

    def exists(self, key: str) -> bool:
        return self._target(key).is_file()


class S3ObjectStore(ObjectStore):
    """S3 compatible backend; bucket, endpoint and credentials come from env."""

    backend = "s3"

    def __init__(self, settings: Settings) -> None:
        missing = [
            name
            for name, value in (
                ("STORAGE_BUCKET", settings.storage_bucket),
                ("STORAGE_S3_ACCESS_KEY_ID", settings.s3_access_key_id),
                ("STORAGE_S3_SECRET_ACCESS_KEY", settings.s3_secret_access_key),
            )
            if not value
        ]
        if missing:
            raise StorageError(
                "S3 backend requires these environment variables: " + ", ".join(missing)
            )
        self.bucket = settings.storage_bucket
        self.prefix = settings.s3_prefix
        self._endpoint_url = settings.s3_endpoint_url
        self._region = settings.s3_region
        self._access_key = settings.s3_access_key_id
        self._secret_key = settings.s3_secret_access_key
        self._client = None

    def _s3(self):
        if self._client is None:
            try:
                import boto3
            except ImportError as exc:  # pragma: no cover - dependency guard
                raise StorageError("boto3 is required for the S3 backend") from exc
            self._client = boto3.session.Session().client(
                "s3",
                endpoint_url=self._endpoint_url,
                region_name=self._region,
                aws_access_key_id=self._access_key,
                aws_secret_access_key=self._secret_key,
            )
        return self._client

    def _key(self, key: str) -> str:
        normalised = _validate_key(key)
        return f"{self.prefix}/{normalised}" if self.prefix else normalised

    def put(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        normalised = _validate_key(key)
        self._s3().put_object(
            Bucket=self.bucket,
            Key=self._key(normalised),
            Body=data,
            ContentType=content_type,
        )
        return normalised

    def get(self, key: str) -> bytes:
        try:
            response = self._s3().get_object(Bucket=self.bucket, Key=self._key(key))
        except Exception as exc:  # botocore ClientError and friends
            raise StorageError(f"failed to read object {key!r}: {exc}") from exc
        return response["Body"].read()

    def exists(self, key: str) -> bool:
        try:
            self._s3().head_object(Bucket=self.bucket, Key=self._key(key))
            return True
        except Exception:
            return False


def build_store(settings: Settings | None = None) -> ObjectStore:
    settings = settings or load_settings()
    backend = settings.storage_backend
    if backend == "local":
        return LocalObjectStore(settings.storage_local_root, settings.storage_bucket)
    if backend == "s3":
        return S3ObjectStore(settings)
    raise StorageError(f"unknown STORAGE_BACKEND {backend!r}; expected 'local' or 's3'")
