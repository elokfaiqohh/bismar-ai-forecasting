"""Dataset file storage backends (local filesystem for dev, Cloudflare R2 for production).

R2 is S3-compatible; credentials are read from environment variables and never exposed.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


class DatasetStorageError(RuntimeError):
    """Raised when a dataset storage operation fails."""


class DatasetStorage(Protocol):
    backend_name: str

    def put_bytes(self, key: str, data: bytes, content_type: str = "text/csv") -> None: ...

    def get_bytes(self, key: str) -> bytes: ...

    def exists(self, key: str) -> bool: ...

    def delete(self, key: str) -> None: ...


def _normalize_key(key: str) -> str:
    clean = key.replace("\\", "/").lstrip("/")
    parts = [p for p in clean.split("/") if p not in ("", ".")]
    if not parts or any(p == ".." for p in parts):
        raise DatasetStorageError("Invalid storage key.")
    return "/".join(parts)


@dataclass
class LocalDatasetStorage:
    base_dir: Path
    backend_name: str = "local"

    def __post_init__(self) -> None:
        self.base_dir = Path(self.base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _resolve(self, key: str) -> Path:
        safe = _normalize_key(key)
        # Store under base_dir; keep only filename nesting within base_dir.
        return self.base_dir / Path(safe)

    def put_bytes(self, key: str, data: bytes, content_type: str = "text/csv") -> None:
        path = self._resolve(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_bytes(data)
        tmp.replace(path)

    def get_bytes(self, key: str) -> bytes:
        path = self._resolve(key)
        if not path.is_file():
            raise DatasetStorageError(f"Dataset file not found in local storage: {path.name}")
        return path.read_bytes()

    def exists(self, key: str) -> bool:
        return self._resolve(key).is_file()

    def delete(self, key: str) -> None:
        path = self._resolve(key)
        if path.is_file():
            path.unlink()


class R2DatasetStorage:
    backend_name = "r2"

    def __init__(
        self,
        *,
        bucket: str,
        endpoint_url: str,
        access_key_id: str,
        secret_access_key: str,
        region_name: str = "auto",
        prefix: str = "datasets",
    ) -> None:
        try:
            import boto3  # type: ignore
            from botocore.config import Config  # type: ignore
        except Exception as exc:  # pragma: no cover - depends on env
            raise DatasetStorageError(
                "R2 storage requires boto3. Install backend dependencies including boto3."
            ) from exc

        self.bucket = bucket
        self.prefix = _normalize_key(prefix) if prefix.strip() else ""
        self._client = boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            aws_access_key_id=access_key_id,
            aws_secret_access_key=secret_access_key,
            region_name=region_name,
            config=Config(signature_version="s3v4"),
        )

    def _full_key(self, key: str) -> str:
        safe = _normalize_key(key)
        if self.prefix:
            if safe == self.prefix or safe.startswith(self.prefix + "/"):
                return safe
            return f"{self.prefix}/{safe}"
        return safe

    def put_bytes(self, key: str, data: bytes, content_type: str = "text/csv") -> None:
        full_key = self._full_key(key)
        try:
            self._client.put_object(
                Bucket=self.bucket,
                Key=full_key,
                Body=data,
                ContentType=content_type,
            )
        except Exception as exc:
            raise DatasetStorageError(f"Failed to upload dataset to R2 ({full_key}).") from exc

    def get_bytes(self, key: str) -> bytes:
        full_key = self._full_key(key)
        try:
            obj = self._client.get_object(Bucket=self.bucket, Key=full_key)
            return obj["Body"].read()
        except Exception as exc:
            raise DatasetStorageError(f"Failed to download dataset from R2 ({full_key}).") from exc

    def exists(self, key: str) -> bool:
        full_key = self._full_key(key)
        try:
            self._client.head_object(Bucket=self.bucket, Key=full_key)
            return True
        except Exception as exc:
            response = getattr(exc, "response", None) or {}
            status = (response.get("ResponseMetadata") or {}).get("HTTPStatusCode")
            code = str((response.get("Error") or {}).get("Code", ""))
            if status == 404 or code in {"404", "NoSuchKey", "NotFound", "NotFoundError"}:
                return False
            msg = str(exc)
            if "Not Found" in msg or "NoSuchKey" in msg or "404" in msg:
                return False
            raise DatasetStorageError(f"Failed to check dataset object in R2 ({full_key}).") from exc

    def delete(self, key: str) -> None:
        full_key = self._full_key(key)
        try:
            self._client.delete_object(Bucket=self.bucket, Key=full_key)
        except Exception as exc:
            raise DatasetStorageError(f"Failed to delete dataset from R2 ({full_key}).") from exc


def _build_r2_storage_from_env() -> R2DatasetStorage:
    bucket = os.getenv("R2_BUCKET_NAME", "").strip()
    access_key_id = os.getenv("R2_ACCESS_KEY_ID", "").strip()
    secret_access_key = os.getenv("R2_SECRET_ACCESS_KEY", "").strip()
    endpoint_url = os.getenv("R2_ENDPOINT_URL", "").strip()
    account_id = os.getenv("R2_ACCOUNT_ID", "").strip()
    prefix = os.getenv("R2_PREFIX", "datasets").strip() or "datasets"
    region_name = os.getenv("R2_REGION", "auto").strip() or "auto"

    if not endpoint_url and account_id:
        endpoint_url = f"https://{account_id}.r2.cloudflarestorage.com"

    missing = []
    if not bucket:
        missing.append("R2_BUCKET_NAME")
    if not access_key_id:
        missing.append("R2_ACCESS_KEY_ID")
    if not secret_access_key:
        missing.append("R2_SECRET_ACCESS_KEY")
    if not endpoint_url:
        missing.append("R2_ENDPOINT_URL or R2_ACCOUNT_ID")
    if missing:
        raise DatasetStorageError(
            "R2 storage is configured but missing required environment variables: " + ", ".join(missing)
        )

    return R2DatasetStorage(
        bucket=bucket,
        endpoint_url=endpoint_url,
        access_key_id=access_key_id,
        secret_access_key=secret_access_key,
        region_name=region_name,
        prefix=prefix,
    )


def get_dataset_storage(*, storage_dir: Path | None = None) -> DatasetStorage:
    """Select storage backend.

    - default/local: filesystem under backend/storage/datasets (dev-safe)
    - r2: Cloudflare R2 (S3-compatible) for persistent production storage

    If storage_dir is provided explicitly (tests/local callers), local storage is used.
    """
    if storage_dir is not None:
        return LocalDatasetStorage(base_dir=storage_dir)

    backend = os.getenv("DATASET_STORAGE_BACKEND", "local").strip().lower()
    if backend == "r2":
        return _build_r2_storage_from_env()

    local_dir = os.getenv("DATASET_STORAGE_LOCAL_DIR", "").strip()
    base_dir = Path(local_dir) if local_dir else Path(__file__).resolve().parents[2] / "storage" / "datasets"
    return LocalDatasetStorage(base_dir=base_dir)
