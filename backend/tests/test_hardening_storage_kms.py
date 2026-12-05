"""Tests for KMS envelope encryption, S3 storage adapter, and signed download tokens."""

import base64
import io
import os

import pytest
from cryptography.exceptions import InvalidTag

from app.adapters.storage import (
    S3EncryptedStorageAdapter,
    create_signed_download_token,
    verify_signed_download_token,
)
from app.core.config import Settings
from app.core.kms import (
    LocalKEKKMSProvider,
    decrypt_with_envelope,
    encrypt_with_envelope,
)


class _FakeS3Client:
    """In-memory S3 client stub matching boto3 s3 methods used by S3EncryptedStorageAdapter."""

    def __init__(self) -> None:
        self.buckets: dict[str, dict[str, bytes]] = {}

    def head_bucket(self, Bucket: str) -> None:
        if Bucket not in self.buckets:
            raise FileNotFoundError(Bucket)

    def create_bucket(self, Bucket: str) -> None:
        self.buckets.setdefault(Bucket, {})

    def put_object(self, Bucket: str, Key: str, Body: bytes, **_kwargs) -> None:
        self.buckets.setdefault(Bucket, {})[Key] = Body

    def get_object(self, Bucket: str, Key: str) -> dict[str, io.BytesIO]:
        bucket_map = self.buckets.get(Bucket, {})
        if Key not in bucket_map:
            raise FileNotFoundError(Key)
        return {"Body": io.BytesIO(bucket_map[Key])}

    def head_object(self, Bucket: str, Key: str) -> dict[str, int]:
        bucket_map = self.buckets.get(Bucket, {})
        if Key not in bucket_map:
            raise FileNotFoundError(Key)
        return {"ContentLength": len(bucket_map[Key])}

    def delete_object(self, Bucket: str, Key: str) -> None:
        self.buckets.get(Bucket, {}).pop(Key, None)


def test_kms_envelope_roundtrip_aad_and_key_rotation() -> None:
    key_v1 = base64.urlsafe_b64encode(os.urandom(32)).decode("ascii")
    key_v2 = base64.urlsafe_b64encode(os.urandom(32)).decode("ascii")

    kms_v1 = LocalKEKKMSProvider(key_v1, key_id="kek-v1")
    ciphertext = encrypt_with_envelope(b"secret-audio-bytes", aad="diary_audio/obj1", kms=kms_v1)

    with pytest.raises(InvalidTag):
        decrypt_with_envelope(ciphertext, aad="diary_audio/wrong-key", kms=kms_v1)

    kms_v2 = LocalKEKKMSProvider(key_v2, key_id="kek-v2", previous_keys={"kek-v1": key_v1})
    assert (
        decrypt_with_envelope(ciphertext, aad="diary_audio/obj1", kms=kms_v2)
        == b"secret-audio-bytes"
    )


async def test_s3_encrypted_storage_adapter_roundtrip_and_delete() -> None:
    key = base64.urlsafe_b64encode(os.urandom(32)).decode("ascii")
    kms = LocalKEKKMSProvider(key, key_id="kek-test")
    fake_s3 = _FakeS3Client()
    adapter = S3EncryptedStorageAdapter(bucket="test-bucket", kms=kms, client=fake_s3)

    ref = await adapter.save_encrypted(b"hello-s3-kms", namespace="safety_audio", extension="ogg")
    assert ref.startswith("safety_audio/")
    # Stored object must not contain plaintext
    stored_raw = fake_s3.buckets["test-bucket"][ref]
    assert b"hello-s3-kms" not in stored_raw

    assert await adapter.read_decrypted(ref) == b"hello-s3-kms"
    assert await adapter.delete(ref) is True
    assert await adapter.delete(ref) is False

    with pytest.raises(FileNotFoundError):
        await adapter.read_decrypted(ref)

    with pytest.raises(ValueError):
        await adapter.read_decrypted("../escape.enc")


def test_signed_download_token_and_production_settings_guardrail() -> None:
    token = create_signed_download_token("diary_audio/item.enc", subject="user-1", ttl_seconds=60)
    assert verify_signed_download_token(token, expected_subject="user-1") == "diary_audio/item.enc"

    with pytest.raises(ValueError):
        verify_signed_download_token(token, expected_subject="user-2")

    expired = create_signed_download_token("diary_audio/item.enc", subject="user-1", ttl_seconds=-5)
    with pytest.raises(ValueError):
        verify_signed_download_token(expired, expected_subject="user-1")

    with pytest.raises(ValueError, match="STORAGE_BACKEND"):
        Settings(
            APP_ENV="production",
            JWT_SECRET_KEY="x" * 40,
            FIELD_ENCRYPTION_KEY="y" * 44,
            STORAGE_BACKEND="local",
        )

    with pytest.raises(ValueError, match="RATE_LIMIT_BACKEND"):
        Settings(
            APP_ENV="production",
            JWT_SECRET_KEY="x" * 40,
            FIELD_ENCRYPTION_KEY="y" * 44,
            STORAGE_BACKEND="s3",
            KMS_MASTER_KEY="k" * 44,
            RATE_LIMIT_BACKEND="memory",
        )

    with pytest.raises(ValueError, match="ENABLE_RETENTION_WORKER"):
        Settings(
            APP_ENV="production",
            JWT_SECRET_KEY="x" * 40,
            FIELD_ENCRYPTION_KEY="y" * 44,
            STORAGE_BACKEND="s3",
            KMS_MASTER_KEY="k" * 44,
            RATE_LIMIT_BACKEND="redis",
            ENABLE_RETENTION_WORKER=False,
        )

    with pytest.raises(ValueError, match="DATABASE_URL"):
        Settings(
            APP_ENV="production",
            JWT_SECRET_KEY="x" * 40,
            FIELD_ENCRYPTION_KEY="y" * 44,
            STORAGE_BACKEND="s3",
            KMS_MASTER_KEY="k" * 44,
            RATE_LIMIT_BACKEND="redis",
            DATABASE_URL="postgresql+asyncpg://u:p@db.prod.example.com:5432/adey",
        )

    with pytest.raises(ValueError, match="S3_USE_SSL"):
        Settings(
            APP_ENV="production",
            JWT_SECRET_KEY="x" * 40,
            FIELD_ENCRYPTION_KEY="y" * 44,
            STORAGE_BACKEND="s3",
            KMS_MASTER_KEY="k" * 44,
            RATE_LIMIT_BACKEND="redis",
            S3_ENDPOINT_URL="https://s3.prod.example.com",
            S3_USE_SSL=False,
        )

    valid_prod = Settings(
        APP_ENV="production",
        JWT_SECRET_KEY="x" * 40,
        FIELD_ENCRYPTION_KEY="y" * 44,
        STORAGE_BACKEND="s3",
        KMS_MASTER_KEY="k" * 44,
        RATE_LIMIT_BACKEND="redis",
        DATABASE_URL="postgresql+asyncpg://u:p@db.prod.example.com:5432/adey?ssl=require",
        S3_ENDPOINT_URL="https://s3.prod.example.com",
        S3_USE_SSL=True,
    )
    assert valid_prod.ENABLE_RETENTION_WORKER is True


async def test_upload_bounded_read_and_magic_byte_validation() -> None:
    import io

    from fastapi import UploadFile

    from app.core.exceptions import AppError
    from app.core.uploads import (
        read_bounded_upload,
        validate_audio_upload,
        validate_evidence_upload,
    )

    assert validate_audio_upload("clip.webm", b"\x1a\x45\xdf\xa3test")[1] == "webm"
    assert validate_audio_upload("clip.ogg", b"OggS-audio")[1] == "ogg"
    assert validate_evidence_upload("scan.pdf", b"%PDF-1.4-scan")[1] == "pdf"
    assert validate_evidence_upload("id.png", b"\x89PNG\r\n\x1a\nimg")[1] == "png"

    with pytest.raises(AppError) as audio_err:
        validate_audio_upload("evil.ogg", b"<html><script>alert(1)</script></html>")
    assert audio_err.value.status_code == 415

    with pytest.raises(AppError) as pdf_err:
        validate_evidence_upload("malware.pdf", b"MZ\x90\x00not-a-pdf")
    assert pdf_err.value.status_code == 415

    # Chunked stream exceeding max_bytes fails with 413 without buffering all bytes
    oversized = UploadFile(filename="big.ogg", file=io.BytesIO(b"OggS" + (b"x" * 2048)))
    with pytest.raises(AppError) as size_err:
        await read_bounded_upload(oversized, max_bytes=1024, chunk_size=256)
    assert size_err.value.status_code == 413
