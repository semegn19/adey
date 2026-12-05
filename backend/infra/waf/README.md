# Edge WAF & Reverse-Proxy Hardening Rules (`NFR-010`)

The FastAPI backend enforces application-layer rate limiting (`RateLimitMiddleware`), login brute-force lockouts, body-size limits, path-traversal guards, and security response headers (`SecurityHeadersAndWAFMiddleware`).

In production, deploy behind an edge WAF (Cloudflare WAF or AWS WAF) with the following baseline rules:

1. **TLS & Host Enforcement**:
   - Force HTTPS (TLS 1.2+), HSTS enabled (`Strict-Transport-Security`), and reject unrecognized `Host` headers (`TRUSTED_HOSTS`).
2. **Edge Rate Limiting (before hitting uvicorn)**:
   - `/api/v1/auth/*`: 10–20 req/min per IP, burst 5.
   - `/api/v1/safety/sos`, `/api/v1/safety/duress`: 15 req/min per IP (allow burst so survivors in emergencies are never dropped).
   - `/api/v1/reports`: 15 req/min per IP.
3. **Managed Rule Groups**:
   - Enable OWASP Core Rule Set (SQLi, XSS, LFI/RFI, scanner/bot protection).
   - Block requests with `Content-Length > 15MB` at the edge for `/diary/*/audio`, `/safety/*/audio`, and `/verification/*/evidence`, and `> 1MB` for all JSON routes.
4. **Privacy-Preserving Logging**:
   - Disable request/response body logging on `/api/v1/auth/*`, `/api/v1/diary/*`, `/api/v1/safety/*`, and `/api/v1/location/*` so survivor PII, PINs, narratives, and coordinates never enter WAF/access logs.
