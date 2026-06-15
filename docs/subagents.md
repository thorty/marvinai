# Marvin Sub-Agent Briefs

This file defines the initial work packages for the three implementation agents. All agents must follow `docs/interfaces.md` and avoid changing another agent's owned files.

## Shared Rules

- You are not alone in the codebase. Do not revert changes made by other agents.
- Keep changes inside your ownership area.
- Follow `about.md` for product scope and `docs/interfaces.md` for contracts.
- Keep the MVP local-first and voice-first.
- Piper TTS is mandatory.
- Do not add Home Assistant, Todoist, calendar, Spotify, wake-word, or external device output in the MVP.
- Each component must include a README explaining setup, commands, architecture, and interface assumptions.

## Frontend Agent

Ownership:

- `web/`
- `web/README.md`

Goal:

- Build the Marvin webapp shell and API client around the contracts in `docs/interfaces.md`.

Implementation requirements:

- Use React with TypeScript. Prefer Vite unless the project has already standardized on another frontend stack.
- Implement the first viewport according to `pagedesign.png`.
- Include central voice orb states: idle, recording, processing, speaking, error.
- Implement UI panels for time, live audio, timer, and shopping list.
- Implement API client functions for `/api/text`, `/api/voice`, `/api/radio-presets`, `/api/timers`, `/api/shopping-list`, and `/api/settings`.
- Implement `MediaRecorder` based Push-to-Talk capture.
- Implement frontend action execution for `play_audio_stream`, `stop_audio_stream`, `set_timer`, `show_shopping_list`, and `show_message`.
- Play `reply_audio_url` for every successful assistant response when present.
- Provide mock/fallback UI states so the frontend can run before the backend is fully available.

README must include:

- Local dev command.
- Environment variable `VITE_API_BASE_URL`.
- UI state model.
- API/action contract summary.
- Browser microphone permission notes.

## Backend Agent

Ownership:

- `api/`
- `api/README.md`
- Backend tests inside `api/`

Goal:

- Build the FastAPI backend that implements the Marvin API and intent pipeline.

Implementation requirements:

- Use FastAPI, Pydantic v2, SQLite, and a small testable service structure.
- Implement `/health`, `/api/status`, `/api/text`, `/api/voice`, `/api/audio/{file_name}`.
- Implement timers, shopping list, radio presets, and settings endpoints from `docs/interfaces.md`.
- Implement service clients for STT, Piper TTS, and Ollama.
- Implement a rule-based intent router for MVP intents.
- Use Ollama only for `free_question` and optional motivational text.
- For `/api/text`, still call Piper so text mode preserves voice-first behavior.
- If STT/TTS/LLM services are unavailable, return useful degraded responses rather than crashing.
- Store generated audio under the configured `AUDIO_OUTPUT_DIR`.

README must include:

- Local dev command.
- Environment variables.
- API overview.
- Intent routing behavior.
- How to run tests.

## DevOps Agent

Ownership:

- `docker-compose.yml`
- Root `.env.example`
- Root `README.md` sections related to running the whole system
- Dockerfiles or container config not owned by another agent, coordinating with existing component structure

Goal:

- Make the complete MVP runnable locally with Docker Compose.

Implementation requirements:

- Provide services: `web`, `api`, `stt`, `tts`, `ollama`.
- Use Docker service names and ports from `docs/interfaces.md`.
- Mount persistent volumes for SQLite data and generated audio.
- Provide health checks where practical.
- Ensure frontend can call backend from the host browser.
- Ensure backend can call `stt`, `tts`, and `ollama` by service name.
- Do not require cloud secrets for MVP startup.

README/run documentation must include:

- Prerequisites.
- First-run command.
- Service URLs.
- How to view logs.
- How to reset local data.
- Known model/download expectations for STT, Piper, and Ollama.

