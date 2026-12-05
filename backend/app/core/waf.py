"""Application-layer WAF guards and security response headers (NFR-010)."""

from urllib.parse import unquote

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from app.core.config import Settings, get_settings

_SUSPICIOUS_PATH_TOKENS = ("..", "\x00", "\\")


class SecurityHeadersAndWAFMiddleware(BaseHTTPMiddleware):
    """Enforce body-size limits, basic WAF path/payload checks, and security headers."""

    def __init__(self, app, *, settings: Settings | None = None) -> None:
        super().__init__(app)
        self._settings = settings or get_settings()

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        raw_path = request.url.path
        decoded_path = unquote(raw_path)
        if any(tok in raw_path or tok in decoded_path for tok in _SUSPICIOUS_PATH_TOKENS):
            return JSONResponse(
                status_code=400,
                content={
                    "error": {
                        "code": "waf_blocked_request",
                        "message": "Malformed or unsafe request path.",
                        "details": {},
                    }
                },
            )

        content_length_hdr = request.headers.get("content-length")
        if content_length_hdr is not None:
            try:
                content_length = int(content_length_hdr)
            except ValueError:
                return JSONResponse(
                    status_code=400,
                    content={
                        "error": {
                            "code": "invalid_content_length",
                            "message": "Invalid Content-Length header.",
                            "details": {},
                        }
                    },
                )
            content_type = (request.headers.get("content-type") or "").lower()
            max_bytes = (
                self._settings.MAX_UPLOAD_BYTES
                if "multipart/form-data" in content_type
                else self._settings.MAX_JSON_BODY_BYTES
            )
            if content_length > max_bytes:
                return JSONResponse(
                    status_code=413,
                    content={
                        "error": {
                            "code": "payload_too_large",
                            "message": "Request payload exceeds maximum allowed size.",
                            "details": {"max_bytes": max_bytes},
                        }
                    },
                )

        response = await call_next(request)

        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault(
            "Permissions-Policy",
            "geolocation=(), microphone=(), camera=()",
        )

        prefix = self._settings.API_V1_PREFIX
        if raw_path.startswith((f"{prefix}/auth", f"{prefix}/diary", f"{prefix}/safety")):
            response.headers["Cache-Control"] = "no-store"

        if self._settings.APP_ENV == "production":
            response.headers.setdefault(
                "Strict-Transport-Security",
                "max-age=63072000; includeSubDomains; preload",
            )

        return response
