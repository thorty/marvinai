# Marvin Web

Voice-first React shell for the Marvin MVP. The app is intentionally frontend-only except for calls to the public backend contract in `docs/interfaces.md` and `docs/openapi.yaml`.

## Local Development

```bash
cd web
npm install
npm run dev
```

Open `http://localhost:5173`.

Build check:

```bash
npm run build
```

## Environment

```text
VITE_API_BASE_URL=http://localhost:18080
```

If the backend is not running, Marvin switches to mock mode: the shell remains usable, panels show sample state, typed and voice requests report a graceful unavailable message, and local timer buttons still update the visible timer panel.

For the production LAN overlay, the frontend uses a relative API base:

```text
VITE_API_BASE_URL=/api
```

This must be served through HTTPS, for example `https://marvin.local`, so Android browsers allow microphone capture.

## UI State Model

The central voice orb uses five states:

- `idle`: calm orb, bottom status `VOICE - READY`.
- `recording`: MediaRecorder is capturing audio while the user holds the orb.
- `processing`: audio or typed text was sent to Marvin and the UI is waiting.
- `speaking`: `reply_audio_url` is playing through a browser audio element.
- `error`: concise visible error, then the orb returns to idle.

Visible app state is limited to browser UI state: active radio label/playback, visible timers, shopping list, assistant transcript/reply, and short diagnostic messages. Durable domain state belongs to the backend.

## API Contract Summary

The client reads `VITE_API_BASE_URL` and calls:

- `GET /health`
- `GET /api/status`
- `POST /api/text`
- `POST /api/voice`
- `GET /api/radio-presets`
- `GET /api/timers`
- `POST /api/timers`
- `PATCH /api/timers/{timer_id}`
- `GET /api/shopping-list`
- `POST /api/shopping-list/items`
- `PATCH /api/shopping-list/items/{item_id}`
- `GET /api/settings`
- `PATCH /api/settings`

Assistant responses must contain `session_id`, `transcript`, `intent`, `reply_text`, and an `actions` array. They may contain `reply_audio_url` and an `error` object shaped as `{ code, message }`. Relative audio URLs are resolved against `VITE_API_BASE_URL`.

Implemented frontend actions:

- `play_audio_stream`: stops any existing stream, loads the new URL, and attempts browser playback.
- `stop_audio_stream`: pauses the radio player and preserves the last label.
- `set_timer`: adds or refreshes a visible countdown from `ends_at`.
- `show_shopping_list`: refreshes and highlights the list panel.
- `show_message`: displays a short info, warning, or error message.

For the integration scenarios in `docs/integration-checklist.md`, the frontend also refreshes the list panel after `shopping_list_add`, `shopping_list_read`, or `shopping_list_done` intents. This keeps the visible list current even when the backend returns no separate `show_shopping_list` action.

Timer status values follow `docs/openapi.yaml`: `running`, `finished`, and `cancelled`.

## Microphone Notes

Push-to-talk uses `navigator.mediaDevices.getUserMedia` and `MediaRecorder` with browser-supported audio containers. Browsers only allow microphone access on secure origins, which includes `localhost` and trusted HTTPS origins. The first press asks for microphone permission; denying permission leaves the app in a visible error state and typed commands remain available. If the app is opened through plain LAN HTTP on Android, Marvin shows an HTTPS warning instead of trying to record.

Some browsers also block autoplay for reply audio or radio streams until the user interacts with the page. The orb press usually satisfies this requirement; if radio playback is blocked, the Live Audio panel keeps the selected station and asks for a click.

## Frontend Smoke Checks

Expected checks before merging with the other workstreams:

```bash
cd web
npm install
npm run dev
```

Then verify:

- The first viewport follows `pagedesign.png`.
- The orb visibly changes for idle, recording, processing, speaking, and error.
- Typed fallback sends `/api/text`.
- Push-to-talk sends `/api/voice` after microphone permission is granted.
- Returned `play_audio_stream`, `stop_audio_stream`, `set_timer`, `show_shopping_list`, and `show_message` actions update the browser UI.
- `reply_audio_url` plays when Piper returns one.
