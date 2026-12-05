"""Encrypted media/evidence storage adapter interface (TBD-07, NFR-003).

Supports:
- LocalEncryptedStorageAdapter (development/test fallback)
- S3EncryptedStorageAdapter (S3 / MinIO object storage with KMS envelope encryption)
"""

import asyncio
import secrets
from abc import ABC, abstractmethod
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import jwt

from app.core.config import Settings, get_settings
from app.core.kms import (
    KMSProvider,
    decrypt_with_envelope,
    encrypt_with_envelope,
    get_kms_provider,
)
from app.core.security import FieldEncryptor


class StorageAdapter(ABC):
    """Abstract storage interface for encrypted audio and verification evidence."""

    @abstractmethod
    async def save_encrypted(self, data: bytes, *, namespace: str, extension: str = "bin") -> str:
        """Encrypt and persist bytes, returning an opaque storage reference."""

    @abstractmethod
    async def read_decrypted(self, storage_ref: str) -> bytes:
        """Retrieve and decrypt bytes for an opaque storage reference."""

    @abstractmethod
    async def delete(self, storage_ref: str) -> bool:
        """Delete a stored object by reference. Returns True if removed."""


def _sanitize_ns_ext(namespace: str, extension: str) -> tuple[str, str]:
    safe_ns = "".join(ch for ch in namespace if ch.isalnum() or ch in ("-", "_")) or "misc"
    safe_ext = "".join(ch for ch in extension if ch.isalnum()) or "bin"
    return safe_ns, safe_ext


def create_signed_download_token(
    storage_ref: str,
    *,
    subject: str,
    ttl_seconds: int | None = None,
    settings: Settings | None = None,
) -> str:
    """Issue a short-lived HMAC-signed token authorizing download of a specific storage_ref."""
    cfg = settings or get_settings()
    ttl = ttl_seconds if ttl_seconds is not None else cfg.SIGNED_DOWNLOAD_TTL_SECONDS
    now = datetime.now(UTC)
    payload = {
        "sub": subject,
        "ref": storage_ref,
        "type": "storage_download",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=ttl)).timestamp()),
    }
    return jwt.encode(payload, cfg.JWT_SECRET_KEY, algorithm=cfg.JWT_ALGORITHM)


def verify_signed_download_token(
    token: str,
    *,
    expected_subject: str | None = None,
    settings: Settings | None = None,
) -> str:
    """Validate a signed download token and return the authorized storage_ref."""
    cfg = settings or get_settings()
    try:
        payload = jwt.decode(token, cfg.JWT_SECRET_KEY, algorithms=[cfg.JWT_ALGORITHM])
    except jwt.PyJWTError as exc:
        raise ValueError("Invalid or expired download token.") from exc
    if payload.get("type") != "storage_download" or not payload.get("ref"):
        raise ValueError("Invalid download token payload.")
    if expected_subject is not None and payload.get("sub") != expected_subject:
        raise ValueError("Download token subject mismatch.")
    return str(payload["ref"])


class LocalEncryptedStorageAdapter(StorageAdapter):
    """Stores Fernet/AES-encrypted payloads inside a local directory (dev/test)."""

    def __init__(
        self,
        base_dir: Path | None = None,
        encryptor: FieldEncryptor | None = None,
    ) -> None:
        settings = get_settings()
        self._base_dir = (base_dir or settings.LOCAL_STORAGE_DIR).resolve()
        self._base_dir.mkdir(parents=True, exist_ok=True)
        self._encryptor = encryptor or FieldEncryptor()

    def _resolve_safe_path(self, storage_ref: str) -> Path:
        """Prevent path traversal outside the configured encrypted storage root."""
        candidate = (self._base_dir / storage_ref).resolve()
        if not candidate.is_relative_to(self._base_dir):
            raise ValueError("Invalid storage reference path.")
        return candidate

    async def save_encrypted(self, data: bytes, *, namespace: str, extension: str = "bin") -> str:
        safe_ns, safe_ext = _sanitize_ns_ext(namespace, extension)
        filename = f"{secrets.token_hex(16)}.{safe_ext}.enc"
        rel_ref = f"{safe_ns}/{filename}"
        target = self._resolve_safe_path(rel_ref)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(self._encryptor.encrypt_bytes(data))
        return rel_ref

    async def read_decrypted(self, storage_ref: str) -> bytes:
        target = self._resolve_safe_path(storage_ref)
        if not target.is_file():
            raise FileNotFoundError(f"Stored object not found: {storage_ref}")
        return self._encryptor.decrypt_bytes(target.read_bytes())

    async def delete(self, storage_ref: str) -> bool:
        target = self._resolve_safe_path(storage_ref)
        if target.is_file():
            target.unlink()
            return True
        return False


class S3EncryptedStorageAdapter(StorageAdapter):
    """S3 / MinIO object storage with per-object KMS envelope encryption (TBD-07, NFR-003)."""

    def __init__(
        self,
        *,
        bucket: str | None = None,
        kms: KMSProvider | None = None,
        client: Any | None = None,
        settings: Settings | None = None,
    ) -> None:
        cfg = settings or get_settings()
        self._bucket = bucket or cfg.S3_BUCKET
        self._kms = kms or get_kms_provider(cfg)
        if client is not None:
            self._client = client
        else:
            import boto3
            from botocore.config import Config

            self._client = boto3.client(
                "s3",
                endpoint_url=cfg.S3_ENDPOINT_URL or None,
                region_name=cfg.S3_REGION,
                aws_access_key_id=cfg.S3_ACCESS_KEY or None,
                aws_secret_access_key=cfg.S3_SECRET_KEY or None,
                use_ssl=cfg.S3_USE_SSL,
                config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
            )
        self._bucket_verified = False

    def _ensure_bucket_sync(self) -> None:
        if self._bucket_verified:
            return
        try:
            self._client.head_bucket(Bucket=self._bucket)
        except Exception:
            self._client.create_bucket(Bucket=self._bucket)
        self._bucket_verified = True

    @staticmethod
    def _validate_key(storage_ref: str) -> str:
        clean = storage_ref.lstrip("/")
        if not clean or ".." in Path(clean).parts or "\\" in clean:
            raise ValueError("Invalid S3 storage reference key.")
        return clean

    async def save_encrypted(self, data: bytes, *, namespace: str, extension: str = "bin") -> str:
        safe_ns, safe_ext = _sanitize_ns_ext(namespace, extension)
        object_key = f"{safe_ns}/{secrets.token_hex(16)}.{safe_ext}.enc"
        envelope_bytes = encrypt_with_envelope(data, aad=object_key, kms=self._kms)

        def _put() -> None:
            self._ensure_bucket_sync()
            self._client.put_object(
                Bucket=self._bucket,
                Key=object_key,
                Body=envelope_bytes,
                ContentType="application/octet-stream",
                ServerSideEncryption="AES256",
            )

        await asyncio.to_thread(_put)
        return object_key

    async def read_decrypted(self, storage_ref: str) -> bytes:
        object_key = self._validate_key(storage_ref)

        def _get() -> bytes:
            try:
                resp = self._client.get_object(Bucket=self._bucket, Key=object_key)
                return bytes(resp["Body"].read())
            except Exception as exc:
                code = getattr(exc, "response", {}).get("Error", {}).get("Code")
                if code in ("NoSuchKey", "404") or isinstance(exc, FileNotFoundError):
                    raise FileNotFoundError(f"Stored object not found: {storage_ref}") from exc
                raise

        raw = await asyncio.to_thread(_get)
        return decrypt_with_envelope(raw, aad=object_key, kms=self._kms)

    async def delete(self, storage_ref: str) -> bool:
        object_key = self._validate_key(storage_ref)

        def _del() -> bool:
            try:
                self._client.head_object(Bucket=self._bucket, Key=object_key)
            except Exception:
                return False
            self._client.delete_object(Bucket=self._bucket, Key=object_key)
            return True

        return await asyncio.to_thread(_del)


def get_storage_adapter() -> StorageAdapter:
    """FastAPI dependency returning the configured encrypted storage adapter."""
    settings = get_settings()
    if settings.STORAGE_BACKEND == "s3":
        return S3EncryptedStorageAdapter(settings=settings)
    return LocalEncryptedStorageAdapter()
