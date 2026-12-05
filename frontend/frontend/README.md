# Adey frontend

> **PostgreSQL storage update:** The current frontend uses shared PostgreSQL for sessions, rate limits, feature state, and community data. Start with the [Vercel and PostgreSQL setup guide](docs/VERCEL.md). Run `npm run db:migrate` before starting the app. The SQLite descriptions below document the earlier prototype and no longer describe the current storage implementation.

A mobile-first Next.js frontend for Adey, with public pages and email/phone account authentication.

Run `npm install` and `npm run dev` in this directory, then open http://localhost:3000.

## Sign in and connect

Open `/signup` to create an account with an email address or international phone
number and password. `/dashboard` now requires sign-in by default, including in
development. For no-login local review, run `npm run preview` and open
http://127.0.0.1:3000/dashboard. Preview uses a separate `ui-preview/` database,
including shared chat and location workflows, and remains disabled in production.
See [UI review](docs/UI-REVIEW.md), [coverage audit](docs/FEATURE-MIGRATION.md),
and [backend handover](docs/BACKEND-INTEGRATION.md).

Circles, replies, private chat and trusted-person invitations now use shared,
persistent SQLite tables through `/api/community`. They contain no sample users
or messages. Create two accounts in separate browser profiles to try them:

1. Join the same circle and publish a post. The other account can read and reply.
2. Select the author's name and request a private conversation. The recipient
   accepts in **Circles → Private conversations** before either person can send.
3. Open **Support → Trusted people**, exchange invitation codes privately and
   accept the invitation from the other account.
4. Each person can separately consent to **Share my location** for up to 15
   minutes. Keep this page visible. Stop, leave, hide, quick-exit, or sign out to
   stop uploads. Coordinates expire within one minute without a fresh update.

Shared posts persist until their author deletes them. Authors can delete their
own replies and messages. Private messages and last-known coordinates are
AES-GCM encrypted at rest with scope-specific keys; this is not end-to-end
encryption. Chat polls every five seconds in the foreground. Email/phone fields
are never included in community responses. Blocking prevents communication and
removes mutual location connections. Each invitation grants no location access
until the owner separately starts sharing. No recipient can activate the sender's
GPS. No location history is stored, and expired fixes are removed on API access.

**Support → Nearby support** loads an interactive Leaflet/OpenStreetMap map after
permission to contact the provider. `/api/places` searches a rounded map area for
public hospitals, clinics, police and outreach services, caches results for ten
minutes and includes original OSM record links. Places are community mapped,
not verified GBV referrals. Provider outages show an error with retry; there are
no fabricated fallback places. `ADEY_OVERPASS_URL` can select a compatible HTTPS
provider. The public default is best-effort and timed out during local external
connectivity checks; successful live place retrieval is not yet verified here.
Map rendering, parsed location-sharing coordinates, and error states are separate
from that upstream dependency.

SOS/duress delivery, institutional referrals, professional appointments, Fayda
verification, stranger buddy matching and SMS are **not connected services**.
Emergency practice retains its explicit warnings. The Report and Consultation screens offer guidance links and explicit
unavailable-service notices. Maps stay in Nearby support and Trusted people.
The original account-only `/api/features` remains for preferences, private 24-hour
personal tools and clearly marked practice/partner demonstrations. Resetting it
does not delete shared community conversations.

Choose **My Space → Languages** for English, Amharic, Afaan Oromoo, Tigrinya,
or Somali. Language selection works before personal-tool storage consent. Navigation,
dashboard forms, status/error messages, built-in content and the calendar cover use
the selected language. Public and authentication pages are still largely English. A non-sensitive language cookie keeps the cover consistent;
user-authored content is kept as written. Browser speech depends on device support.
Translations are prototype drafts and still need native-speaker review before a pilot.

## Adey authentication and proxy

Requires Node.js 22.13 or newer. Run `npm install`, then `npm run dev` in this
folder. Development creates a private `.adey-auth/` directory containing the
SQLite accounts/session store and a randomly generated signing key. It is
ignored by Git. Restarting the server preserves accounts and active sessions.

- `POST /api/auth/register`: `{ method: "email", email, password, displayName? }`
  or `{ method: "phone", phoneNumber, password, displayName? }`. Phone numbers
  use E.164, such as a country prefix beginning with `+251`. Registration requires
  a 12–128 character password and returns a session with HTTP 201.
- `POST /api/auth/login`: the same credential fields without `displayName`.
- `GET /api/auth/me`: `{ user, expiresAt }` or JSON `null` when signed out.
- `POST /api/auth/logout`: revokes the current database session and expires its
  cookie, returning HTTP 204. Previously copied JWTs stop working immediately.

Passwords are salted and hashed with scrypt. Account JWTs contain only subject,
issuer, audience, session ID and timestamps. They are signed with `jose`, expire
in one hour, and are stored in HttpOnly, SameSite=Lax, path `/` cookies. Production
uses a Secure `__Host-adey_session` cookie. Tokens are never returned to React,
written to localStorage, or sent to the support backend. Email addresses and
phone numbers are not verified by email/SMS in this implementation.

Mutations require an `Origin` matching the app origin. Browser fetch supplies it;
non-browser API clients must include it explicitly. Errors use `{ error: code }`.
Authentication failures and registrations are rate-limited in SQLite.

`AuthProvider` wraps the root layout. Components can call `useAuth()` to get
`user`, `session`, `status`, `error`, `login`, `register`, `logout` and `refresh`.
The provider handles session expiry, refresh on focus, and cross-tab updates.
The client uses `/api/auth/login`, `/register`, `/logout` and `/me`.

`src/middleware.ts` verifies both JWTs and the session database before redirecting
unauthenticated `/dashboard` requests to `/signin`, or authenticated `/signin`
and `/signup` requests to `/dashboard`. The Node.js runtime is required for
SQLite. Next.js 16 prints a deprecation notice for this requested filename;
`proxy.ts` is its newer convention. The public home, `/signin`, `/signup`, and branded 404 pages are implemented.
`/dashboard` now hosts the migrated protected prototype. See
[the workflow map](docs/FEATURE-MIGRATION.md) for all routes and integration limits.

`/api/proxy/[...path]` requires a valid account session and allows only the existing
support endpoints. `ADEY_UPSTREAM_API_URL` defaults to `http://127.0.0.1:4187/api/`.
Start that backend separately with `npm start` in the parent prototype folder.
Support recovery/reviewer codes remain distinct credentials and go in the
Authorization header. An account does not grant access to the reviewer inbox.
The proxy rejects arbitrary paths, cross-origin writes and redirects; it never
forwards account cookies, platform identity headers or upstream Set-Cookie headers.

### Production configuration

Set `ADEY_AUTH_SECRET` to a cryptographically random 64-character hex value
(`openssl rand -hex 32`) and retain it across restarts. Set `ADEY_APP_ORIGIN` to
the public HTTPS origin. Set `ADEY_AUTH_DATA_DIR` to durable private storage.
This SQLite implementation is for a single deployment with persistent disk;
it is not suitable for multiple independent replicas or ephemeral serverless
filesystems without replacing the store. Keep the database and signing key out
of source control. See `.env.example`; never use NEXT_PUBLIC variables for secrets.

### Integration checks

Use separate disposable test data, not a real account database. Start the support
server with `ADEY_DEMO_DATA_DIR=/tmp/adey-support-test npm start -- --port 4198` in
the parent folder. Start this app with
`ADEY_AUTH_DATA_DIR=/tmp/adey-auth-test ADEY_UPSTREAM_API_URL=http://127.0.0.1:4198/api/ npm run dev -- --port 4300`.
Then run:

```sh
ADEY_AUTH_TEST_URL=http://localhost:4300 \
ADEY_AUTH_TEST_KEY_FILE=/tmp/adey-auth-test/development-signing-key \
npm run test:auth
```

The tests create fictional accounts and check email/phone login, signed cookies,
CSRF rejection, forged/expired tokens, logout revocation, route redirects, rate
limits and support requests through the proxy. The key-file option enables
signed expiry/issuer tests and must only point to the disposable development key.

## Public and authentication UI

Reusable components live in `src/components/ui`: Button, ButtonLink, Input,
PasswordInput, Alert, Card, Spinner, and Icon. Styles and responsive breakpoints
are in `src/app/globals.css`; auth pages share AuthShell and AuthForm.

Client validation uses Zod in `src/lib/auth-validation.ts` and matches the API
limits. Registration confirms the password locally; confirmation is never sent
to the API. Forms provide accessible labels, linked field errors, error focus,
password visibility controls, and disabled controls while submitting. No form
credentials are persisted in localStorage or URLs.

`npm run test:ui` checks normalization, password boundaries, confirmation, phone
format, and safe error messages. The browser checks in `tests/browser_auth.py`
exercise email/phone registration and login, sign-out, error handling, duplicate
submission prevention, and layouts at 320, 390, 768, and 1440 pixels. They require
Python `websocket-client`, a Chrome CDP session allowing origin
`http://localhost:9335`, and **disposable local account storage**:

```sh
ADEY_UI_TEST_URL=http://127.0.0.1:4302 \
ADEY_CDP_URL=http://127.0.0.1:9338 python3 tests/browser_auth.py
```

These pages use the existing HttpOnly-cookie session layer. Email/SMS verification
and password recovery are not implemented here. The signed-in feature workflows
use the shared community API described above; remaining practice features use account-scoped endpoints.
The static GitHub Pages prototype remains separate from this server-rendered app.

## Protected feature workspace

The mobile-first feature app is implemented under `src/app/(protected)`, with
modular components in `src/components/features` and navigation in
`src/components/protected`. The original static prototype remains separate.

Start the frontend with `npm run dev`. Start the support service from the parent
folder with `npm start` for its demo reviewer inbox. The survivor report component
is currently not routed: Report and Consultation show dedicated guidance links
and unavailable-service notices, without maps. Shared
community, chat, locations and map search use Next.js API routes and do not
need the old support server. Private personal/practice tools use `/api/features`.
The account store must be on persistent private disk in production.

See [FEATURE-MIGRATION.md](docs/FEATURE-MIGRATION.md) for the full workflow map,
consent and encryption model, device behavior, and test commands.

## Connected workflow checks

Use disposable account storage and a loopback server. The real shared flows do not
require the older support server:

```sh
ADEY_COMMUNITY_TEST_URL=http://localhost:4300 node --test tests/community-api.test.mjs
ADEY_UI_TEST_URL=http://localhost:4300 ADEY_CDP_URL=http://localhost:9338 python3 tests/browser_connected.py
node --test tests/translations.test.mjs
```

The API test checks two-way chat, invitation recipient authorization, sharing
consent/revocation, blocked access, third-account isolation, CSRF rejection,
idempotent posting, and sign-in. Browser checks cover real form registration,
posting, incoming messages, browser GPS permission with a controlled test fix,
location revocation and all five languages at 320/390/1440px. Test coordinates
exist only in the disposable test database; application screens never seed them.

Build with `npm run build -- --webpack`, then `npm start`. Deploy this directory
to a Node.js host with HTTPS and durable private disk, **not GitHub Pages**.
GitHub Pages only serves the old static prototype and cannot run the account,
chat, map proxy or family-location APIs. No deployment is performed by these changes.
