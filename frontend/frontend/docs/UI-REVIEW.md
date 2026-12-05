# Review Adey without normal sign-in

Run commands in the **Next.js frontend**, not the static prototype or coursework
folder. This local mode automatically creates a temporary session, so all server
checks remain in place while you inspect screens.

```sh
cd /home/welela/Pictures/adey-prototype/frontend
npm install
npm run preview
```

Open **http://127.0.0.1:3000/dashboard**. It redirects through `/preview` and opens
the dashboard without an email, phone number or password. To use a different port:

```sh
npm run preview -- --port 4306
```

Use one hostname consistently. If you configured `ADEY_APP_ORIGIN`, it must match
the local origin, or unset it for review. A port already in use needs a different
port. Do not run development and a production build simultaneously in this folder.

## What preview changes

- Enables `ADEY_UI_PREVIEW=true` for this development process only.
- Binds the preview server to `127.0.0.1`.
- Stores **all** review accounts, private tools, posts, conversations and location
  data in `<ADEY_AUTH_DATA_DIR>/ui-preview/` (default `.adey-auth/ui-preview/`).
- Keeps the ordinary account database separate. Your regular accounts and their
  conversations will not appear in this mode.
- Creates a temporary account with a real HttpOnly one-hour session. Reloading
  after expiry creates a fresh preview identity. Accounts become eligible for
  cleanup after 24 hours; cleanup runs when a new preview account is created.
- Preserves API authentication, consent, ownership checks and same-origin rules.
  An anonymous request to a protected API still returns 401.
- Does not enable a production bypass. `/api/auth/preview` is 404 in production
  even if the flag is set. Do not comment out middleware or API authorization.

Preview does not seed sample people or conversations. Use fictional content and
separate browser profiles to exercise interactions. Map providers and device
permissions are still real; enabling preview does not turn on GPS or microphones.

## Review checklist

| Review area | Direct path after the origin | Steps |
| --- | --- | --- |
| Home | `/dashboard` | Check slideshow, check-in and daily reading; consent is needed to save private practice data. |
| Circles | `/dashboard/circles` | Join a topic, create a post, add a reply, open its author handle. |
| Chat | `/dashboard/messages` | In another browser profile, create a second preview session. Request a conversation from a post's author; recipient accepts, then both can send. Two tabs normally share one account. |
| Map | `/dashboard/support` | Allow contacting the map provider; select a marker or place. Retry is available if the provider fails. |
| Family/trusted people | `/dashboard/family` | Exchange invitation codes between profiles, accept, then separately consent to share location. Keep the sharing page visible; stop sharing and verify the other profile loses access. |
| Report/consultation | `/dashboard/report`, `/dashboard/consultation` | Review dedicated guidance links and service-unavailable notices; these tabs contain no map and are not submission/booking forms. |
| Emergency | `/dashboard/emergency`, `/dashboard/duress`, `/dashboard/incidents` | Try clearly labeled practice controls, configure activation, add a fictional structured incident. |
| Resources | `/dashboard/guidelines`, `/dashboard/reading`, `/dashboard/assessment` | Open a guide, bookmark it, inspect `/dashboard/saved`; complete or skip checklist questions. |
| Settings | `/dashboard/space` | Review permissions, emergency contacts, SOS settings, notification preferences and sign-out. |
| Languages | `/dashboard/languages` | Select each of en/am/om/ti/so; inspect Home, Circles, Support, Emergency and Guidelines at mobile widths. Public/auth pages remain largely English. |
| Secondary tools | `/dashboard/gatherings`, `/dashboard/ask`, `/dashboard/voice`, `/dashboard/sms` | Inspect their practice/device-dependent behavior. Gatherings currently needs this direct link. |
| Partner previews | `/dashboard/partner`, `/dashboard/studio`, `/dashboard/moderation`, `/dashboard/insights` | Studio/moderation are private practice; insights are illustrative. Partner inbox needs the separate demo service and reviewer credential. |
| Quick exit | Header exit icon, then `/calendar` | Only the neutral cover should be visible. Log period → select a date opens the app. This does not save a cycle record or erase browsing history. |

The [complete audit](FEATURE-MIGRATION.md) includes every routed screen and the
original screens that are missing or consolidated. Member, thread and guide
routes require IDs from an actual item; do not type the literal `:id`.

If quick exit was used, `/dashboard` continues to redirect to `/calendar` while
the cover cookie is set. Use **Log period**, then select a date to reopen it.

## Return to normal authentication

Stop preview with Ctrl+C, then run:

```sh
ADEY_UI_PREVIEW=false npm run dev -- --webpack
```

Open `/signup` or `/signin` in a fresh browser profile. Normal accounts use the
ordinary data directory again. An unauthenticated `/dashboard` request must go
to `/signin`; logged-in `/signin` and `/signup` must go to `/dashboard`.
If the cover is active, its redirect to `/calendar` takes precedence.

The old GitHub Pages deployment is a static app. It cannot run this session,
community or chat backend. Use this local frontend or a Node.js deployment.

## Automated checks

Use a disposable data directory for API tests. In one terminal:

```sh
ADEY_AUTH_DATA_DIR=/tmp/adey-review-check npm run preview -- --port 4306
```

In another:

```sh
ADEY_AUTH_TEST_URL=http://127.0.0.1:4306 ADEY_PREVIEW_EXPECT_ENABLED=true \
  node --test tests/preview-connected.test.mjs
node --test tests/translations.test.mjs
npm run test:ui
```

Run the same preview test with `ADEY_PREVIEW_EXPECT_ENABLED=false` against normal
development or production to verify the entry is disabled and anonymous APIs
remain protected. Legacy `preview-api.test.mjs` additionally expects the old
support demo service; the new connected preview test does not.
