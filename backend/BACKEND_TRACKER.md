# BRUH-Enat Backend — Hardening, Deferred & Low-Priority Tracker

This document tracks security hardening items, paused features, prototype shortcuts, and low-priority integrations so nothing is lost between the hackathon build and production readiness.

---

## 1. Security & Storage Hardening (Must Fix Before Production)

- [x] **Replace local AES-encrypted directory with object storage + KMS (`TBD-07`, `NFR-003`)**
  - **Implemented:** `S3EncryptedStorageAdapter` (MinIO/S3 via `boto3`), per-object 256-bit DEKs wrapped by `KMSProvider` (`LocalKEKKMSProvider` + `AWSKMSProvider`) with AES-256-GCM + AAD, short-lived signed download tokens, `minio` service in `docker-compose.yml`, and production `Settings` guardrails forbidding `STORAGE_BACKEND="local"`.

- [ ] **Real Fayda e-ID Integration (`FR-010`, `FR-011`, `FR-072`)**
  - **Current prototype state:** Dummy dataset/seeded flag of `fayda_verified` users for Walking Buddy (`F-01`), paired with mandatory safety-pledge acknowledgement and ≥1 confirmed emergency/trusted contact.
  - **Target state:** Lawful-basis review, data-minimization audit, consent flow, and official Fayda integration post-hackathon. Must continue enforcing `FR-011`/`FR-072` (identity verification ≠ proof of safety).

- [x] **Automated Data Retention & Hard-Deletion Jobs (`NFR-014`)**
  - **Implemented:** `run_retention_sweep` (`app/modules/retention/service.py`) purging expired `LocationShareSession`s, expired/revoked `RefreshToken`s, TTL-bound `VerificationEvidenceRef` and `SafetyEvent.audio_retention_until` clips (from both `StorageAdapter` and PostgreSQL), and expired withdrawn `ConsentRecord`s (while keeping saved `SelfAssessmentRecord` rows under user deletion control). Runnable via CLI worker (`python -m app.modules.retention.worker --once`), optional lifespan task, or `POST /api/v1/admin/retention/sweep`.

- [x] **Rate Limiting, Brute-Force Protection & WAF Rules (`NFR-010`)**
  - **Implemented:** `RedisRateLimiter` (with `InMemoryRateLimiter` fallback) + `RateLimitMiddleware` on `/auth/*`, `/safety/sos`, `/safety/duress`, and `/reports`; `/auth/login` 5-attempt / 15-minute brute-force lockout; `SecurityHeadersAndWAFMiddleware` (security headers, `Cache-Control: no-store`, body size caps, path traversal guard, `TrustedHostMiddleware` in production); `redis` service in `docker-compose.yml` and edge WAF baseline in `infra/waf/README.md`.

---

- [x] **Researched Ethiopian Directory & Resource Library Import (`F-03`, `F-06`, `FR-022`, `FR-031`)**
  - **Current state:** Imported 92 deduplicated physical service points from `GBV_services.csv` & `One-stop-centers.csv` plus verified national hotlines and confidential shelter referral guidance from `Ethiopia GBV Services Directory.md` (excluding closed Setaweet `6388`). Also seeded **53 curated Resource Library records** (`app/modules/resources/guidelines_importer.py` + `backend/data/curated/`) covering 12 survivor playbooks in all 5 languages (`en`/`am`/`om`/`ti`/`so` with `translation_review_status` warnings per `FR-251`) and all usable `R01`–`R49` guidelines/laws (`R13`, `R28` in `pending_review`; rejected `R29`, `R35`, `R46` excluded). `HIGH` + `operational` entries seed as `approved`; `MEDIUM`/`LOW` entries seed as `pending` in the `human_verifier` queue.
  - **Remaining verification tasks:** Geocode remaining facility street locations (where `coordinate_precision="approximate_city_center"` or `"none"`), complete the Top-30 Verification Call List in `Ethiopia GBV Services Directory.md` (`hours`, direct phones, post-conflict status), obtain clean official MoWSA/UNFPA PDFs for `R01`/`R02` (Batch 3), and complete native human review of `am`/`om`/`ti`/`so` playbook translations.

## 2. Paused / Deferred Features

- [x] **F-02 — RAG Support & Guidance Assistant (`FR-040`–`FR-045`)**
  - **Implemented:** `app/modules/rag/` (`models.py`, `llm.py`, `embed.py`, `memory.py`, `safety.py`, `history.py`, `ingestor.py`, `brain.py`, `router.py`) backed by `pgvector/pgvector:pg16` + PostgreSQL `tsvector` GIN hybrid RRF search, `fastembed` (`paraphrase-multilingual-MiniLM-L12-v2`, 384-d), Gemini API router with fallback models, T4 authority overrides, deterministic 5-language crisis triage, `FR-041` citations, `FR-042` uncertainty gate, `FR-043` disclaimers, `FR-251` translation warnings, and Fernet-encrypted TTL-bounded chat history with quick-clear deletion (`NFR-014`).
  - **Remaining config:** Set `GEMINI_API_KEY` in `.env` for live Gemini generation/reranking (deterministic crisis/directory fallback remains active if unset).

- [x] **FR-104 — Nearby-User SOS Notifications (`app/modules/safety/nearby_service.py`)**
  - **Implemented:** Defined and enforced all 5 SRS prerequisites: (1) restricted responder eligibility (`require_restricted_eligible`, active moderation status, opt-in `<=30m` presence TTL), (2) unbundled `nearby_sos_broadcast` (auto-notifies on `/safety/sos`, forbidden on `/safety/duress`) and `nearby_sos_responder` consents, (3) ~`300m` grid quantization + distance bands + masked `Nearby responder #N` refs + pseudonym reveal only upon acknowledgement + optional live distance updates when responder agrees, (4) bidirectional `UserBlock` exclusion, 10-min cooldown, and abuse reporting, and (5) honest voluntary/FR-072/FR-106 notices.

---

## 3. Low-Priority / External Integrations

- [ ] **F-09 / FR-102, FR-105, FR-106 — Designated 24-Hour Helpline Onboarding & Responder Dispatch Portal (`TBD-04`, `TBD-05`)**
  - **Current prototype state:** Backend implements SOS/Duress event state machines, repeat-ping retries, `in_app` trusted-contact acknowledgements, and `SimulatedNotificationAdapter` delivery tracking (`is_simulated=True`).
  - **Target state:** Confirm designated Ethiopian 24-hour helpline intake channel/API, add dedicated `helpline_responder` role/portal for live `acknowledged` → `dispatched` workflows, and wire live escalation timers (`FR-107`).

- [ ] **F-09 / FR-103 — Live SMS Notification Integration**
  - **Status:** Low priority.
  - **Current prototype state:** `NotificationAdapter` interface with a clearly labeled `SimulatedNotificationAdapter` (`NFR-011` prototype honesty).
  - **Target state:** Wire Africa's Talking or Twilio adapter for emergency contact SMS alerts using discreet/neutral previews (`NFR-010`).

- [ ] **F-21 — Voice Interaction Frontend/Browser STT Compatibility Verification (`FR-210`–`FR-213`)**
  - **Current prototype state:** Backend exposes stateless `POST /api/v1/voice/interpret` intent-router covering `en`, `am`, `om`, `ti`, and `so` keywords without retaining audio.
  - **Action item during Next.js integration:** Verify browser Web Speech API (`SpeechRecognition` / `speechSynthesis`) support across target Android/desktop browsers for Amharic, Afaan Oromoo, Tigrinya, and Somali; if unsupported, evaluate adding a server-side STT/TTS adapter while preserving non-voice alternatives (`FR-211`).

---

## 4. Intentionally Out of Backend Scope

- **F-11 / F-23 — Non-Smartphone SMS Channel:** Handled as a standalone simple prototype; no backend integration planned.
- **F-13 / FR-131 — Google Meet API Creation:** Organizers attach external meeting links directly; backend enforces invitee-only access (`FR-132`).
