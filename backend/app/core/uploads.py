"""Bounded upload streaming and magic-byte content validation helpers (C7)."""

from pathlib import Path

from fastapi import UploadFile, status

from app.core.exceptions import AppError

MAX_AUDIO_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB
MAX_EVIDENCE_UPLOAD_BYTES = 15 * 1024 * 1024  # 15 MB

ALLOWED_AUDIO_EXTENSIONS: frozenset[str] = frozenset(
    {"webm", "ogg", "opus", "mp3", "wav", "m4a", "mp4", "aac"}
)
ALLOWED_EVIDENCE_EXTENSIONS: frozenset[str] = frozenset({"pdf", "png", "jpg", "jpeg"})


async def read_bounded_upload(
    upload: UploadFile,
    *,
    max_bytes: int,
    chunk_size: int = 65_536,
) -> bytes:
    """Stream-read an uploaded file with a hard byte ceiling regardless of Content-Length."""
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await upload.read(chunk_size)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise AppError(
                f"Uploaded file exceeds the {max_bytes // (1024 * 1024)} MB limit.",
                code="payload_too_large",
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            )
        chunks.append(chunk)
    content = b"".join(chunks)
    if not content:
        raise AppError(
            "Uploaded file is empty.",
            code="empty_file",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return content


def _has_audio_signature(ext: str, content: bytes) -> bool:
    if ext == "webm":
        return content.startswith(b"\x1a\x45\xdf\xa3")
    if ext in ("ogg", "opus"):
        return content.startswith(b"OggS")
    if ext == "wav":
        return len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WAVE"
    if ext == "mp3":
        return content.startswith(b"ID3") or (
            len(content) >= 2 and content[0] == 0xFF and (content[1] & 0xE0) == 0xE0
        )
    if ext in ("m4a", "mp4"):
        return len(content) >= 12 and content[4:8] == b"ftyp"
    if ext == "aac":
        return (
            content.startswith(b"ID3")
            or (len(content) >= 2 and content[0] == 0xFF and (content[1] & 0xF0) == 0xF0)
            or (len(content) >= 12 and content[4:8] == b"ftyp")
        )
    return False


def validate_audio_upload(
    filename: str | None,
    content: bytes,
    *,
    max_bytes: int = MAX_AUDIO_UPLOAD_BYTES,
) -> tuple[str, str]:
    """Validate audio upload size, extension allowlist, and magic bytes."""
    if not content:
        raise AppError("Uploaded audio clip is empty.", code="empty_file")
    if len(content) > max_bytes:
        raise AppError(
            "Uploaded audio exceeds size limit.",
            code="payload_too_large",
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
        )
    safe_name = Path(filename or "recording.ogg").name[:255] or "recording.ogg"
    ext = Path(safe_name).suffix.lstrip(".").lower()
    if ext not in ALLOWED_AUDIO_EXTENSIONS or not _has_audio_signature(ext, content):
        raise AppError(
            "Unsupported or invalid audio file signature.",
            code="unsupported_file_type",
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
        )
    return safe_name, ext


def validate_evidence_upload(
    filename: str | None,
    content: bytes,
    *,
    max_bytes: int = MAX_EVIDENCE_UPLOAD_BYTES,
) -> tuple[str, str]:
    """Validate verification evidence size, extension allowlist, and magic bytes."""
    if not content:
        raise AppError("Uploaded evidence file is empty.", code="empty_file")
    if len(content) > max_bytes:
        raise AppError(
            "Uploaded evidence exceeds size limit.",
            code="payload_too_large",
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
        )
    safe_name = Path(filename or "evidence.pdf").name[:255] or "evidence.pdf"
    ext = Path(safe_name).suffix.lstrip(".").lower()
    if ext not in ALLOWED_EVIDENCE_EXTENSIONS:
        raise AppError(
            "Only PDF, PNG, or JPG evidence files are permitted.",
            code="unsupported_file_type",
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
        )
    valid_magic = (
        (ext == "pdf" and content.startswith(b"%PDF-"))
        or (ext == "png" and content.startswith(b"\x89PNG\r\n\x1a\n"))
        or (ext in ("jpg", "jpeg") and content.startswith(b"\xff\xd8\xff"))
    )
    if not valid_magic:
        raise AppError(
            "Evidence file content does not match a valid PDF, PNG, or JPG header.",
            code="unsupported_file_type",
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
        )
    return safe_name, ext
