# BRUH-Enat (Adey) — Voice-First & Low-Literacy Implementation Plan

**Status:** Proposed Architecture & Implementation Plan  
**Scope:** End-to-end voice-first navigation, spoken UI/content playback, voice dictation, and multilingual AI support across all 5 platform languages (`en`, `am`, `om`, `ti`, `so`) for low-literacy users.  
**Target Codebase:** `c:\Users\hp\adey-app` (`backend/` FastAPI + `frontend/frontend/` Next.js BFF & UI)

---

## 1. Executive Summary & Addis AI Evaluation

Users with low or no literacy cannot rely on reading text-heavy cards, navigating menus by label, or typing into search/diary/community forms. While `adey-app` already has a working voice chat pipeline inside **Ask Adey** (`POST /api/v1/rag/voice`), the rest of the application is text-first and depends on browser Web Speech APIs or incomplete TTS coverage.

### Does Addis AI (`docs.addisassistant.com`) Fit?

**Yes — for Ethiopian core languages (`am`, `om`, `ti`) and English (`en`), Addis AI is a major upgrade over `edge-tts` + Gemini-only voice, with one critical gap: Somali (`so`).**

Based on the Addis AI API documentation (`https://docs.addisassistant.com`):

| Capability | Addis AI Endpoint / Model | Supported Languages (from docs) | Fit for Adey |
| :--- | :--- | :--- | :--- |
| **Speech-to-Text (STT)** | `POST /api/v2/stt` (Addis Scribe, `multipart/form-data`, `audio` + `request_data={"language_code": ...}`) | `am`, `om`, `ti`, `en`, `sw`, `ha`, `sid`, `wal` | **Strong fit** for `am`, `om`, `ti`, `en` (tuned for Ethiopian accents/phonemes). **Gap:** `so` (Somali) not listed. |
| **Text-to-Speech (TTS)** | `POST /api/v1/voice/generations` (Addis Voices 2) & `POST /api/v1/voice/generations/stream` (`output_format: "mp3_44100"`), plus `wss://api.addisassistant.com/api/v1/realtime/voice` | `am` (e.g. `am-hamen`), `om` (e.g. `om-bikila`), `ti` (e.g. `ti-berhane`), `sw`, `ha`, `sid`, `wal` | **Solves our biggest gap:** `edge-tts` lacks `om` and `ti` completely. **Gap:** `so` and `en` are not listed in Addis Voices 2 TTS. |
| **Chat / LLM** | `POST /api/v1/chat_generate` (`Addis-፩-አሌፍ`, supports `prompt`, `target_language`, `system`, `conversation_history`, `generation_config`, and `multipart/form-data`) | `am`, `om`, `ti`, `en`, etc. | **Promising for `am`/`om`/`ti`**, but must be benchmarked against our RAG grounding (`[SRC:<chunk_id>]` citations, T4 overrides, JSON structured outputs) and does not cover `so`. |
| **Translation** | `POST /api/v1/translate` | `am`, `om`, `ti`, `en`, etc. | Useful helper for cross-language queries/content. |
| **Authentication** | Header `x-api-key: $ADDIS_API_KEY` against `https://api.addisassistant.com` | — | Simple server-side integration (never expose key to Next.js client). |

### Recommended Provider Strategy (No Language Left Behind)

Because **Somali (`so`)** is a required language in BRUH-Enat (`SUPPORTED_LANGS = ("en", "am", "om", "ti", "so")`) and Addis AI does not currently list Somali in its STT/TTS/LLM catalog, we should implement a **Language-Aware Multi-Provider Adapter** where **Addis AI is primary for `am`, `om`, `ti` (and STT `en`)**, while **Gemini / `edge-tts` / Static Audio Packs** cover **`so` (and `en` TTS)** and serve as automatic fallback:

| Feature / Layer | `am` (Amharic) | `om` (Afaan Oromoo) | `ti` (Tigrinya) | `so` (Somali) | `en` (English) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Fixed UI / Guides / Helplines / Playbooks TTS** | Static MP3 Pack + Addis Voices 2 | Static MP3 Pack + Addis Voices 2 | Static MP3 Pack + Addis Voices 2 | Static MP3 Pack + `edge-tts` (`so-SO-UbaxNeural`) | Static MP3 Pack + `edge-tts` (`en-KE-AsiliaNeural`) |
| **Dynamic TTS** (Ask Adey, posts, search results) | **Addis Voices 2** stream (`edge-tts` fallback) | **Addis Voices 2** stream | **Addis Voices 2** stream | **`edge-tts`** (`so-SO-UbaxNeural`) | **`edge-tts`** (`en-KE-AsiliaNeural`) |
| **STT** (Commands, Ask Adey, Dictation) | **Addis Scribe** `/api/v2/stt` (Gemini fallback) | **Addis Scribe** `/api/v2/stt` (Gemini fallback) | **Addis Scribe** `/api/v2/stt` (Gemini fallback) | **Gemini Multimodal STT** (existing `transcribe_audio_in_memory`) | **Addis Scribe** `/api/v2/stt` (Gemini fallback) |
| **RAG LLM / Intent Classification** | **Addis AI** `/api/v1/chat_generate` *or* Gemini (configurable via `LLM_PROVIDER`) | **Addis AI** `/api/v1/chat_generate` *or* Gemini | **Addis AI** `/api/v1/chat_generate` *or* Gemini | **Gemini** (with deterministic crisis/directory fallback) | **Gemini** or **Addis AI** |

> **Why keep a hybrid adapter?**
> 1. **100% 5-language coverage:** Somali (`so`) users do not lose voice or Ask Adey.
> 2. **Resilience:** If one upstream API hits rate limits, network errors, or missing `API_KEY` in local dev, the app falls back seamlessly rather than breaking safety flows.
> 3. **Cost & 2G/3G latency:** Pre-generated static audio clips for fixed UI labels, navigation, helplines (`7711`, `907`, `991`, `861`), and page guides play instantly with zero API round-trip.

---

## 2. Current Codebase Audit (Gaps to Fix)

Inspecting the current implementation reveals five concrete obstacles for low-literacy users:

1. **Browser-dependent Voice Navigation ([assistant-and-access.tsx](file:///c:/Users/hp/adey-app/frontend/frontend/src/components/features/assistant-and-access.tsx)):**
   - `VoiceFeature` relies on `window.SpeechRecognition` / `window.speechSynthesis`. On most mobile and desktop browsers, speech recognition/synthesis is missing or unreliable for `am-ET`, `om-ET`, `ti-ET`, and `so-SO`.
   - It is gated by `data.permissions.speech` from the legacy `/api/features` SQLite store (`feature-store.ts`), not the main FastAPI consent/auth model.
   - Users must manually tap "Speak to type", read their transcribed text in a `<textarea>`, and tap another button to navigate.
2. **Incomplete Backend TTS ([backend/app/modules/rag/voice_io.py](file:///c:/Users/hp/adey-app/backend/app/modules/rag/voice_io.py)):**
   - `TTS_VOICES` only defines `"am"`, `"en"`, and `"so"`. Requesting `"om"` or `"ti"` immediately returns `(None, None)`.
   - Also note: `edge_tts` can fail on Windows environments with strict SSL cert stores (`SSLCertVerificationError` against `speech.platform.bing.com`) and needs explicit SSL/fallback handling.
3. **Text-Only Intent Router ([backend/app/modules/voice/router.py](file:///c:/Users/hp/adey-app/backend/app/modules/voice/router.py)):**
   - `POST /api/v1/voice/interpret` only accepts a text `transcript`, uses tiny hardcoded keyword tuples, returns English-only `spoken_guidance` and `non_voice_fallback` even when `language` is `am`/`om`/`ti`/`so`, returns no audio, and covers only 6 routes.
4. **No App-Wide "Read Aloud" / Audio Guidance:**
   - Only `Ask Adey` (`AssistantFeature`) has a `Listen` button and `MediaRecorder` mic button.
   - Core pages—Home, Guidelines, Guide Detail, Helplines, Emergency/SOS, Duress, Support Map, Community Circles/Posts, Incident Diary, Assessment, and [PageGuideButton](file:///c:/Users/hp/adey-app/frontend/frontend/src/components/protected/page-guide.tsx)—have zero spoken audio controls.
5. **No Voice Dictation or Zero-Typing Entry Flows:**
   - Creating a post, replying in a circle, writing in the Incident Diary, sending a private chat message, or signing up requires typing.
   - Language selection on the landing page ([public-landing.tsx](file:///c:/Users/hp/adey-app/frontend/frontend/src/components/public-landing.tsx)) and in [app-shell.tsx](file:///c:/Users/hp/adey-app/frontend/frontend/src/components/protected/app-shell.tsx) shows written text without letting a non-reader hear each language name spoken aloud.

---

## 3. Target Backend Architecture (`backend/`)

### 3.1 New Addis AI Client (`backend/app/modules/rag/addis_ai.py`)

Create an async `httpx` client wrapping Addis AI endpoints using `x-api-key: settings.ADDIS_API_KEY`:

- **Settings additions (`backend/app/core/config.py` & `.env.example`):**
  - `ADDIS_API_KEY: str = ""`
  - `ADDIS_BASE_URL: str = "https://api.addisassistant.com"`
  - `ADDIS_TIMEOUT_SECONDS: float = 25.0`
  - `ADDIS_VOICE_IDS: dict[str, str]` (defaults: `{"am": "am-hamen", "om": "om-bikila", "ti": "ti-berhane"}`, configurable via env; dynamically refreshable/verifiable against Addis Voices catalog on startup/cache)
  - `STT_PROVIDER: Literal["auto", "addis", "gemini"] = "auto"`
  - `TTS_PROVIDER: Literal["auto", "addis", "edge"] = "auto"`
  - `LLM_PROVIDER: Literal["auto", "gemini", "addis"] = "gemini"` (default `gemini` until `Addis-፩-አሌፍ` passes RAG citation/safety evals; `"auto"` can route `am`/`om`/`ti` to Addis AI and `so`/`en` to Gemini)
- **Methods in `addis_ai.py`:**
  1. `transcribe_addis_stt(audio_bytes, mime_type, lang_hint)` → `POST /api/v2/stt` (`multipart/form-data` with `audio` file and `request_data` JSON `{"language_code": lang}`). Note: convert/normalize filename extension by MIME (`webm`, `ogg`, `wav`, `mp3`, `mp4`) and verify browser `audio/webm` support with `/api/v2/stt` during integration testing (transcode in-RAM or request `wav`/`ogg`/`mp4` from browser if `/api/v2/stt` requires specific codecs).
  2. `synthesize_addis_tts(text, lang, voice_id=None)` → prefer **`POST /api/v1/voice/generations/stream`** (`output_format: "mp3_44100"`) so audio streams directly into memory without persisting durable audio clips on Addis AI storage (`audio_url`), falling back to `POST /api/v1/voice/generations` + immediate byte fetch if streaming is unavailable.
  3. `chat_addis_generate(messages, target_language, max_tokens, temperature)` → `POST /api/v1/chat_generate` mapping `system` prompt, `conversation_history`, and latest `prompt`.

### 3.2 Upgrade Voice I/O (`backend/app/modules/rag/voice_io.py`)

Refactor `transcribe_audio_in_memory` and `synthesize_speech_in_memory` to route by language + provider availability:

- **STT routing (`transcribe_audio_in_memory`):**
  1. Validate `MAX_VOICE_AUDIO_BYTES` (10 MB) and `ALLOWED_AUDIO_MIMES` as today.
  2. If `lang_hint == "so"`: use Gemini multimodal STT (`_transcribe_with_gemini`) directly (since Addis AI doesn't support Somali).
  3. Otherwise (`am`, `om`, `ti`, `en`, or `None`): try **Addis Scribe** (`transcribe_addis_stt`) first when `ADDIS_API_KEY` is set; if unavailable/error/empty, automatically fall back to Gemini multimodal STT when `GEMINI_API_KEY` is set.
  4. Never log audio bytes or transcripts (`audio_retained = False`).
- **TTS routing (`synthesize_speech_in_memory`):**
  1. Clean text with `clean_text_for_speech` (strip `[SRC:...]`, URLs, markdown symbols, expand short helpline digits cleanly for speech if helpful, e.g. `7711`).
  2. If `lang in ("am", "om", "ti")` and `ADDIS_API_KEY` is configured: try **Addis Voices 2** (`synthesize_addis_tts`) first.
  3. If `lang in ("en", "so")` or Addis TTS fails on `"am"`: use **`edge-tts`** (`am-ET-MekdesNeural`, `en-KE-AsiliaNeural`, `so-SO-UbaxNeural`).
  4. Return `(audio_bytes, "audio/mpeg")` or `(None, None)` cleanly so callers can fall back to static packs or browser `speechSynthesis`.

### 3.3 Upgrade Voice Endpoints (`backend/app/modules/voice/router.py`)

Keep `POST /api/v1/voice/interpret` for backwards compatibility, localize its responses in all 5 languages, and add **three voice-first endpoints**:

1. **`POST /api/v1/voice/command`** (Multipart form: `audio`, `lang`, `mic_permission_confirmed`, `include_audio=true`):
   - Runs `transcribe_audio_in_memory` in RAM.
   - Classifies intent across all user-facing routes:
     - `trigger_sos` (`/dashboard/emergency`)
     - `open_helplines` (`/dashboard/helplines`)
     - `open_duress` (`/dashboard/duress`)
     - `quick_exit` (`/calendar`)
     - `open_directory` (`/dashboard/support`)
     - `open_buddy` (`/dashboard/buddy`)
     - `open_family` (`/dashboard/family`)
     - `open_resources` (`/dashboard/guidelines`)
     - `open_circles` (`/dashboard/circles`)
     - `open_messages` (`/dashboard/messages`)
     - `open_diary` (`/dashboard/incidents`)
     - `open_self_care` (`/dashboard`)
     - `ask_adey` (`/dashboard/ask`) — **smart fallback:** if the user speaks a full question instead of a navigation command, classify as `ask_adey` (or optionally answer directly via `answer_rag_query` and return the spoken RAG reply + citations + audio!).
   - Uses a 5-language keyword table **plus** LLM structured intent classification (`addis` or `gemini`, JSON-extracted) when an API key is configured.
   - Returns `{ intent, target_route, transcript, detected_lang, spoken_guidance, audio_base64, audio_mime, requires_confirmation, audio_retained: false }`.
   - Sets `requires_confirmation: true` for high-impact actions (`trigger_sos`, `quick_exit`) so the UI prompts with a spoken + large icon confirmation before firing.
2. **`POST /api/v1/voice/transcribe`** (Multipart form: `audio`, `lang`, `mic_permission_confirmed`):
   - Pure in-RAM dictation endpoint for Incident Diary, Community Posts/Replies, and Private Chat. Returns `{ transcript, detected_lang, confidence, audio_retained: false }`.
3. **`POST /api/v1/voice/speak`** (JSON: `{ text, lang }`, capped at e.g. 2,500 chars, rate-limited):
   - Synthesizes speech in RAM (`synthesize_speech_in_memory`) and returns MP3 bytes (`audio/mpeg`) or JSON base64 for `<SpeakButton />` on dynamic content (posts, directory cards, custom reading).
   - For public/static content, support `Cache-Control` or server-side LRU cache on non-sensitive public text; for private user content (diary/messages), set `Cache-Control: private, no-store` and do not cache.

### 3.4 Optional Telegram Voice Continuity (`backend/app/modules/telegram/handlers.py`)

Because `telegram/handlers.py` already calls `transcribe_audio_in_memory` and `synthesize_speech_in_memory` directly, upgrading `voice_io.py` automatically gives Telegram voice-note users **Afaan Oromoo (`om`) and Tigrinya (`ti`) spoken voice replies** and Addis Scribe STT with zero duplicate code.

---

## 4. Target Frontend Architecture (`frontend/frontend/`)

### 4.1 New BFF API Routes (`frontend/frontend/src/app/api/voice/`)

Keep all API keys server-side (`BACKEND_API_URL` / `ADDIS_API_KEY` never touch the browser):

- `POST /api/voice/command` → proxies multipart audio (`max 10 MB`) via `optionalBackendSessionFetch` / `backendRawFetch` to `voice/command`.
- `POST /api/voice/transcribe` → proxies multipart audio to `voice/transcribe`.
- `POST /api/voice/speak` → proxies `{ text, lang }` to `voice/speak` (returning `audio/mpeg` binary stream or base64 JSON).
- Update `src/lib/api-client.ts` with `apiClient.voice.command(...)`, `apiClient.voice.transcribe(...)`, and `apiClient.voice.speak(...)`.

### 4.2 Static Pre-Generated Audio Assets (`frontend/frontend/public/audio/{lang}/`)

For low-literacy users on slow/unstable connections, generate and bundle lightweight `.mp3` clips (via a build/prep script calling Addis Voices 2 for `am`/`om`/`ti` and `edge-tts` for `en`/`so`, then human-reviewed by native speakers) for:
- Language names spoken in their own language (`"English"`, `"አማርኛ"`, `"Afaan Oromoo"`, `"ትግርኛ"`, `"Af-Soomaali"`)
- All primary navigation labels & quick actions
- `PAGE_GUIDES` summaries ([page-guides.ts](file:///c:/Users/hp/adey-app/frontend/frontend/src/lib/page-guides.ts))
- Emergency helplines (`7711`, `907`, `991`, `861`, `0905012823`) & SOS/Quick Exit explanations
- The 12 curated survivor playbooks (`backend/data/curated/playbooks_and_tier_i.json`)

This guarantees **instant playback even when offline or when TTS APIs are unconfigured/throttled**.

### 4.3 Global `VoiceProvider` & Reusable Components

Create `frontend/frontend/src/context/VoiceContext.tsx` mounted inside `AppShell` (and a lightweight public variant for `/`, `/signin`, `/signup`):

- **Single shared `Audio` playback manager:** Only one clip plays at a time; tapping a second `<SpeakButton />` stops the first cleanly.
- **Immediate Safety Kill Switch:** Listens to `adey:stop-device` (triggered by Quick Exit in [app-shell.tsx](file:///c:/Users/hp/adey-app/frontend/frontend/src/components/protected/app-shell.tsx)), `pagehide`, and `document.hidden` to immediately pause/clear audio and stop/discard any active `MediaRecorder` stream.
- **Guided Voice Mode (opt-in toggle, OFF by default):** Stored in a non-sensitive UI cookie/state. When enabled, navigating to a screen plays its short static intro clip; when OFF (default), **nothing plays automatically** to protect survivors from unexpected loud audio if someone else is nearby.
- **Reusable UI primitives:**
  1. **`<SpeakButton text={...} staticKey={...} lang={...} label={...} />`**: Compact accessible speaker button (`volume` / `stop` icon from [icon.tsx](file:///c:/Users/hp/adey-app/frontend/frontend/src/components/ui/icon.tsx)) that checks static audio pack first, then `/api/voice/speak`, then `window.speechSynthesis` as last-resort fallback.
  2. **`<VoiceDictateButton onTranscript={(text) => ...} />`**: Mic button beside text inputs that records audio → `/api/voice/transcribe` → appends/sets field text and offers a 1-tap `Listen` check before submitting.
  3. **`<VoiceCommandDock />`**: Persistent accessible mic button in the dashboard header/bottom bar so a user on *any* screen can speak a command or question in `am`, `om`, `ti`, `so`, or `en` and be guided/routed hands-free.

---

## 5. Low-Literacy UX Redesign Across Key Screens

Voice-first means pairing **spoken audio + unmistakable icons/colors + minimal reading required**:

1. **Public Entry & Language Picker ([public-landing.tsx](file:///c:/Users/hp/adey-app/frontend/frontend/src/components/public-landing.tsx), [app-shell.tsx](file:///c:/Users/hp/adey-app/frontend/frontend/src/components/protected/app-shell.tsx)):**
   - Add a `<SpeakButton />` next to every language option (`EN`, `AM`, `OM`, `TI`, `SO`) so a non-reader can tap to hear *"Afaan Oromoo"*, *"ትግርኛ"*, etc. before selecting.
   - Make **Guest Entry** (`POST /api/auth/guest` → `/dashboard`) visually clear with icon + spoken welcome, so users who cannot type emails/passwords can still access guides, helplines, map, and Ask Adey.
2. **Page Headers & Guides ([shared.tsx](file:///c:/Users/hp/adey-app/frontend/frontend/src/components/features/shared.tsx), [page-guide.tsx](file:///c:/Users/hp/adey-app/frontend/frontend/src/components/protected/page-guide.tsx)):**
   - Put a `<SpeakButton />` right next to `PageGuideButton` in `Title` so every page has both `?` (visual guide) and `🔊` (hear what this page does and what to tap).
   - Inside the `PageGuideButton` modal, add **"Listen to guide"** at the top.
3. **Home Dashboard ([home-and-guides.tsx](file:///c:/Users/hp/adey-app/frontend/frontend/src/components/features/home-and-guides.tsx)):**
   - Top **Audio-Visual Quick Tiles** with distinct icons, high-contrast color accents, short 2-word labels, and speaker buttons:
     - **Ask Adey by Voice** (`mic`)
     - **Call Helpline** (`phone`)
     - **Find Near Me** (`pin`)
     - **Listen to Guides** (`book`)
     - **Community** (`people`)
     - **Emergency SOS** (`alert`)
   - Mood check-in cards with large emoji/icon + `<SpeakButton />`.
4. **Helplines & Emergency ([emergency.tsx](file:///c:/Users/hp/adey-app/frontend/frontend/src/components/features/emergency.tsx), [verified-helplines.ts](file:///c:/Users/hp/adey-app/frontend/frontend/src/lib/verified-helplines.ts)):**
   - Every helpline card (`7711` EWLA, `907` Ambulance, `991` Addis Police, `861` Federal Police, `0905012823` UNHCR) gets a `<SpeakButton />` reading out who they are and when to call, paired with a large green/clear `tel:` Call button.
   - SOS/Duress controls include spoken confirmation prompts when triggered via voice command (with big `✔` Confirm / `✖` Cancel buttons) so background speech never causes accidental SOS alerts.
5. **Guidelines & Reading ([home-and-guides.tsx](file:///c:/Users/hp/adey-app/frontend/frontend/src/components/features/home-and-guides.tsx)):**
   - Add `<SpeakButton />` on every playbook, guideline summary, and guide detail page (`Listen to this guide`) so legal rights, 72-hour PEP timelines, and safety planning can be consumed entirely by ear.
6. **Community, Incident Diary & Private Chat ([connected/community.tsx](file:///c:/Users/hp/adey-app/frontend/frontend/src/components/connected/community.tsx), [emergency.tsx](file:///c:/Users/hp/adey-app/frontend/frontend/src/components/features/emergency.tsx)):**
   - Add `<SpeakButton />` on every post card, comment, and chat bubble so low-literacy users can listen to community stories and replies.
   - Add `<VoiceDictateButton />` on post composer, reply box, diary notes, and chat input so users can speak instead of typing.
7. **Deprecate Legacy `VoiceFeature` Silo ([assistant-and-access.tsx](file:///c:/Users/hp/adey-app/frontend/frontend/src/components/features/assistant-and-access.tsx)):**
   - Upgrade `/dashboard/voice` from the broken browser `SpeechRecognition` demo + legacy `/api/features` permission gate to an accessible **Voice Settings & Practice Hub** (toggle Guided Voice Mode, test mic/speaker in all 5 languages, use `MediaRecorder` → `/api/voice/command`).

---

## 6. Safety, Privacy & Non-Functional Guardrails

- **Discreet by default (`Do No Harm`):** Never autoplay audio on page load unless the user explicitly turns on **Guided Voice Mode**. Display a subtle *"Headphones recommended"* icon indicator next to audio controls.
- **Instant Quick Exit (`adey:stop-device`):** Tapping Quick Exit or switching tabs (`visibilitychange`) must synchronously abort `MediaRecorder`, stop `Audio` playback, cancel `speechSynthesis`, and redirect to `/calendar`.
- **Zero Audio Retention (`FR-212`):** `/api/v1/voice/command`, `/api/v1/voice/transcribe`, `/api/v1/voice/speak`, and `/api/v1/rag/voice` process audio strictly in RAM (`audio_retained = False`). Never write voice command clips to disk or logs.
- **External API Data Minimization:**
  - Use Addis Voices 2 **streaming** (`/api/v1/voice/generations/stream`) rather than `audio_url` persistence whenever possible.
  - Clearly disclose in permissions/settings when cloud voice processing is used, and **never** use external TTS/STT on locked/sensitive private data without explicit user action (`mic_permission_confirmed = True` / tapping Listen).
- **Non-Voice Parity (`FR-211`):** Every voice action must remain 100% usable via touch, keyboard, and screen readers (`aria-label`, `aria-pressed`, `role="status"`).

---

## 7. Phased Implementation & Verification Roadmap

### Phase 1 — Backend Voice & Addis AI Integration
- [ ] Add `ADDIS_API_KEY`, `ADDIS_BASE_URL`, `ADDIS_VOICE_IDS`, `STT_PROVIDER`, `TTS_PROVIDER`, `LLM_PROVIDER` to `backend/app/core/config.py` and `backend/.env.example`.
- [ ] Implement `backend/app/modules/rag/addis_ai.py` (`/api/v2/stt`, `/api/v1/voice/generations/stream`, `/api/v1/voice/generations`, `/api/v1/chat_generate`).
- [ ] Update `backend/app/modules/rag/voice_io.py` with language-aware routing (`am`/`om`/`ti` via Addis AI; `so`/`en` TTS via `edge-tts`; `so` STT via Gemini; SSL/cert fallback for `edge-tts`).
- [ ] Expand `backend/app/modules/voice/router.py` with `POST /api/v1/voice/command`, `POST /api/v1/voice/transcribe`, and `POST /api/v1/voice/speak`, localized across all 5 languages.
- [ ] Add unit & integration tests (mocked Addis AI + Gemini + `edge-tts` fallbacks) in `backend/tests/test_voice_first.py`.
- [ ] **Benchmark gate:** If considering Addis AI (`Addis-፩-አሌፍ`) for `rag/brain.py` instead of Gemini, run `backend/tests/test_rag_module.py` and a 5-language grounding audit to verify `[SRC:<chunk_id>]` citation fidelity, T4 crisis overrides, and Somali (`so`) fallback behavior.

### Phase 2 — Static Multilingual Audio Pack & BFF Routes
- [ ] Add Next.js BFF routes: `src/app/api/voice/command/route.ts`, `src/app/api/voice/transcribe/route.ts`, `src/app/api/voice/speak/route.ts` and decoders in `src/lib/api-client.ts`.
- [ ] Add a generator script (`backend/scripts/generate_voice_pack.py`) to build static MP3 clips in `frontend/frontend/public/audio/{en,am,om,ti,so}/` for language names, navigation labels, `PAGE_GUIDES`, helplines, and the 12 playbooks (with human native-speaker review tracked for `am`/`om`/`ti`/`so`).

### Phase 3 — Global Voice UI & Low-Literacy Controls
- [ ] Build `VoiceContext` + `<SpeakButton />` + `<VoiceDictateButton />` + `<VoiceCommandDock />` with full `adey:stop-device` / Quick Exit cleanup.
- [ ] Wire `<SpeakButton />` into `Title`, `PageGuideButton`, language pickers (`public-landing.tsx`, `app-shell.tsx`), `VERIFIED_HELPLINES`, Guidelines/Playbooks, Home quick tiles, and Community posts/replies.
- [ ] Wire `<VoiceDictateButton />` into Incident Diary, New Post / Reply, and Private Chat.
- [ ] Upgrade `VoiceFeature` (`/dashboard/voice`) to use the real backend voice pipeline instead of browser `SpeechRecognition` and legacy `/api/features`.

### Phase 4 — End-to-End & Device Verification
- [ ] Verify `MediaRecorder` codec compatibility (`audio/webm;codecs=opus` on Chrome/Android vs `audio/mp4` on Safari/iOS) against Addis Scribe `/api/v2/stt`.
- [ ] Run backend `pytest`, Next.js `npm run lint` / `npm run build`, and Playwright/browser checks for Quick Exit audio/mic cutoff, Guest Voice Ask Adey, and all 5 languages (`en`, `am`, `om`, `ti`, `so`).
