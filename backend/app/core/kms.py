"""KMS envelope encryption providers for encrypted object storage (TBD-07, NFR-003)."""

import base64
import json
import os
from abc import ABC, abstractmethod
from dataclasses import dataclass

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import Settings, get_settings

ENVELOPE_MAGIC = b"BRUHENC1\n"


@dataclass(frozen=True, slots=True)
class EnvelopeEncryptedPayload:
    """Serialized envelope-encrypted object layout."""

    key_id: str
    kms_provider: str
    wrapped_dek: bytes
    nonce: bytes
    ciphertext: bytes

    def to_bytes(self) -> bytes:
        header = json.dumps(
            {
                "v": 1,
                "kms_provider": self.kms_provider,
                "key_id": self.key_id,
                "wrapped_dek": base64.b64encode(self.wrapped_dek).decode("ascii"),
                "nonce": base64.b64encode(self.nonce).decode("ascii"),
            },
            separators=(",", ":"),
        ).encode("utf-8")
        return ENVELOPE_MAGIC + len(header).to_bytes(4, "big") + header + self.ciphertext

    @classmethod
    def from_bytes(cls, raw: bytes) -> "EnvelopeEncryptedPayload":
        if not raw.startswith(ENVELOPE_MAGIC):
            raise ValueError("Invalid encrypted object envelope header.")
        pos = len(ENVELOPE_MAGIC)
        if len(raw) < pos + 4:
            raise ValueError("Truncated encrypted object envelope.")
        header_len = int.from_bytes(raw[pos : pos + 4], "big")
        pos += 4
        if len(raw) < pos + header_len:
            raise ValueError("Truncated encrypted object envelope metadata.")
        header = json.loads(raw[pos : pos + header_len].decode("utf-8"))
        ciphertext = raw[pos + header_len :]
        return cls(
            key_id=str(header["key_id"]),
            kms_provider=str(header["kms_provider"]),
            wrapped_dek=base64.b64decode(header["wrapped_dek"]),
            nonce=base64.b64decode(header["nonce"]),
            ciphertext=ciphertext,
        )


class KMSProvider(ABC):
    """Abstract Key Management Service interface for per-object DEK wrapping."""

    provider_name: str
    key_id: str

    @abstractmethod
    def generate_data_key(self) -> tuple[bytes, bytes]:
        """Return (plaintext_256bit_dek, wrapped_dek_bytes)."""

    @abstractmethod
    def decrypt_data_key(self, wrapped_dek: bytes, *, key_id: str | None = None) -> bytes:
        """Unwrap a previously wrapped DEK."""


class LocalKEKKMSProvider(KMSProvider):
    """Envelope KEK provider using AES-256-GCM wrapping with a configured master key."""

    provider_name = "local_kek"

    def __init__(
        self,
        master_key_b64: str | None = None,
        *,
        key_id: str | None = None,
        previous_keys: dict[str, str] | None = None,
    ) -> None:
        settings = get_settings()
        self.key_id = key_id or settings.KMS_KEY_ID
        raw_b64 = master_key_b64 or settings.KMS_MASTER_KEY
        self._keys: dict[str, bytes] = {self.key_id: self._decode_key(raw_b64)}
        for old_id, old_b64 in (previous_keys or {}).items():
            self._keys[old_id] = self._decode_key(old_b64)

    @staticmethod
    def _decode_key(key_b64: str) -> bytes:
        raw = base64.urlsafe_b64decode(key_b64.encode("ascii"))
        if len(raw) != 32:
            raise ValueError("KMS_MASTER_KEY must decode to exactly 32 bytes (256-bit AES key).")
        return raw

    def generate_data_key(self) -> tuple[bytes, bytes]:
        plaintext_dek = AESGCM.generate_key(bit_length=256)
        nonce = os.urandom(12)
        aad = self.key_id.encode("utf-8")
        wrapped = nonce + AESGCM(self._keys[self.key_id]).encrypt(nonce, plaintext_dek, aad)
        return plaintext_dek, wrapped

    def decrypt_data_key(self, wrapped_dek: bytes, *, key_id: str | None = None) -> bytes:
        target_key_id = key_id or self.key_id
        kek = self._keys.get(target_key_id)
        if kek is None:
            raise ValueError(f"Unknown KMS key_id for decryption: {target_key_id}")
        if len(wrapped_dek) < 13:
            raise ValueError("Invalid wrapped DEK payload.")
        nonce, ct = wrapped_dek[:12], wrapped_dek[12:]
        return AESGCM(kek).decrypt(nonce, ct, target_key_id.encode("utf-8"))


class AWSKMSProvider(KMSProvider):
    """Production KMS provider backed by AWS KMS GenerateDataKey / Decrypt."""

    provider_name = "aws_kms"

    def __init__(self, key_id: str | None = None, region_name: str | None = None) -> None:
        import boto3

        settings = get_settings()
        self.key_id = key_id or settings.KMS_KEY_ID
        self._client = boto3.client("kms", region_name=region_name or settings.S3_REGION)

    def generate_data_key(self) -> tuple[bytes, bytes]:
        resp = self._client.generate_data_key(KeyId=self.key_id, KeySpec="AES_256")
        return bytes(resp["Plaintext"]), bytes(resp["CiphertextBlob"])

    def decrypt_data_key(self, wrapped_dek: bytes, *, key_id: str | None = None) -> bytes:
        resp = self._client.decrypt(CiphertextBlob=wrapped_dek)
        return bytes(resp["Plaintext"])


def get_kms_provider(settings: Settings | None = None) -> KMSProvider:
    """Instantiate the configured KMS provider."""
    cfg = settings or get_settings()
    if cfg.KMS_PROVIDER == "aws_kms":
        return AWSKMSProvider(key_id=cfg.KMS_KEY_ID, region_name=cfg.S3_REGION)
    return LocalKEKKMSProvider(master_key_b64=cfg.KMS_MASTER_KEY, key_id=cfg.KMS_KEY_ID)


def encrypt_with_envelope(
    data: bytes,
    *,
    aad: str,
    kms: KMSProvider,
) -> bytes:
    """Encrypt object bytes using a fresh per-object DEK wrapped by KMS."""
    dek, wrapped_dek = kms.generate_data_key()
    nonce = os.urandom(12)
    ciphertext = AESGCM(dek).encrypt(nonce, data, aad.encode("utf-8"))
    return EnvelopeEncryptedPayload(
        key_id=kms.key_id,
        kms_provider=kms.provider_name,
        wrapped_dek=wrapped_dek,
        nonce=nonce,
        ciphertext=ciphertext,
    ).to_bytes()


def decrypt_with_envelope(
    raw: bytes,
    *,
    aad: str,
    kms: KMSProvider,
) -> bytes:
    """Unwrap DEK via KMS and decrypt object bytes, verifying AAD."""
    envelope = EnvelopeEncryptedPayload.from_bytes(raw)
    dek = kms.decrypt_data_key(envelope.wrapped_dek, key_id=envelope.key_id)
    return AESGCM(dek).decrypt(envelope.nonce, envelope.ciphertext, aad.encode("utf-8"))
