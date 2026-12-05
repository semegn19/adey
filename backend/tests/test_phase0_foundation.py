"""Phase 0 foundation tests: config, security primitives, storage, notifications, and health."""

from datetime import timedelta
from pathlib import Path

import pytest
from httpx import AsyncClient

from app.adapters.notifications import SimulatedNotificationAdapter
from app.adapters.storage import LocalEncryptedStorageAdapter
from app.core.exceptions import UnauthorizedError
from app.core.security import (
    FieldEncryptor,
    create_jwt_token,
    decode_jwt_token,
    hash_password,
    verify_password,
)


async def test_health_endpoint(client: AsyncClient) -> None:
    resp = await client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["database"] == "connected"


def test_password_hashing_and_verification() -> None:
    hashed = hash_password("StrongPass!2026")
    assert hashed != "StrongPass!2026"
    assert verify_password("StrongPass!2026", hashed) is True
    assert verify_password("wrong", hashed) is False


def test_jwt_roundtrip_and_type_check() -> None:
    token = create_jwt_token(
        subject="guest:1234",
        token_type="guest",
        claims={"role": "guest"},
        expires_delta=timedelta(minutes=5),
    )
    decoded = decode_jwt_token(token, expected_type="guest")
    assert decoded["sub"] == "guest:1234"
    assert decoded["role"] == "guest"

    with pytest.raises(UnauthorizedError):
        decode_jwt_token(token, expected_type="access")


def test_field_encryptor_roundtrip_and_tamper() -> None:
    encryptor = FieldEncryptor()
    cipher = encryptor.encrypt_text("sensitive survivor narrative")
    assert "survivor" not in cipher
    assert encryptor.decrypt_text(cipher) == "sensitive survivor narrative"

    with pytest.raises(ValueError):
        encryptor.decrypt_text(cipher[:-4] + "AAAA")


async def test_local_encrypted_storage_roundtrip_and_traversal_guard(tmp_path: Path) -> None:
    storage = LocalEncryptedStorageAdapter(base_dir=tmp_path)
    secret_audio = b"OggS-fake-audio-payload"
    ref = await storage.save_encrypted(secret_audio, namespace="diary_audio", extension="ogg")

    raw_file = tmp_path / ref
    assert raw_file.is_file()
    assert secret_audio not in raw_file.read_bytes()

    decrypted = await storage.read_decrypted(ref)
    assert decrypted == secret_audio

    with pytest.raises(ValueError):
        await storage.read_decrypted("../outside.txt")

    assert await storage.delete(ref) is True
    assert await storage.delete(ref) is False


async def test_simulated_notification_discreet_default() -> None:
    adapter = SimulatedNotificationAdapter()
    result = await adapter.send(
        recipient="+251900000000",
        channel="sms",
        message="SOS alert from Alice",
        discreet=True,
    )
    assert result.delivered is True
    assert result.is_simulated is True
    assert result.channel == "sms"
