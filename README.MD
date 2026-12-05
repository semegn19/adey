# Adey

Adey is an Ethiopia-focused, survivor-centred digital safety and support platform for women seeking safety information, community support, and services related to gender-based violence (GBV). Users can explore designated public features without registering or identifying themselves as survivors.

The repository contains a Next.js web application and a FastAPI backend. **BRUH-Enat** is the name used in the product specifications, Python package, and several infrastructure defaults.

This is a prototype: emergency notifications use a simulated adapter, and Fayda identity verification uses dummy data. An alert recorded in the application does not mean emergency services have been contacted or help dispatched.

## Features

- **Information and support:** service directory, resource library, educational content, self-care tools, and self-assessments.
- **Guidance assistant:** retrieval-augmented generation (RAG) using a curated corpus, multilingual embeddings, citations, and optional Gemini generation and voice services.
- **Community:** circles, posts, moderation, private conversations, and group sessions.
- **Personal safety:** trusted contacts, consent-based location sharing, SOS/duress workflows, nearby responder logic, and walking-buddy matching.
- **Private workspace:** diary entries and audio, account preferences, consent management, quick lock, and a calendar cover.
- **Professional and institutional workflows:** verification queues, organization workspaces, reviews, and aggregate analytics.
- **Languages:** English, Amharic, Afaan Oromoo, Tigrinya, and Somali (`en`, `am`, `om`, `ti`, `so`). Translation coverage and browser speech support vary; translations still need native-speaker review.
- **Telegram:** an optional bot adapter with polling and webhook support.

Feature modules implement application workflows; external notification, identity, and responder integrations remain limited. See the [backend tracker](backend/BACKEND_TRACKER.md) for outstanding work.

## Architecture

```text
Browser
  └─ Next.js UI and same-origin /api routes              :3000
       ├─ PostgreSQL session / legacy feature storage
       └─ FastAPI /api/v1                               :8000
            ├─ PostgreSQL 16 + pgvector                 :5433 (host)
            ├─ Redis (optional shared rate limiting)    :6379
            ├─ Local encrypted files or S3 / MinIO      :9000
            └─ Optional Gemini and Telegram services
```

Next.js acts as a backend for frontend (BFF): current registration and login routes call FastAPI, then keep encrypted backend tokens in a server-side PostgreSQL session store. The browser uses an HttpOnly session cookie. Frontend session, rate-limit, and legacy feature/community tables live in a private PostgreSQL schema alongside the newer FastAPI-backed routes.

| Layer | Technology |
| --- | --- |
| Web application | Next.js 16, React 19, TypeScript, Tailwind CSS 4, Leaflet |
| API | Python 3.12+, FastAPI, Pydantic, SQLAlchemy async, Alembic |
| Data | PostgreSQL 16, pgvector, private schema for frontend sessions |
| Supporting services | Redis 7, optional S3-compatible storage / MinIO |
| Assistant | fastembed multilingual embeddings, Gemini, PostgreSQL hybrid retrieval |
| Tests | pytest, Node.js test runner, browser automation scripts |

## Repository layout

```text
backend/
  app/core/          Configuration, database, security, and middleware
  app/modules/       Feature routers, schemas, models, and services
  app/adapters/      Storage and notification adapters
  app/seed.py        Development demo data and curated content imports
  alembic/           Database migrations
  data/              Directory data, guidelines, and curated resources
  scripts/           Corpus preparation, Telegram runner, and verification
  tests/             Unit and PostgreSQL integration tests
  docker-compose.yml PostgreSQL, Redis, MinIO, and optional containerized API
frontend/frontend/
  src/app/           Next.js pages and BFF API routes
  src/components/    Public, authentication, and feature interfaces
  src/lib/           API clients, sessions, stores, and translations
  tests/             UI, API, and BFF integration checks
  docs/              Earlier UI and integration documentation
```

The web application's package directory is **`frontend/frontend`**; there is no root-level npm package.

## Local development

Install Python 3.12 or newer, `uv`, Node.js **22.13 or newer**, npm, and Docker with the Compose plugin. The commands below start infrastructure in Docker and run the API and frontend on the host.

### 1. Set up the backend

From the repository root:

```sh
cd backend
cp .env.example .env
uv sync --frozen
```

Set stable encryption keys in `backend/.env` before seeding or saving data. Generate two keys:

```sh
uv run python -c 'from cryptography.fernet import Fernet; print("FIELD_ENCRYPTION_KEY=" + Fernet.generate_key().decode()); print("KMS_MASTER_KEY=" + Fernet.generate_key().decode())'
```

Replace the empty `FIELD_ENCRYPTION_KEY=` line with the first output line and add the `KMS_MASTER_KEY=` line. Keep both values across restarts. When omitted in development, these keys are generated per process, so previously encrypted data may become unreadable.

Start PostgreSQL and Redis, apply migrations, and optionally load demo content:

```sh
docker compose up -d --wait db redis
uv run alembic upgrade head

# Optional: creates demo accounts, community posts, and curated content.
uv run python -m app.seed

uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Use the seed script only with a development database; its demo credentials are defined in [app/seed.py](backend/app/seed.py). The default database URL uses host port **5433**, mapped to PostgreSQL's container port 5432. Redis is available, but the default rate limiter uses memory until `RATE_LIMIT_BACKEND=redis` is configured. Local encrypted file storage is the default; MinIO is optional.

The API is available at:

- Health and database connectivity: <http://127.0.0.1:8000/health>
- Interactive API documentation: <http://127.0.0.1:8000/docs>
- OpenAPI schema: <http://127.0.0.1:8000/openapi.json>
- Feature endpoints: `http://127.0.0.1:8000/api/v1`

### 2. Start the frontend

In another terminal, from the repository root:

```sh
cd frontend/frontend
cp .env.example .env.local
npm ci
npm run db:migrate
npm run dev
```

Set `DATABASE_URL` in `.env.local` before running the migration. Use a stable `ADEY_AUTH_SECRET` on every instance sharing the database. See the [Vercel deployment guide](frontend/frontend/docs/VERCEL.md) for hosted configuration.

Open <http://localhost:3000>. Use `/signup` to create an account and `/signin` to sign in. The default `BACKEND_API_URL=http://127.0.0.1:8000/api/v1` connects Next.js to the API; normal account flows require the backend to be running.

For local UI review, `NODE_ENV=development ADEY_UI_PREVIEW=true npm run db:migrate` initializes a separate preview schema, and `npm run preview` enables it. Preview mode is disabled in production and does not replace the backend needed by connected workflows.

### Configuration reference

| Location | Setting | Purpose |
| --- | --- | --- |
| `backend/.env` | `DATABASE_URL`, `TEST_DATABASE_URL` | Separate application and disposable test databases |
| `backend/.env` | `JWT_SECRET_KEY` | Backend token signing secret |
| `backend/.env` | `FIELD_ENCRYPTION_KEY`, `KMS_MASTER_KEY` | Persistent field-encryption and local key-wrapping keys |
| `backend/.env` | `GEMINI_API_KEY` | Enables live Gemini generation and related services |
| `backend/.env` | `TELEGRAM_BOT_TOKEN` | Enables the optional Telegram adapter |
| `backend/.env` | `RATE_LIMIT_BACKEND`, `REDIS_URL` | Selects and configures shared Redis rate limiting |
| `backend/.env` | `STORAGE_BACKEND`, `S3_*`, `KMS_PROVIDER` | Selects local or object storage and key management |
| `frontend/frontend/.env.local` | `BACKEND_API_URL` | Server-only FastAPI base URL |
| `frontend/frontend/.env.local` | `DATABASE_URL`, `ADEY_DATABASE_SCHEMA` | Shared PostgreSQL frontend storage; defaults to the private `adey_web` schema |
| `frontend/frontend/.env.local` | `ADEY_AUTH_SECRET`, `ADEY_APP_ORIGIN` | Production session secret and public HTTPS origin |

See the [backend environment example](backend/.env.example), [backend settings](backend/app/core/config.py), and [frontend environment example](frontend/frontend/.env.example) for defaults. Environment files and local session data are ignored by Git. Keep secrets out of `NEXT_PUBLIC_*` variables.

`ADEY_UPSTREAM_API_URL` belongs to an older support-service proxy. That separate prototype server is not included in this checkout and is not required for the main FastAPI connection.

## Optional assistant and Telegram setup

From `backend/`, after applying migrations:

```sh
# Build the ignored JSONL corpus from the checked-in curated data.
uv run python scripts/prepare_rag_corpus.py

# Import chunks and compute embeddings; the first run may download a model.
uv run python -m app.modules.rag.ingestor
```

Set `GEMINI_API_KEY` in `.env` for live generation. Without it, the backend retains deterministic crisis/directory fallback behavior. Full-text source downloads are optional and can be prepared with `uv run python scripts/fetch_guidelines.py` before rebuilding the corpus; this contacts external sources and updates the guideline manifest. Corpus preparation also updates the tracked corpus statistics file.

To run the Telegram adapter in polling mode, set `TELEGRAM_BOT_TOKEN` and run:

```sh
uv run python -m scripts.run_telegram_bot
```

## Validation

Backend integration tests need a separate PostgreSQL database. From `backend/`, with the default Compose credentials:

```sh
# Run once if the test database does not already exist.
docker compose exec db createdb -U postgres bruh_enat_test

uv run pytest
uv run ruff check .
```

The PostgreSQL fixtures **drop and recreate tables** in `TEST_DATABASE_URL`; it must point to a disposable database, never the application database.

Frontend checks, from `frontend/frontend/`:

```sh
npm run lint
npm run test:ui
node --test tests/translations.test.mjs
npm run build -- --webpack
```

The `tests/phase*-bff-*.test.mjs` suites exercise Next.js against FastAPI. For example, with both servers running against disposable data:

```sh
ADEY_AUTH_TEST_URL=http://localhost:3000 node --test tests/phase1-bff-auth.test.mjs
```

Read each integration test's setup requirements before running it; these tests create accounts and mutate data. Some older tests and frontend documents describe the previous standalone SQLite prototype.

## Deployment notes and current limits

The frontend requires a Node.js runtime and a shared PostgreSQL connection. It supports Vercel Functions after running the frontend database migration. It cannot run as a static GitHub Pages site. Set a stable 64-character hexadecimal `ADEY_AUTH_SECRET` (generate with `openssl rand -hex 32`) and `ADEY_APP_ORIGIN` before running `npm start` against a production build.

Backend production settings enforce stronger secrets, S3 storage, persistent key configuration, Redis rate limiting, and an enabled retention worker. Review [config.py](backend/app/core/config.py) and the [WAF deployment notes](backend/infra/waf/README.md) when configuring a deployment. The included Compose configuration is for local development; migrations must be run explicitly.

Live SMS/push delivery, official Fayda verification, and helpline dispatch are outstanding integrations. Location, voice, and map features depend on device permissions and external provider availability. Directory entries have differing verification states, and translations require further review.

## Project documents

- [Product requirements](BRUH-Enat_PRD_v0.2.md)
- [Software requirements](BRUH-Enat_SRS_v0.2.md)
- [Voice-first plan](VOICE_FIRST_PLAN.md)
- [Backend implementation and deferred-work tracker](backend/BACKEND_TRACKER.md)
- [Frontend workflow audit](frontend/frontend/docs/FEATURE-MIGRATION.md)

The frontend README and integration handover contain historical descriptions from before the FastAPI integration. For current API behavior, use the route implementations and generated FastAPI documentation.
