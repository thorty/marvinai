# Marvin API

FastAPI backend MVP for Marvin. It owns the public API consumed by the web app, local SQLite persistence, intent routing, and local service clients for STT, Piper TTS, and Ollama.

## Local Development

```bash
cd api
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Install dependencies with your preferred Python workflow from `pyproject.toml`, for example:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[test]"
```

## Environment Variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite:///./marvin.db` | SQLite database location. |
| `STT_BASE_URL` | `http://stt:8000` | Whisper/faster-whisper service base URL. |
| `TTS_BASE_URL` | `http://tts:8000` | Piper service base URL. |
| `OLLAMA_BASE_URL` | `http://ollama:11434` | Ollama service base URL. |
| `OLLAMA_MODEL` | `qwen2.5:3b` | Default model for free questions and optional motivation. |
| `FUNCTIONGEMMA_ROUTER_MODEL_PATH` | `../training/functiongemma/marvin-router-functiongemma-lora` | Local PEFT LoRA adapter path for the primary FunctionGemma intent router. |
| `DEFAULT_LANGUAGE` | `de` | Default STT and assistant language. |
| `DEFAULT_TTS_VOICE` | `de_DE-thorsten-low` | Default Piper voice. |
| `AUDIO_OUTPUT_DIR` | `./audio` | Directory for generated TTS files exposed through `/api/audio/{file_name}`. |
| `CORS_ORIGINS` | `http://localhost:5173,http://localhost:3000` | Allowed frontend origins. |
| `SERVICE_TIMEOUT_SECONDS` | `30.0` | Timeout for local STT/TTS/LLM calls. First local model calls can be slow while models warm up. |

Docker Compose may also provide compatible aliases: `MARVIN_LANGUAGE`, `TTS_VOICE`, and `CORS_ALLOWED_ORIGINS`.

## API Overview

- `GET /health` returns basic backend health.
- `GET /api/status` checks STT, TTS, and Ollama availability.
- `POST /api/text` runs typed text through the same assistant pipeline as voice and still calls Piper TTS.
- `POST /api/voice` accepts multipart `audio`, calls STT, then runs the transcript through the assistant pipeline.
- `GET /api/audio/{file_name}` serves generated audio from `AUDIO_OUTPUT_DIR`.
- `GET /api/radio-presets` lists local radio presets.
- `GET /api/timers`, `POST /api/timers`, `PATCH /api/timers/{timer_id}` manage local timers.
- `GET /api/shopping-list`, `POST /api/shopping-list/items`, `PATCH /api/shopping-list/items/{item_id}` manage the local shopping list.
- `GET /api/settings`, `PATCH /api/settings` manage default radio, TTS voice, model, and language.

All assistant responses use the shared `AssistantResponse` envelope with `reply_text`, optional `reply_audio_url`, frontend `actions`, and a degraded-state `error` when a dependency is unavailable.

## Intent Behavior

The intent router uses the local FunctionGemma LoRA adapter first when available. If that model returns `forward_to_llm`, cannot be loaded, or emits an invalid function call, Marvin falls back to the deterministic router before deciding whether to answer with Ollama.

- `play_radio`: phrases like "spiel SWR3" or "spiele Deutschlandfunk Nova"; returns `play_audio_stream`.
- `stop_radio`: phrases like "stoppe das Radio"; returns `stop_audio_stream`.
- `set_timer`: phrases containing `Timer` and a duration like `10 Minuten`, `30 Sekunden`, or `1 Stunde`; creates a SQLite timer and returns `set_timer`.
- `list_timers`: phrases like "welche Timer laufen"; reads running timers.
- `shopping_list_add`: phrases like "Fuege Milch und Eier zur Einkaufsliste hinzu"; creates local items and returns `show_shopping_list`.
- `shopping_list_read`: phrases like "Was steht auf der Einkaufsliste"; reads open items.
- `shopping_list_done`: phrases like "Markiere Milch als erledigt"; marks a matching open item done.
- `start_my_day`: phrases like "Guten Morgen Marvin" or "starte meinen Tag"; returns a greeting and starts the default radio preset.
- `free_question`: free-form questions and motivational requests; calls Ollama.
- `unknown`: empty or very unclear commands; returns a useful message.

If STT, Piper, or Ollama are unavailable, the API returns a text response and an `error` field instead of crashing. Piper failures set `reply_audio_url` to `null`.
If the FunctionGemma router is unavailable, the deterministic router handles requests as before.

## Tests

```bash
cd api
pytest
```

The tests use a temporary SQLite database and fake TTS/LLM clients so they do not require local STT, Piper, or Ollama containers.

## Integration Checklist Alignment

Backend smoke checks from `docs/integration-checklist.md`:

```bash
cd api
pytest
```

Covered scenarios:

- `GET /health` returns `{ "status": "ok", "service": "marvin-api" }`.
- `POST /api/text` with `spiel swr3` returns intent `play_radio`.
- `POST /api/text` with `stell einen timer auf 10 minuten` returns intent `set_timer` and a `set_timer` action.
- `POST /api/text` with `fuege milch zur einkaufsliste hinzu` returns intent `shopping_list_add`.
- When Piper is unavailable, `/api/text` still returns `reply_text`, `reply_audio_url: null`, and a structured `error`.

The response models are kept compatible with `docs/openapi.yaml`; where `docs/interfaces.md` uses the word `expired` for completed timers, the public API returns the OpenAPI status value `finished`.
