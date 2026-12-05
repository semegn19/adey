# Deploying Adey on Vercel with PostgreSQL

The frontend uses PostgreSQL for BFF sessions, rate limits, private feature state,
and legacy community data. It no longer creates a local SQLite database. FastAPI
continues to own registration, passwords, and backend feature data.

## Environment variables

Set these in the Vercel project's **Production** environment, with the root
directory set to `frontend/frontend`:

| Variable | Value |
| --- | --- |
| `DATABASE_URL` | Your server-only PostgreSQL pooler connection string |
| `ADEY_DATABASE_SCHEMA` | `adey_web` |
| `ADEY_AUTH_SECRET` | A stable 64-character hexadecimal secret |
| `ADEY_APP_ORIGIN` | `https://adey-eta.vercel.app` |
| `BACKEND_API_URL` | `https://adey-qzfz.onrender.com/api/v1` |
| `NEXT_PUBLIC_API_BASE_URL` | `/api` |

Generate a signing secret with `openssl rand -hex 32`. All instances using the
same schema must use the same secret: it signs cookies and encrypts stored backend
tokens and private data. Keep an existing configured secret when upgrading.
Do not regenerate it on deploy. The old development-only `.adey-auth` directory
is used only for a signing key when no secret is configured, never in production.

The driver accepts `postgres://`, `postgresql://`, and the
`postgresql+asyncpg://` URL used by FastAPI. Supabase session pooler port `5432`
is supported; transaction pooler port `6543` is suitable for serverless instances.
Copy the appropriate URL from your project's Connect panel. Queries use unnamed
statements and transaction-local schema settings, so transaction pooling works.

Remote database connections require verified TLS. The public Supabase CA is
bundled for Supabase hosts. Other private CAs can be supplied using
`DATABASE_SSL_CA` as PEM text. Certificate verification is never disabled.

## Initialize the frontend schema

From `frontend/frontend`, configure the same server variables in a Git-ignored
`.env.local`, then run:

```sh
npm ci
npm run db:migrate
```

The migration creates a private `adey_web` schema, separate from FastAPI's tables.
It is transactional and safe to run again. It requires permission to create a
schema and its tables. It revokes access for `PUBLIC` and Supabase's `anon` and
`authenticated` roles. Do not expose this schema through the Supabase Data API.
Requests do not create tables or run migrations.

Existing SQLite files are not imported. Existing backend accounts remain valid;
users sign in again to create PostgreSQL sessions. Persistent private data from a
previous self-hosted SQLite installation needs a separate data migration before
retiring that installation.

After the schema exists, deploy the changed source and environment variables to
Vercel. A database migration alone does not update the running frontend code.
Do not use `ADEY_AUTH_DATA_DIR=/tmp` as a session-storage workaround.

## Verify the deployment

The browser checks `/api/backend-status` before sending backend requests. That
route probes FastAPI's `/health` without using the frontend database. During a
cold start, the browser shares one retry loop across pending requests and shows a
translated connection notice after 1.5 seconds. It waits up to two minutes, then
offers a connection retry. Each Vercel health probe is limited to eight seconds.
Ready results are reused for one minute; there is no background keep-alive job.

Application requests are sent once after readiness succeeds. Only health checks
are retried, so login, registration, and other writes cannot be duplicated by the
startup logic. Sign-out and quick-lock bypass the wait. A frontend PostgreSQL
connection error remains a separate configuration issue; backend startup cannot
repair it. Run `npm run test:startup` to verify this behavior locally.

1. Open `https://adey-qzfz.onrender.com/health` and confirm the database is connected.
2. Open `https://adey-eta.vercel.app/api/resources` and confirm it returns JSON data.
3. Register a test account, sign out, sign in, and reload a protected page.
4. Confirm signing out invalidates the old session.

Vercel's **Logs** view contains runtime request failures. Unexpected local
failures log `[adey:storage_or_auth]`; failed upstream requests log
`[adey:backend_fetch]`. Logs contain operational codes only, never SQL values,
connection strings, passwords, tokens, or request bodies. Examples:

| Code | Check |
| --- | --- |
| `MISSING_DATABASE_URL` | Add the server-only database URL to the deployed environment. |
| `MISSING_ADEY_AUTH_SECRET` / `INVALID_ADEY_AUTH_SECRET` | Supply exactly 64 hexadecimal characters. |
| `42P01` | Run the migration for the configured schema. |
| `28P01` | Check the database credentials. |
| `SELF_SIGNED_CERT_IN_CHAIN` | Check the database CA configuration. |
| `ECONNREFUSED` / `ENOTFOUND` | Check the database or backend hostname and port. |
| `CONNECTION_TIMEOUT` | Check database availability and pooler capacity; use transaction pooling for Vercel. |

## Development and regression tests

Normal local development also requires PostgreSQL and `npm run db:migrate`.
For isolated UI preview, initialize the preview schema before starting:

```sh
NODE_ENV=development ADEY_UI_PREVIEW=true npm run db:migrate
npm run preview
```

Run the database regression suite with a disposable PostgreSQL connection:

```sh
ADEY_STORAGE_TEST_DATABASE_URL=postgresql://postgres:postgres@localhost:5433/bruh_enat_test npm run test:storage
```

The suite creates and removes a randomly named schema. It tests real PostgreSQL
transactions, cross-process session persistence and refresh locking, rate limits,
logout, expiry, encrypted storage, and concurrent feature updates. Its FastAPI
upstream is a local test server; it does not create accounts in the real backend.
