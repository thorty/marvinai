from __future__ import annotations

import uuid
from pathlib import Path

import httpx

from .config import Settings


class STTTranscriptionError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class STTClient:
    def __init__(self, settings: Settings):
        self.base_url = settings.stt_base_url.rstrip("/")
        self.timeout = settings.service_timeout_seconds

    async def health(self) -> str:
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.get(f"{self.base_url}/health")
            return "ok" if response.status_code < 500 else "degraded"
        except httpx.HTTPError:
            return "unavailable"

    async def transcribe(self, audio_bytes: bytes, file_name: str, content_type: str, language: str) -> str:
        files = {"audio": (file_name, audio_bytes, content_type or "audio/webm")}
        data = {"language": language}
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(f"{self.base_url}/transcribe", files=files, data=data)
            if response.status_code == 422:
                payload = response.json()
                detail = payload.get("detail") if isinstance(payload, dict) else {}
                code = detail.get("code", "invalid_audio") if isinstance(detail, dict) else "invalid_audio"
                message = detail.get("message", "Audio could not be transcribed.") if isinstance(detail, dict) else "Audio could not be transcribed."
                raise STTTranscriptionError(str(code), str(message))
            response.raise_for_status()
        payload = response.json()
        return str(payload.get("text", "")).strip()


class TTSClient:
    def __init__(self, settings: Settings):
        self.base_url = settings.tts_base_url.rstrip("/")
        self.timeout = settings.service_timeout_seconds
        self.audio_dir = settings.audio_dir

    async def health(self) -> str:
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.get(f"{self.base_url}/health")
            return "ok" if response.status_code < 500 else "degraded"
        except httpx.HTTPError:
            return "unavailable"

    async def speak(self, text: str, voice: str) -> str | None:
        self.audio_dir.mkdir(parents=True, exist_ok=True)
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(f"{self.base_url}/speak", json={"text": text, "voice": voice})
            response.raise_for_status()
        content_type = response.headers.get("content-type", "")
        if "application/json" in content_type:
            payload = response.json()
            audio_url = payload.get("audio_url")
            return str(audio_url) if audio_url else None

        suffix = ".wav" if "wav" in content_type or not content_type else ".audio"
        file_name = f"{uuid.uuid4().hex}{suffix}"
        output_path = self.audio_dir / file_name
        output_path.write_bytes(response.content)
        return f"/api/audio/{file_name}"


class OllamaClient:
    def __init__(self, settings: Settings):
        self.base_url = settings.ollama_base_url.rstrip("/")
        self.timeout = settings.service_timeout_seconds

    async def health(self) -> str:
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.get(f"{self.base_url}/api/tags")
            return "ok" if response.status_code < 500 else "degraded"
        except httpx.HTTPError:
            return "unavailable"

    async def chat(self, prompt: str, model: str, language: str = "de") -> str:
        messages = [
            {
                "role": "system",
                "content": (
                    "Du bist Marvin, ein lokaler Voice-Assistent. "
                    "Antworte knapp, nuetzlich und auf Deutsch."
                    if language == "de"
                    else "You are Marvin, a local voice assistant. Answer briefly and helpfully."
                ),
            },
            {"role": "user", "content": prompt},
        ]
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(f"{self.base_url}/api/chat", json={"model": model, "messages": messages, "stream": False})
            response.raise_for_status()
        payload = response.json()
        message = payload.get("message") or {}
        return str(message.get("content", "")).strip()
