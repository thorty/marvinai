# Marvin Integration Checklist

Use this checklist when the frontend, backend, and DevOps workstreams are ready to merge.

## 1. Static Contract Checks

- `docs/interfaces.md` and `docs/openapi.yaml` describe the same public endpoints.
- Frontend API types match `AssistantResponse`, `FrontendAction`, `Timer`, `ShoppingListItem`, `RadioPreset`, and `Settings`.
- Backend response models match `docs/openapi.yaml`.
- Docker service names match backend environment defaults:
  - `stt`
  - `tts`
  - `ollama`
  - `api`
  - `web`

## 2. Backend Smoke Checks

Expected commands:

```sh
cd api
pytest
```

Required behavior:

- `GET /health` returns `{ "status": "ok", "service": "marvin-api" }`.
- `POST /api/text` with `spiel swr3` returns intent `play_radio`.
- `POST /api/text` with `stell einen timer auf 10 minuten` returns intent `set_timer` and a `set_timer` action.
- `POST /api/text` with `fuege milch zur einkaufsliste hinzu` returns intent `shopping_list_add`.
- If Piper is unavailable, `/api/text` still returns a useful `reply_text` with `reply_audio_url: null`.

## 3. Frontend Smoke Checks

Expected commands:

```sh
cd web
npm install
npm run dev
```

Required behavior:

- First viewport visually follows `pagedesign.png`.
- Voice orb changes state for idle, recording, processing, speaking, and error.
- Typed command fallback can call `/api/text`.
- Push-to-Talk can call `/api/voice` when microphone permission is granted.
- `play_audio_stream` starts the browser radio player.
- `stop_audio_stream` stops the browser radio player.
- `set_timer` displays a visible countdown.
- `show_shopping_list` refreshes or highlights the list panel.
- `reply_audio_url` is played when present.

## 4. Compose Smoke Checks

Expected commands:

```sh
docker compose up --build
```

Required behavior:

- Host browser can open the web app.
- Host browser can reach the backend through the configured frontend API base URL.
- Backend container can resolve `stt`, `tts`, and `ollama` service names.
- SQLite data persists across container restarts.
- Generated TTS audio persists or remains available long enough for the frontend to play it.

## 5. End-to-End Acceptance Scenarios

### Scenario A: Text fallback

1. Open the web app.
2. Type `spiel swr3`.
3. Expect visible transcript/reply.
4. Expect radio panel to show SWR3.
5. Expect Piper audio reply when TTS service is available.

### Scenario B: Voice timer

1. Press the voice orb.
2. Say `stell einen timer auf 10 minuten`.
3. Expect transcript to appear.
4. Expect timer panel to show a 10 minute countdown.
5. Expect spoken confirmation.

### Scenario C: Shopping list

1. Say or type `fuege milch und eier zur einkaufsliste hinzu`.
2. Expect list panel to include Milch and Eier.
3. Say or type `was steht auf der einkaufsliste`.
4. Expect Marvin to show and speak the list.

