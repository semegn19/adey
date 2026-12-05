"""Cryptographic primitives: password hashing, JWT tokens, and field encryption."""

import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from cryptography.fernet import Fernet, InvalidToken
from pwdlib import PasswordHash

from app.core.config import get_settings
from app.core.exceptions import UnauthorizedError

_password_hash = PasswordHash.recommended()


def hash_password(plain_password: str) -> str:
    """Hash a user password using Argon2id."""
    return _password_hash.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored Argon2id hash."""
    return _password_hash.verify(plain_password, password_hash)


def generate_refresh_token() -> str:
    """Generate a high-entropy opaque refresh token."""
    return secrets.token_urlsafe(48)


def hash_token(raw_token: str) -> str:
    """Hash an opaque token with SHA-256 before storing in the database."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def blind_index(value: str, *, key: str | None = None) -> str:
    """Compute a deterministic HMAC-SHA256 blind index for encrypted contact lookups."""
    raw_key = (key or get_settings().FIELD_ENCRYPTION_KEY).encode("ascii")
    subkey = hashlib.sha256(b"adey-blind-index-v1:" + raw_key).digest()
    canonical = value.strip().lower().encode("utf-8")
    return hmac.new(subkey, canonical, hashlib.sha256).hexdigest()


def create_jwt_token(
    *,
    subject: str,
    token_type: str,
    claims: dict[str, Any] | None = None,
    expires_delta: timedelta,
) -> str:
    """Sign a JWT access or guest session token."""
    settings = get_settings()
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": subject,
        "type": token_type,
        "iat": int(now.timestamp()),
        "exp": int((now + expires_delta).timestamp()),
        "jti": secrets.token_hex(12),
    }
    if claims:
        payload.update(claims)
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_jwt_token(token: str, expected_type: str | None = None) -> dict[str, Any]:
    """Validate and decode a JWT token, raising UnauthorizedError on any failure."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
    except jwt.PyJWTError as exc:
        raise UnauthorizedError("Invalid or expired token.") from exc

    if expected_type is not None and payload.get("type") != expected_type:
        raise UnauthorizedError("Unexpected token type.")
    return payload


class FieldEncryptor:
    """Symmetric authenticated encryption for sensitive fields and stored blobs."""

    def __init__(self, key: str | None = None) -> None:
        raw_key = key or get_settings().FIELD_ENCRYPTION_KEY
        self._fernet = Fernet(raw_key.encode("ascii"))

    def encrypt_bytes(self, data: bytes) -> bytes:
        """Encrypt raw bytes."""
        return self._fernet.encrypt(data)

    def decrypt_bytes(self, token: bytes) -> bytes:
        """Decrypt encrypted bytes."""
        try:
            return self._fernet.decrypt(token)
        except InvalidToken as exc:
            raise ValueError("Unable to decrypt payload with configured key.") from exc

    def encrypt_text(self, text: str) -> str:
        """Encrypt a UTF-8 string and return an ASCII-safe token."""
        return self.encrypt_bytes(text.encode("utf-8")).decode("ascii")

    def decrypt_text(self, token: str) -> str:
        """Decrypt an encrypted string token back to UTF-8 text."""
        return self.decrypt_bytes(token.encode("ascii")).decode("utf-8")
