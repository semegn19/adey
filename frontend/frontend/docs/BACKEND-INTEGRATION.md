# Adey backend integration handover

Audited 3 December 2026. This describes the implemented wire contract, not planned
endpoints. Start with [the coverage audit](FEATURE-MIGRATION.md) to distinguish
connected workflows from demonstrations. [UI review](UI-REVIEW.md) explains how
to inspect screens without normal registration.

## Architecture and source of truth

There is **no Python application API to match** in this repository. The Python
scripts serve/check the static prototype. The current backend is Next.js route
handlers with SQLite; an older Node.js support-request demo runs separately.

```text
Browser UI
  └─ src/lib/api-client.ts (same-origin /api, HttpOnly cookie)
       ├─ /auth/*      → auth-server.ts / auth-store.ts → SQLite
       ├─ /community  → community-store.ts             → same SQLite database
       ├─ /features   → feature-store.ts / feature-model.ts → same database
       ├─ /places     → external OpenStreetMap Overpass provider
       └─ /proxy/support/* → ../server/support.mjs (separate demo service)
```

| Concern | Authoritative source |
| --- | --- |
| Account wire types | `src/types/auth.ts` |
| Account input validation and session security | `src/lib/auth-server.ts`, `src/lib/auth-store.ts`; client forms in `src/lib/auth-validation.ts` |
| Community, chat, location, map schemas | `src/types/community.ts` |
| Private practice command/state schemas | `src/types/features.ts` |
| Demo support service wire types | `src/types/api.ts`, `../server/support.mjs` |
| HTTP client and response decoders | `src/lib/api-client.ts` |
| Routes, body/query limits and status codes | `src/app/api/**/route.ts` |
| Shared authorization and SQL tables | `src/lib/community-store.ts` |
| Screen-to-route mapping | `src/components/features/feature-router.tsx` |
| UI state and refresh behavior | `src/context/AuthContext.tsx`, `src/components/features/feature-provider.tsx`, `src/components/connected/use-community.ts` |

[api-schemas.json](api-schemas.json) contains generated JSON Schemas for
`CommunityMutation`, `CommunitySnapshot`, `PlacesResponse`, `FeatureMutation`
and `FeatureState`. Regenerate after changing Zod types:

```sh
npm run docs:contracts
```

These schemas describe JSON structure, not all business rules. Zod trimming,
custom URL refinements, authorization, consent, expiration and state transitions
must also be implemented. For example, gathering links must use HTTPS and
`meet.google.com`. Auth and old support contracts below are not included in the
schema export. Do not generate public Python account inputs from database rows.

## Common HTTP conventions

- Base path `/api`; JSON request/response bodies. No universal `{data: ...}` wrapper.
- Protected routes derive the actor from the verified session, never a body
  `userId`. Most request schemas reject unknown fields.
- Browser credentials are same-origin cookies. Keep browser calls on the Next.js
  origin; the client rejects cross-origin targets even if the base URL is changed.
- All mutations, including login/logout, require an exact matching `Origin`.
  `ADEY_APP_ORIGIN` sets it when behind a reverse proxy. Browser fetch supplies
  Origin automatically; CLI/testing clients must include it.
- Errors are `{ "error": "code" }`. The client throws `ApiError(code, status)`;
  network/timeout errors have a null status. Do not send stack traces to the UI.
- Common errors: 400 `invalid_request`, 401 `sign_in_required`, 403
  `cross_origin_not_allowed`, 404 `member_unavailable`/`not_found`, 409 `changed`
  or invalid state transition, 415 `json_required`, 429 `try_later`, 503
  `unavailable`. Exact domain errors come from the handlers/store.
- Private responses use `Cache-Control: private, no-store, max-age=0` and
  `Vary: Cookie`. Do not cache them at a CDN.
- All API timestamps are Unix **milliseconds**, except JWT `iat`/`exp` in seconds.
  Incident dates are `YYYY-MM-DD`; gathering dates are ISO datetime strings.
- Default client timeout is 15 seconds; places uses 35 seconds. Auth mutations
  are not silently retried. Preserve request IDs when retrying idempotent commands.

## Authentication and route protection

| Endpoint | Input | Success |
| --- | --- | --- |
| `POST /api/auth/register` | Email or phone credential union below, optional `displayName` | 201 `AuthSession`, sets cookie |
| `POST /api/auth/login` | Same credential union without `displayName` | 200 `AuthSession`, sets cookie |
| `GET /api/auth/me` | No body | 200 `AuthSession` or JSON `null` |
| `POST /api/auth/logout` | No body | 204, revokes current session and clears cookie; stops that account's shared location |
| `POST /api/auth/preview` | No body | 201 temporary session, or 200 existing session, **development preview only**; otherwise 404 |

Credential union:

```ts
{ method: "email", email: string, password: string }
// OR, never both identifiers:
{ method: "phone", phoneNumber: string, password: string }
// Registration optionally adds displayName: string.
```

Email: trim, lowercase, maximum 254 characters, regex
`^[^\s@]+@[^\s@]+\.[^\s@]+$`. Phone: trim, E.164 regex `^\+[1-9]\d{1,14}$`.
Login password: 1–128 characters; registration: 12–128. Display name is trimmed,
optional, maximum 80. `confirmPassword` is client-only; sending it to the server
is rejected. Auth request limit is 8,192 bytes. Identifiers are **not verified**
by email or SMS. No password recovery, refresh-token or account-delete endpoint exists.

```ts
type AuthSession = {
  user: {
    id: string;
    displayName: string | null;
    email: string | null;
    phoneNumber: string | null;
  };
  expiresAt: number;
};
```

Passwords use scrypt (N=32768, r=8, p=1; 16-byte random salt, 64-byte output).
JWT: HS256, issuer `adey-auth`, audience `adey-web`, `sub` account ID, `jti`
database session ID, `iat` and `exp`; lifetime one hour. Every protected request
verifies signature, expiry **and** the database session. Logout invalidates copied
tokens too. There is no refresh token and no token in a JSON response/localStorage.

Cookie: `adey_session` in development, `__Host-adey_session` in production;
HttpOnly, SameSite=Lax, Path=/, Secure in production, no Domain.

`src/middleware.ts` redirects anonymous `/dashboard/**` to `/signin`; authenticated
`/signin` and `/signup` redirect to `/dashboard`. Protected layout and APIs also
check the session. The neutral-cover cookie redirects dashboard access to
`/calendar` first. In local preview, anonymous dashboard navigation instead opens
`/preview`, which creates a temporary session in an isolated database. API guards
are never disabled. Preview cannot be enabled in production.

## Shared community, conversations and trusted people

`GET /api/community` returns `CommunitySnapshot`.
`POST /api/community` applies a command and returns the same snapshot shape (200).

Optional query fields on either method:

| Field | Type and meaning |
| --- | --- |
| `circle` | Integer 0–5; filter posts |
| `beforePost` | Positive integer milliseconds; older-post cursor |
| `thread` | Conversation UUID; load its messages, participant access required |
| `beforeMessage` | Positive integer milliseconds; older-message cursor |

Request body (maximum 20,000 bytes):

```ts
{ requestId: string /* UUID */, command: CommunityCommand }
```

`requestId` is a per-account idempotency key retained for 24 hours. Reuse the same
ID on a retry; duplicates return a fresh snapshot without applying the mutation
again. The client generates a new UUID unless one is supplied. There is no
`version` field on this shared API. Read limit: 180/min/account; writes: 90/min/account.

Every command below includes `type` with the listed name. Other fields are exact:

| `type` | Fields | Server rule |
| --- | --- | --- |
| `join` | `circle: 0..5`, `joined: boolean` | Current account membership |
| `post` | `circle`, `title: 1..120`, `body: 1..4000`, `consent: true` | Joined circle required |
| `reply` | `postId: UUID`, `body: 1..2000`, `consent: true` | Joined circle, visible post, no block |
| `like` | `postId: UUID`, `liked: boolean` | Joined circle; explicit desired state |
| `deletePost` | `postId: UUID` | Author only |
| `deleteReply` | `replyId: UUID` | Author only |
| `deleteMessage` | `messageId: UUID` | Author only |
| `requestChat` | `memberId: UUID` | Different available member, not blocked |
| `chatDecision` | `threadId: UUID`, `accept: boolean` | Recipient only |
| `message` | `threadId: UUID`, `body: 1..4000`, `consent: true` | Accepted thread participant |
| `block` | `memberId: UUID` | Stops interaction and removes mutual location connection |
| `report` | `memberId: UUID`, `reason: 1..1000` | Stores private encrypted report; no moderator-consumer integration yet |
| `invite` | `code: string` | Trimmed 16 hexadecimal characters, case insensitive |
| `invitationDecision` | `connectionId: UUID`, `accept: boolean` | Recipient only |
| `removeConnection` | `connectionId: UUID` | Connection participant |
| `startSharing` | `connectionId: UUID`, `consent: true` | Accepted connection, owner opts in |
| `stopSharing` | None | Revokes current account's grants/position |
| `position` | `lat`, `lng`, `accuracy`, `capturedAt` | Sender has an active grant |

Text bounds apply after trimming. Latitude −90..90, longitude −180..180,
accuracy 0..100000 meters; capturedAt is positive integer milliseconds and must
be recent (no older than 60 seconds or more than 10 seconds in the future).

Snapshot shape (see generated schema for complete constraints):

```ts
{
  me: { id, name, code },
  joined: number[],
  posts: [{
    id, circle, author: { id, name }, title, body, createdAt,
    liked, likes, replyCount,
    replies: [{ id, author: { id, name }, body, createdAt }]
  }],
  nextPost: number | null,
  threads: [{
    id, member: { id, name }, incoming,
    status: "pending" | "accepted" | "declined", updatedAt
  }],
  connections: [{
    id, member: { id, name }, incoming, status: "pending" | "accepted",
    sharingUntil, receivingUntil,
    position: { lat, lng, accuracy, capturedAt } | null
  }],
  messages: [{ id, authorId, body, createdAt }],
  nextMessage: number | null
}
```

IDs are UUIDs except invitation code. `incoming` means the current account is the
recipient. `sharingUntil` describes the current account's grant; `receivingUntil`
describes the other person's grant (0 when inactive). `position` is the other
person's currently permitted, fresh fix. Account email/phone are never included.

Posts: 30 per page; replies: latest 100 per returned post; threads: latest 100;
messages: 50 per page. Writes use monotonic timestamps to keep these time-based cursors stable;
preserve that behavior or coordinate cursor changes with the types and UI.
Chat polls every five seconds while visible; no WebSocket/SSE/push service exists.

GPS grants expire after 15 minutes. Fixes expire within one minute without a new
upload. No history is stored. Leaving/hiding the sharing page, quick exit,
revocation or logout stops uploads; the server independently checks grant expiry.
An invitation or recipient acceptance must never activate someone else's GPS.
Expired rows are removed on API access, not by a scheduled cleanup worker.

Messages and positions are encrypted at rest using server-held AES-256-GCM keys;
the server can decrypt them. Public circle posts/replies are shared plaintext.
Do not market this as end-to-end encryption or verified physical safety.

## Map directory

`GET /api/places?lat=9.03&lng=38.74`, session required; 20 lookups/min/account.
No write endpoint or local verified-institution registry exists.

Response:

```ts
{
  places: [{
    id: string, name: string,
    kind: "hospital" | "clinic" | "police" | "support",
    lat: number, lng: number, address: string, phone: string,
    hours: string, source: string /* original OSM record URL */
  }],
  fetchedAt: number,
  source: "OpenStreetMap"
}
```

The route rounds coordinates to two decimals before querying a 5 km area. Up to
250 results, 10-minute cache, bounded provider response and 14-second upstream
timeout. Missing contact metadata can be an empty string. Outage returns 503
`map_service_unavailable`; never fabricate fallback centers or verification.
`ADEY_OVERPASS_URL` selects an HTTPS-compatible Overpass provider. Leaflet tile
requests go from browser to OSM after map-provider consent. These providers see
IP/area information; the place API does not publish a user's live position.

## Private preferences and practice features

`GET /api/features` → `FeatureState`.
`POST /api/features` → updated `FeatureState` (200), maximum 16,000 bytes:

```ts
{
  requestId: string, // UUID
  version: number,   // current nonnegative state version
  synthetic: true,   // mandatory: this endpoint is for practice data
  command: FeatureCommand
}
```

State has literal `demo: true`, `version`, `expiresAt`, `consent`, `language`,
`permissions`, `mood`, `assessment`, `joined`, `notifications`, `professional`,
`bookmarks`, `posts`, `threads`, `gatherings`, `verified`, `buddy`, `family`,
`contacts`, `guards`, `emergency`, `incidents`, `assistant`, `feedback`, `content`,
and `sms`. Exact nested fields are in the generated `FeatureState` schema.

| UI area | Current command types |
| --- | --- |
| Consent/settings | `consent`, `permission`, `language`, `notification`, `professional`, `clearData` |
| Home/checklist/resources | `mood`, `assessment`, `bookmark` |
| Emergency/diary | `guard`, `emergency`, `incident`, `removeIncident`, `contact`, `removeContact`, `stopSharing` |
| Guidance/access | `assistant`, `clearAssistant`, `sms` |
| Partner/gatherings | `gathering`, `rsvp`, `feedback`, `content`, `contentReview`, `moderate`, `verification` |

The schema also retains legacy `join`, `post`, `reply`, `postAction`, `thread`,
`threadAction`, `message`, `demoReply`, `buddyPlan`, `buddy`, `familyInvite` and
`family` commands. They modify private simulations, **not** the shared community.
Do not connect new circles/chat/family screens to them.

Permissions: `storage`, `location`, `microphone`, `speech`, `sharing`, `statistics`.
Languages: `en`, `am`, `om`, `ti`, `so`. Language selection works before storage
consent. Mutations are transactional; stale versions return 409 `changed`; retain
request ID on retry. Last 100 receipts retained, 120 writes/min/account.

Incident entry contract:

```ts
{
  id?: string, // nonempty, <=80 if supplied
  date: string, // YYYY-MM-DD pattern
  person: string, relationship: string, // trimmed 1..120
  category: "physical" | "emotional" | "sexual" | "financial" | "digital" | "other",
  place: string, // <=160, may be empty
  notes: string, // trimmed 1..2000
  witnesses: string, // <=300
  impact: string, nextSteps: string // each <=500
}
```

Workspaces are encrypted per account and expire after 24 hours. `clearData`
resets this private workspace while retaining language; it does not delete shared
content or accounts. This is not an evidence-retention service. SOS commands
never dispatch help; assistant commands use resource-keyword matching, not RAG.

## Legacy support referral demo (separate service)

Browser calls go through `/api/proxy/support/...`; upstream paths start
`/api/support/...`. Proxy requires an account session and only permits the
allowlisted paths/methods. It does not forward the account JWT/cookies. Recovery
and reviewer credentials are separate `Authorization: Bearer <64-hex-code>`
headers. Never turn an ordinary account or demo professional toggle into reviewer access.

| Browser route | Method/body | Response |
| --- | --- | --- |
| `/api/proxy/support/config` | GET | `{connected:true,demo:true,retentionHours:24,authMode:"local"|"sites",externalDelivery:false}` |
| `/api/proxy/support/requests` | POST `{need,scenario,consent:true,synthetic:true}`, recovery bearer | SupportRequest (201) |
| `/api/proxy/support/request` | GET, recovery bearer | SupportRequest |
| Same | PATCH `{action:"accept",version,consent:true}` or `{action:"decline",version,consent?:boolean}` | SupportRequest |
| Same | DELETE, recovery bearer | `{deleted:true}` |
| `/api/proxy/support/partner` | GET, reviewer credential | `{requests:SupportRequest[],demo:true}` |
| `/api/proxy/support/partner/:uuid` | PATCH `{action:"acknowledge",version}` or `{action:"offer",version,referral:need}` | SupportRequest |

`need`: `legal | health | emotional | protection`.
`scenario`: `relationship | online | workplace`.

```ts
type SupportRequest = {
  id: string; status: SupportStatus; version: number;
  createdAt: number; updatedAt: number; expiresAt: number;
  need: SupportNeed; scenario: SupportScenario;
  consentVersion: "demo-v1"; referral: SupportNeed | null;
  events: { type: SupportStatus; at: number }[];
};
// received → acknowledged → referral_offered → referral_accepted/referral_declined
```

The survivor `ReportFeature` exists but is **not routed** by the current feature
router. `/dashboard/report` shows reporting guidance and diary links, without a map. Restore a deliberate survivor
entry/status UI before claiming an end-to-end report journey. The partner screen
still accesses this demo service. It is not a live institutional dispatch service.

Run its server separately with `npm start` in the parent repository. The frontend's
`ADEY_UPSTREAM_API_URL` defaults to `http://127.0.0.1:4187/api/`. This setting
changes **only this support proxy**, not accounts, community, places or features.
Proxy bounds: 4 KB request, 1 MB response, 15-second timeout, no redirects or
arbitrary target paths, no upstream Set-Cookie forwarding.

## Database and retention map

| Tables/entities | Ownership and data |
| --- | --- |
| `accounts` | id, one unique email or phone_number, display_name, password_hash, password_salt, created_at |
| `auth_sessions` | id, user_id FK, expires_at; checked with every JWT |
| `auth_limits` | keyed/hash buckets, hits, expires_at |
| `preview_accounts` | temporary account ID and expires_at, only local review database |
| `feature_workspaces` | user_id, encrypted payload, expires_at; 24-hour private simulations |
| `community_profiles`, `community_memberships` | Invitation code and per-account circle membership |
| `community_posts`, `community_replies`, `community_likes` | Shared authored content and per-account likes; ownership required for deletion |
| `community_threads`, `community_messages` | Participants/acceptance status and encrypted message payloads |
| `community_blocks`, `community_reports` | Blocking relationships, encrypted reports; no real moderation consumer |
| `community_connections`, `community_grants`, `community_positions` | Accepted trusted-person links, directional time-limited grants, encrypted current fix |
| `community_receipts` | Account/request-id pairs for mutation idempotency, 24-hour retention |

See actual CREATE TABLE statements in the stores for keys, indexes and cascades.
Shared records reference accounts with cascading deletion. No public account
removal endpoint exists. Shared posts/messages are not automatically subject to
the private workspace's 24-hour expiry. Production retention, deletion jobs,
backups and key rotation need deliberate implementation. Replacing the signing
secret also affects decryption of currently stored encrypted data.

## Connecting a Python or other production backend

Recommended approach: preserve the same-origin Next.js boundary and wire schemas;
replace each server-side storage implementation with an authenticated backend
adapter. This avoids changing every screen at once.

1. Agree on identity/session authority. Either keep Next.js session verification
   and authenticate the Next.js service to the backend, or migrate auth with an
   explicit server-side adapter. Never accept a browser-supplied actor ID or expose
   a service secret in `NEXT_PUBLIC_*`. Reimplement revocation and expiry checks.
2. Implement shared community commands/snapshots first, matching the generated
   schemas plus consent, blocking, ownership, recipient-only acceptance and expiry
   rules. Preserve transactional idempotency and read isolation.
3. Add organization/professional roles, actual referral delivery and audit events.
   These are new backend contracts requiring coordinated UI/types work, not hidden
   existing endpoints. Restore the report/status route alongside them.
4. Replace private simulation tools individually. Do not remove `synthetic:true`
   or `demo:true` and treat the current temporary store as production evidence,
   emergency dispatch or clinical support.
5. Provide verified directory records and a stable provider; keep freshness/source
   fields explicit. Retain manual fallback/error handling when a provider is down.
6. Run the same API/browser checks against disposable data before switching the
   deployed service. Add recovery, deletion, role/tenant tests as those services land.

An absolute `NEXT_PUBLIC_API_BASE_URL` pointing to Python is **not** sufficient:
current browser fetch rejects another origin, auth cookies remain owned by Next,
and only the support subset is proxied. Add server-side adapters for the other
routes or design a coordinated same-origin reverse-proxy/auth migration.

## Environment and validation

Node >=22.13, Next.js with Node runtime, persistent private disk; not static hosting.

| Variable | Use |
| --- | --- |
| `NEXT_PUBLIC_API_BASE_URL` | Browser base, normally `/api`; no secrets |
| `NEXT_PUBLIC_API_TIMEOUT_MS` | Browser default timeout, normally 15000 |
| `ADEY_AUTH_DATA_DIR` | Private durable SQLite/key directory; default `.adey-auth` |
| `ADEY_AUTH_SECRET` | Required production 64-hex secret; retain securely across restarts |
| `ADEY_APP_ORIGIN` | Exact public HTTPS origin for mutation checks behind proxy |
| `ADEY_UPSTREAM_API_URL` | Only the older support demo upstream |
| `ADEY_OVERPASS_URL` | HTTPS Overpass provider |
| `ADEY_UI_PREVIEW` | Development-only review; isolates all data under `ui-preview/` |

SQLite here assumes one persistent deployment, not independent replicas or
serverless ephemeral disks. GitHub Pages cannot serve these APIs. No service
credentials or runtime database should be committed.

Checks:

```sh
npm run lint
npx tsc --noEmit
npm run test:ui
node --test tests/translations.test.mjs
npm run docs:contracts
npm run build -- --webpack
```

With disposable normal-mode server storage:

```sh
ADEY_COMMUNITY_TEST_URL=http://127.0.0.1:4300 node --test tests/community-api.test.mjs
ADEY_AUTH_TEST_URL=http://127.0.0.1:4300 ADEY_PREVIEW_EXPECT_ENABLED=false \
  node --test tests/preview-connected.test.mjs
```

`tests/auth-session.test.mjs` also requires the separate support service; README
has its setup. `tests/browser_connected.py` checks registered users, shared chat,
consented device location and five-language responsive layouts using Chrome CDP.
External provider availability is separate from local route and UI test success.
