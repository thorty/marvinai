# Marvin Interface Contracts

This document is the shared contract between the frontend, backend, and DevOps workstreams. All agents must keep their implementation compatible with this file.

## 1. Component Boundaries

### Frontend (`web`)

Responsibilities:

- Render the voice-first UI based on `pagedesign.png`.
- Capture microphone audio with `MediaRecorder`.
- Send recorded audio to `POST /api/voice`.
- Send typed fallback commands to `POST /api/text`.
- Execute returned frontend actions, such as playing radio or updating visible timer/list state.
- Play `reply_audio_url` returned by the backend.
- Display transcript, assistant reply, active radio, timers, and shopping list.

Non-responsibilities:

- No direct calls to STT, Piper, Ollama, SQLite, or external services.
- No business intent parsing beyond local UI affordances.
- No persistence except browser UI state.

### Backend (`api`)

Responsibilities:

- Expose the public Marvin API consumed by the frontend.
- Call STT, Piper TTS, and Ollama services.
- Normalize transcripts and route intents.
- Execute local domain actions for timers, shopping list, settings, and radio presets.
- Return a stable response envelope with text, audio, and frontend actions.
- Persist MVP data in SQLite.

Non-responsibilities:

- No browser audio playback.
- No direct UI rendering.
- No Home Assistant, Todoist, calendar, Spotify, or wake-word integration in MVP.

### DevOps (`compose`)

Responsibilities:

- Provide local Docker Compose orchestration for `web`, `api`, `stt`, `tts`, and `ollama`.
- Provide development commands and environment variables.
- Persist SQLite data and generated TTS audio through volumes.
- Keep service names aligned with backend defaults.

Non-responsibilities:

- No application business logic.
- No production cloud deployment in MVP.

## 2. Public Backend API

Base URL from frontend in local development:

```text
http://localhost:18080
```

Docker-internal service URL from frontend container if needed:

```text
http://api:8000
```

### `GET /health`

Returns basic backend health.

Response:

```json
{
  "status": "ok",
  "service": "marvin-api"
}
```

### `GET /api/status`

Returns dependency status for UI diagnostics.

Response:

```json
{
  "api": "ok",
  "stt": "ok",
  "tts": "ok",
  "llm": "ok"
}
```

Allowed values: `ok`, `degraded`, `unavailable`.

### `POST /api/text`

Processes typed text through the same intent pipeline as voice.

Request:

```json
{
  "text": "spiel swr3",
  "session_id": "local"
}
```

Response: `AssistantResponse`.

### `POST /api/voice`

Processes uploaded audio through STT, then the same intent pipeline as text.

Request:

- Content type: `multipart/form-data`
- Fields:
  - `audio`: required audio file, preferred browser output `audio/webm`.
  - `session_id`: optional string, default `local`.
  - `language`: optional string, default `de`.

Response: `AssistantResponse`.

### `GET /api/radio-presets`

Response:

```json
{
  "items": [
    {
      "id": "swr3",
      "name": "SWR3",
      "aliases": ["swr drei", "swr3"],
      "stream_url": "https://example.invalid/swr3.mp3",
      "is_default": true
    }
  ]
}
```

### `GET /api/timers`

Response:

```json
{
  "items": [
    {
      "id": "timer_123",
      "label": "10 Minuten",
      "duration_seconds": 600,
      "start_time": "2026-06-12T08:05:00Z",
      "end_time": "2026-06-12T08:15:00Z",
      "status": "running"
    }
  ]
}
```

### `POST /api/timers`

Request:

```json
{
  "duration_seconds": 600,
  "label": "10 Minuten"
}
```

Response:

```json
{
  "id": "timer_123",
  "label": "10 Minuten",
  "duration_seconds": 600,
  "start_time": "2026-06-12T08:05:00Z",
  "end_time": "2026-06-12T08:15:00Z",
  "status": "running"
}
```

### `PATCH /api/timers/{timer_id}`

Request:

```json
{
  "status": "cancelled"
}
```

Response: updated timer.

### `GET /api/shopping-list`

Response:

```json
{
  "items": [
    {
      "id": "item_123",
      "text": "Milch",
      "quantity": null,
      "unit": null,
      "done": false,
      "created_at": "2026-06-12T08:05:00Z",
      "updated_at": "2026-06-12T08:05:00Z"
    }
  ]
}
```

### `POST /api/shopping-list/items`

Request:

```json
{
  "text": "Milch",
  "quantity": null,
  "unit": null
}
```

Response: created shopping list item.

### `PATCH /api/shopping-list/items/{item_id}`

Request:

```json
{
  "done": true
}
```

Response: updated shopping list item.

### `GET /api/settings`

Response:

```json
{
  "default_radio_preset_id": "swr3",
  "tts_voice": "de_DE-thorsten-low",
  "llm_model": "qwen2.5:3b",
  "language": "de"
}
```

### `PATCH /api/settings`

Request: partial settings object.

Response: full updated settings object.

## 3. Shared Response Types

### `AssistantResponse`

```json
{
  "session_id": "local",
  "transcript": "spiel swr3",
  "intent": "play_radio",
  "reply_text": "Ich spiele SWR3.",
  "reply_audio_url": "/api/audio/abc123.wav",
  "actions": [
    {
      "type": "play_audio_stream",
      "label": "SWR3",
      "url": "https://example.invalid/swr3.mp3"
    }
  ],
  "error": null
}
```

Rules:

- `reply_text` is always present.
- `reply_audio_url` is present when Piper succeeds.
- If Piper fails, `reply_audio_url` is `null` and `error` explains the degraded state.
- `actions` may be empty, but must always be an array.
- `intent` must be one of the MVP intents listed below.

### MVP intents

```text
play_radio
stop_radio
set_timer
list_timers
shopping_list_add
shopping_list_read
shopping_list_done
start_my_day
free_question
unknown
```

### Error envelope

All non-2xx API errors should return:

```json
{
  "detail": {
    "code": "validation_error",
    "message": "Text must not be empty."
  }
}
```

## 4. Frontend Action Contract

The backend returns actions for UI-controlled behavior.

### `play_audio_stream`

```json
{
  "type": "play_audio_stream",
  "label": "SWR3",
  "url": "https://example.invalid/swr3.mp3"
}
```

Frontend behavior:

- Stop any currently playing radio stream.
- Set the player label to `label`.
- Load and play `url`.
- If browser autoplay blocks playback, show an actionable UI state.

### `stop_audio_stream`

```json
{
  "type": "stop_audio_stream"
}
```

Frontend behavior:

- Pause current radio stream.
- Preserve current preset for quick resume.

### `set_timer`

```json
{
  "type": "set_timer",
  "timer_id": "timer_123",
  "duration_seconds": 600,
  "ends_at": "2026-06-12T08:15:00Z"
}
```

Frontend behavior:

- Add or refresh the visible timer.
- Poll `GET /api/timers` or locally count down from `ends_at`.
- On expiry, play local alarm and fetch/play Piper expiry audio if provided by backend in a later response.

### `show_shopping_list`

```json
{
  "type": "show_shopping_list"
}
```

Frontend behavior:

- Refresh `GET /api/shopping-list`.
- Focus or highlight the list panel.

### `show_message`

```json
{
  "type": "show_message",
  "level": "info",
  "message": "Ich habe dich nicht verstanden."
}
```

Allowed levels: `info`, `warning`, `error`.

## 5. Internal Service Contracts

### STT service

Backend calls:

```text
POST http://stt:8000/transcribe
```

Request:

- `multipart/form-data`
- Field `audio`: uploaded audio file.
- Field `language`: optional, default `de`.

Expected response:

```json
{
  "text": "spiel swr3",
  "language": "de"
}
```

### Piper TTS service

Backend calls:

```text
POST http://tts:8000/speak
```

Request:

```json
{
  "text": "Ich spiele SWR3.",
  "voice": "de_DE-thorsten-low"
}
```

Expected response options:

- Preferred: binary `audio/wav`.
- Acceptable MVP fallback: JSON `{ "audio_url": "/audio/generated.wav" }` if the TTS container serves files.

Backend must expose final audio to frontend under:

```text
GET /api/audio/{file_name}
```

### Ollama service

Backend calls:

```text
POST http://ollama:11434/api/chat
```

Used only for `free_question` or optional motivational text.

Default model:

```text
qwen2.5:3b
```

## 6. Environment Variables

### Backend

```text
DATABASE_URL=sqlite:////data/marvin.db
STT_BASE_URL=http://stt:8000
TTS_BASE_URL=http://tts:8000
OLLAMA_BASE_URL=http://ollama:11434
OLLAMA_MODEL=qwen2.5:3b
DEFAULT_LANGUAGE=de
DEFAULT_TTS_VOICE=de_DE-thorsten-low
AUDIO_OUTPUT_DIR=/data/audio
CORS_ORIGINS=http://localhost:5173,http://localhost:3000
```

### Frontend

```text
VITE_API_BASE_URL=http://localhost:18080
```

If Next.js is used instead of Vite, use the equivalent public runtime variable, but keep the value and behavior the same.

## 7. Frontend Design Contract

Use `pagedesign.png` as the primary visual reference.

Required first-screen layout:

- Dark full-screen interface.
- Large central voice orb with microphone icon.
- Primary title near the orb: `Hi, I'm Marvin`.
- Short command hint below the title.
- Left side: current time card and live audio/radio card.
- Right side: timer card and shopping list card.
- Bottom status text: voice readiness and tap-to-speak hint.

Interaction states:

- `idle`: orb calm, status `VOICE - READY`.
- `recording`: orb visibly active, status `LISTENING`.
- `processing`: orb/loading state, status `THINKING`.
- `speaking`: reply audio playing, status `SPEAKING`.
- `error`: concise visible message, orb returns to idle after acknowledgement.

The frontend may adjust exact spacing responsively, but the first viewport must stay focused on the voice orb and the four utility panels.

## 8. Development Ownership

- Frontend agent owns `web/` and `web/README.md`.
- Backend agent owns `api/`, `api/README.md`, and backend tests.
- DevOps agent owns `docker-compose.yml`, root `.env.example`, Docker-related files, and operations documentation.
- Shared docs under `docs/` are owned by the lead agent. Sub-agents may suggest changes but should avoid editing them unless explicitly assigned.
