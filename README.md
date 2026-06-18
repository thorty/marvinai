# Marvin

Marvin is a local-first, voice-first assistant MVP. The root Docker Compose setup runs the full local stack: web UI, FastAPI backend, STT, Piper TTS, and Ollama.

## Architecture

```mermaid
flowchart LR
  user["User"] --> web["Web UI<br/>Vite + React"]

  web -->|typed command<br/>POST /api/text| api["FastAPI backend<br/>AssistantService"]
  web -->|voice recording<br/>POST /api/voice| api
  web <-->|radio stream playback<br/>UI actions| radio["Internet radio streams"]
  web -->|GET /api/audio/*.wav| api

  api -->|audio bytes| stt["STT service<br/>faster-whisper + ffmpeg"]
  stt -->|transcript| api
  stt -.->|raw WebM, normalized WAV,<br/>transcript JSON| debug["debug/stt/"]

  api --> router["Intent routing"]
  router --> lora["FunctionGemma LoRA<br/>primary router"]
  lora -->|local intent| exec["Intent execution"]
  lora -->|forward_to_llm, invalid,<br/>or unavailable| rules["Deterministic rules<br/>fallback router"]
  rules --> exec
  rules -->|free question| ollama["Ollama<br/>local LLM"]
  ollama --> api

  exec --> db["SQLite<br/>timers, shopping list,<br/>radio presets, settings"]
  exec --> tts["Piper TTS"]
  tts -->|generated WAV| audio["marvin-audio volume"]
  audio --> api

  api -->|AssistantResponse<br/>reply_text, audio URL, actions| web
  db --> api
```

Runtime flow:

- Voice input is explicit click-to-record/click-to-stop in the browser. There is no always-on microphone or LiveKit session in the current stack.
- `/api/voice` transcribes audio first. STT failures return `intent="unknown"` directly and are not routed through FunctionGemma, rules, or Ollama.
- FunctionGemma LoRA is the first intent router when available. If it returns `forward_to_llm`, fails, or emits invalid output, deterministic rules get a rescue pass.
- Local intents update SQLite and return frontend actions such as `set_timer`, `play_audio_stream`, or `show_shopping_list`.
- Piper TTS generates a WAV file served by the API through `/api/audio/{file_name}`.

## Prerequisites

- Docker Desktop or Docker Engine with Docker Compose v2.
- At least 8 GB RAM available to Docker. More helps with Whisper and Ollama.
- Internet access on first run to download container images and local model files.
- No cloud secrets are required for the MVP.

## First Run

Copy the example environment if you want to customize ports or models:

```sh
cp .env.example .env
```

Start the full stack:

```sh
docker compose up --build
```

The first run can take a while because Docker pulls base images and the local model services download model files into named volumes.

After Ollama is running, pull the configured LLM model once:

```sh
docker compose exec ollama ollama pull qwen2.5:3b
```

If you changed `OLLAMA_MODEL` in `.env`, pull that model instead.

## Production LAN Setup With Nginx

The default compose file stays optimized for local development on `localhost`. For the server, use the separate production compose file and put your existing host-level Nginx in front of it:

```sh
cp .env.prod.example .env.prod
docker compose --env-file .env.prod -f docker-compose.prod.yml up -d --build
```

Open the app at the HTTPS hostname configured in `.env.prod`, for example `https://marvin.local`. Make sure that hostname resolves to your server, for example `192.168.178.130`, through your router, local DNS, or the server hostname. Do not open the app by phone through `localhost`; on the phone that points back to the phone itself.

The production compose file publishes only Web and API on host loopback:

- Web: `127.0.0.1:15173`
- API: `127.0.0.1:18080`
- STT, TTS, and Ollama: Docker-internal only

Use [docs/nginx-marvin.local.conf.example](docs/nginx-marvin.local.conf.example) as the Nginx starting point. It proxies `/` to the Web container and `/api/*` to the API, while allowing only your LAN CIDR.

For Android microphone access, the hostname must be a trusted HTTPS origin. The least-friction option is a real subdomain covered by your existing certificate, resolved only inside your LAN. If you use `marvin.local` with a local/self-signed certificate, Android must trust that certificate or CA manually.

## Integration Checks

Before merging the combined frontend, backend, and DevOps workstreams, run through `docs/integration-checklist.md`.

Static contract checks:

- Keep `docs/interfaces.md` and `docs/openapi.yaml` aligned.
- Keep Docker service names aligned with backend environment defaults: `web`, `api`, `stt`, `tts`, and `ollama`.

Component smoke checks:

```sh
cd api
pytest
```

```sh
cd web
npm install
npm run dev
```

Compose smoke check:

```sh
docker compose up --build
```
parial build:

```sh
docker compose up --build api
```

Required compose behavior:

- The host browser can open the web app.
- The web app can call the backend through `VITE_API_BASE_URL`.
- The backend container can resolve `stt`, `tts`, and `ollama`.
- SQLite data survives container restarts.
- Generated TTS audio remains available long enough for the browser to play it.

End-to-end scenarios to verify in the browser:

- Text fallback: type `spiel swr3` and expect transcript, reply, SWR3 radio action, and Piper audio when TTS is available.
- Voice timer: say `stell einen timer auf 10 minuten` and expect transcript, timer countdown, and spoken confirmation.
- Shopping list: add `milch und eier`, then ask what is on the list and expect Marvin to show and speak it.

## Service URLs

- Web app: http://localhost:5173
- Backend API: http://localhost:18080
- Backend health: http://localhost:18080/health
- Backend dependency status: http://localhost:18080/api/status
- STT debug endpoint: http://localhost:8001/health
- TTS debug endpoint: http://localhost:8002/health
- Ollama API: http://localhost:11434

The host browser calls the backend through `VITE_API_BASE_URL=http://localhost:18080`. Inside Docker, the backend calls dependencies by service name:

- `http://stt:8000`
- `http://tts:8000`
- `http://ollama:11434`

The public web-to-backend API contract is documented for humans in `docs/interfaces.md` and for tooling in `docs/openapi.yaml`.

For production/LAN mode use the HTTPS hostname from `.env.prod`; API calls go through the same origin under `/api`.

## Logs

Follow all services:

```sh
docker compose logs -f
```

Follow one service:

```sh
docker compose logs -f api
docker compose logs -f web
docker compose logs -f stt
docker compose logs -f tts
docker compose logs -f ollama
```

## STT Debug Audio

The STT service stores each transcription request under `debug/stt/` by default:

- `*_raw.webm`: browser upload before ffmpeg normalization
- `*_normalized.wav`: 16 kHz mono audio passed to Whisper
- `*_transcript.json`: Whisper model, language, transcript, and segments

This is useful for comparing what was spoken with what Whisper actually received:

```sh
open debug/stt
```

Try Whisper model variants without editing Compose:

```sh
WHISPER_MODEL=medium WHISPER_COMPUTE_TYPE=int8 docker compose up --build stt
WHISPER_MODEL=large-v3-turbo WHISPER_COMPUTE_TYPE=int8 docker compose up --build stt
```

Command-oriented STT defaults can also be tuned without editing Compose:

```sh
WHISPER_MODEL=small
WHISPER_BEAM_SIZE=1
WHISPER_VAD_FILTER=true
WHISPER_EMPTY_RETRY_WITHOUT_VAD=true
WHISPER_EMPTY_RETRY_MIN_SECONDS=0.8
WHISPER_CONDITION_ON_PREVIOUS_TEXT=false
WHISPER_INITIAL_PROMPT="Marvin, Timer, Einkaufsliste, SWR3, Deutschlandfunk Nova"
```

## Local Data

Compose persists data in named volumes:

- `marvin-sqlite`: SQLite database files under `/data`.
- `marvin-audio`: generated TTS audio under `/audio`.
- `stt-cache`: faster-whisper model cache.
- `piper-voices`: Piper voice model files.
- `ollama-models`: Ollama models.

Reset only Marvin application data and generated audio:

```sh
docker compose down
docker volume rm marvin_marvin-sqlite marvin_marvin-audio
```

Reset all local model caches too:

```sh
docker compose down -v
```

## Model and Download Expectations

- STT uses `WHISPER_MODEL=small` with faster-whisper on CPU by default. The first transcription may download the model and can be slow.
- TTS uses Piper voice `de_DE-thorsten-low` by default. The TTS container downloads the `.onnx` model and config into the `piper-voices` volume on first startup.
- Ollama starts empty. Pull `qwen2.5:3b` with `docker compose exec ollama ollama pull qwen2.5:3b` before using free-question LLM fallback.

## Component Assumptions

The root compose file expects these component entrypoints:

- `web/` is a Vite app with `package.json` and a `dev` script that can run on host `0.0.0.0:5173`.
- `api/` is a Python/FastAPI app exposing `app.main:app` on port `8000`.
- The backend reads `STT_BASE_URL`, `TTS_BASE_URL`, `OLLAMA_BASE_URL`, `MARVIN_DB_PATH` or `DATABASE_URL`, and `AUDIO_OUTPUT_DIR`.
- The backend serves generated audio from `/api/audio/{file_name}` using files written under `AUDIO_OUTPUT_DIR`.

Those assumptions keep root orchestration stable while the web and API component owners fill in their implementation directories.
