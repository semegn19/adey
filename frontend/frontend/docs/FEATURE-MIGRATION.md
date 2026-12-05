# Prototype coverage audit

Audited 3 December 2026 against `../dist/`, `../BRUH-Enat_PRD_v0.2.md`,
`../BRUH-Enat_SRS_v0.2.md`, the current feature router, components and API handlers.

**No: not every original page or complete workflow is implemented in the new app.**
Most main screens exist. Some original functions were deliberately consolidated,
some remain private simulations, and several are missing from the connected UI.
A screen being reachable does not mean a service receives its actions.

For no-login local review, follow [UI-REVIEW.md](UI-REVIEW.md).
For contracts and backend work, follow [BACKEND-INTEGRATION.md](BACKEND-INTEGRATION.md).

## Current routes

Paths in this table are relative to `/dashboard`. `:id` means an actual item ID,
not a literal URL segment. Circle IDs are integers 0–5; member and conversation
IDs come from the community API. Open a resource card to get its guide ID.

| Path | What is implemented | Limit or missing connection |
| --- | --- | --- |
| `/`, `/home` | Home slideshow, mood check-in, reading cards | Check-in is private 24-hour practice data. Reading mixes built-in resources and this account's demo publishing, not a verified professional feed. |
| `/circles` | Six topics, join/unjoin, shared posts | Empty until users contribute; no seeded conversations. |
| `/circle/:id` | Posts and replies within one topic, likes, author links | No live moderator workflow or shared-post save/report controls. |
| `/new-post/:id` | Publish to the chosen circle with consent | Requires a valid circle ID and session. |
| `/member/:id` | Public handle, conversation request, blocking | No verified professional identity; no email/phone exposure. |
| `/messages` | Incoming requests and conversation list | Recipient must accept; foreground polling, no push delivery. |
| `/conversation/:id` | Shared messages, own-message deletion | Accepted participants only; encryption at rest, not end-to-end. |
| `/gatherings` | Schedule a Google Meet link and RSVP | Private practice only; no shared attendance or Google Calendar/Meet provisioning. Not linked from the new circles screen. |
| `/support` | Interactive map, place filters and details, trusted-person entry | OpenStreetMap data, not a verified GBV referral directory. Stranger route matching is absent. |
| `/family` | Invitation code, accept/decline, remove connection, consent-based live GPS | Each person shares independently, foreground only, up to 15 minutes. No tracking history or background monitoring. |
| `/report` | Reporting guidance, diary and legal resource links, plus unavailable-service notice | No report submission/status flow here. The old `ReportFeature` component is not routed. |
| `/consultation` | Legal/wellbeing guidance links and unavailable-service notice | No appointment booking or verified professional chat. |
| `/emergency` | SOS practice, trigger choice and settings entry | No emergency dispatch, SMS or automatic police/hotline contact. |
| `/duress` | Duress practice and permission-based manual microphone recording | Always-listening voice and shake triggers are simulated. Clips are not uploaded as durable evidence. |
| `/incidents` | Structured diary, person/category summaries, encrypted file export/import | Account-private 24-hour practice store; no evidence-chain/institutional case system. |
| `/guidelines` | Categorized resources, source links | Static curated summaries, not a scraping and human-review pipeline. |
| `/guide/:id` | Resource detail | No automatically verified source freshness or professional case advice. |
| `/reading` | Reading list | Not a shared, approved professional publishing feed. |
| `/saved` | Bookmarked reading and legacy private saved items | Connected community posts cannot currently be saved here. |
| `/assessment` | Skippable relationship checklist | Educational prompts, not diagnosis or validated risk prediction. |
| `/ask` | Conversation-style resource guidance | Keyword-based demo, not connected RAG or an LLM. |
| `/voice` | Browser speech recognition/synthesis controls | Browser/language support varies; not a background safety service. |
| `/sms` | Menu demonstration | No telecom SMS/USSD gateway. |
| `/space` | Account summary, settings links and sign-out | No account deletion or password recovery UI. |
| `/languages` | English, Amharic, Afaan Oromoo, Tigrinya, Somali | Dashboard/catalog translations are drafts; native review remains. Auth/public pages are largely English. |
| `/permissions` | Separate application consent switches | Device permission still comes from the browser. Consent is not equivalent to an operating-system permission. |
| `/contacts` | Emergency contact form | Private practice data; adding a contact does not send an alert. |
| `/notifications` | Circle preference switches | Legacy account-only preferences, no connected notification service. |
| `/sos-settings` | Button/voice/shake preference, phrase, repeat interval, nearby preference | No always-on activation or delivery service. |
| `/verification` | Explanation and verification demonstration | No Fayda integration. PRD places Fayda outside hackathon scope. |
| `/partner` | Existing demo support reviewer inbox | Requires separate demo backend and reviewer credential; not a production institutional role. |
| `/studio` | Create/review demo article/video content | Private workspace, no organization verification or cross-account publishing. |
| `/moderation` | Private rehearsal feedback queue | Does not moderate the shared community or consume its reports. |
| `/insights` | Policymaker dashboard and export | Explicitly illustrative aggregate figures; no real survivor analytics pipeline. |

Public routes: `/`, `/signin`, `/signup`, `/calendar` and development-only
`/preview`. Unrecognized public URLs show the branded 404. Unknown dashboard
sections show an in-app unavailable message, not an HTTP 404.

## Original screens that were consolidated or are missing

| Static prototype screen/action | Current destination or gap |
| --- | --- |
| `community`, `chooseCircle`, `createPost`, `circle` | `/circles`, then `/circle/:id` and `/new-post/:id`. Topic selection is within circles. |
| `directory`, `place` | `/support`; selecting a marker/list item shows place details inline. No separate place URL. |
| `health`, `discover`, `resources`, `detail` | Guidelines, reading and guide details; removal of duplicate health content was requested. |
| `alerts`, `evidence`, `emergency`, `duress` | Emergency tabs, with diary at `/incidents`. |
| `camouflage`, `calendar` | `/calendar`: neutral cover → Log period → choose a date → dashboard. No stored period tracking or cycle predictions. |
| `account`, `settings`, `languages`, `sosSettings` | Real signin/signup plus My Space subpages. |
| `meetups`, `phone`, `voice` | `/gatherings`, `/sms`, `/voice`; simulations/device-dependent behavior as above. |
| `tools`, `coverage` | No standalone replacements; the everyday toolkit was explicitly removed. This audit provides coverage documentation. |
| `buddy` request/accept/active-walk sequence | **Missing from connected support UI.** Trusted-person sharing exists; it is not route matching. Old demo components/commands do not count as a reachable workflow. |
| `reporting`, `reportStatus` | **Missing from current survivor navigation.** The legacy demo service and unused report component remain, but `/report` currently offers guidance and diary links, without a map. |
| `communityRules` | No dedicated route in the feature router. |
| `feedback`, `correction` from institution/place details | No equivalent connected directory submission page. Private legacy feedback commands are not delivery to an institution. |
| Shared post save/hide/report and moderator actions | Missing from the new shared screens. An API member-report command stores reports, but there is no real moderator inbox consuming them. |

## Cross-cutting gaps

- Dashboard browsing currently requires a session, contrary to the PRD's guest
  reading/support access goal. Local preview is a development review tool, not
  production anonymous access.
- No email/phone ownership verification, recovery, production professional roles,
  organization approval or tenant boundaries. Self-selected demo professional
  settings must never become authorization.
- No background voice/shake listening, SMS/USSD integration, emergency delivery,
  push notifications, nearby-user alerting, or verified buddy matching.
- No live content approval/moderation, multilingual threat detection, RAG retrieval,
  verified service-directory maintenance or scraper/human verification workflow.
- Personal tools expire after 24 hours; this is unsuitable for a real evidence diary.
  Shared content has different retention. “Clear demo data” does not delete shared
  posts/messages or the account.
- Quick exit replaces the visible page and stops device activity; it cannot erase
  browser history, downloaded files, device monitoring or OS app previews.
- Live place search depends on an external Overpass provider. Its timeout/error
  state was verified; successful live retrieval was not verified in the earlier
  environment checks. Map rendering is a separate capability.

## Backend priorities

1. Restore a routed report submission → institution acknowledgement → referral
   → user decision journey, with verified organization access and honest delivery state.
2. Add shared community reporting/moderation and approved professional identities
   before inviting a survivor community to use it.
3. Replace private temporary diary/publishing/gathering simulations with consented,
   appropriately retained services, keeping emergency delivery explicitly disabled
   until a real integration and response process exist.
4. Complete guest-safe access, account recovery/deletion, verified directory data,
   notification delivery and language review.

These are findings and proposed next work, not claims that those services exist.
