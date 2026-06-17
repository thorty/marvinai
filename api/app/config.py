from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    database_url: str = "sqlite:///./marvin.db"
    stt_base_url: str = "http://stt:8000"
    tts_base_url: str = "http://tts:8000"
    ollama_base_url: str = "http://ollama:11434"
    ollama_model: str = "qwen2.5:3b"
    default_language: str = "de"
    default_tts_voice: str = "de_DE-thorsten-low"
    audio_output_dir: str = "./audio"
    functiongemma_router_model_path: str = "../training/functiongemma/marvin-router-functiongemma-lora"
    cors_origins: tuple[str, ...] = ("http://localhost:5173", "http://localhost:3000")
    service_timeout_seconds: float = 30.0

    @classmethod
    def from_env(cls) -> "Settings":
        origins = os.getenv(
            "CORS_ORIGINS",
            os.getenv("CORS_ALLOWED_ORIGINS", "http://localhost:5173,http://localhost:3000"),
        )
        return cls(
            database_url=os.getenv("DATABASE_URL", cls.database_url),
            stt_base_url=os.getenv("STT_BASE_URL", cls.stt_base_url),
            tts_base_url=os.getenv("TTS_BASE_URL", cls.tts_base_url),
            ollama_base_url=os.getenv("OLLAMA_BASE_URL", cls.ollama_base_url),
            ollama_model=os.getenv("OLLAMA_MODEL", cls.ollama_model),
            default_language=os.getenv("DEFAULT_LANGUAGE", os.getenv("MARVIN_LANGUAGE", cls.default_language)),
            default_tts_voice=os.getenv("DEFAULT_TTS_VOICE", os.getenv("TTS_VOICE", cls.default_tts_voice)),
            audio_output_dir=os.getenv("AUDIO_OUTPUT_DIR", cls.audio_output_dir),
            functiongemma_router_model_path=os.getenv(
                "FUNCTIONGEMMA_ROUTER_MODEL_PATH",
                cls.functiongemma_router_model_path,
            ),
            cors_origins=tuple(origin.strip() for origin in origins.split(",") if origin.strip()),
            service_timeout_seconds=float(os.getenv("SERVICE_TIMEOUT_SECONDS", cls.service_timeout_seconds)),
        )

    @property
    def audio_dir(self) -> Path:
        return Path(self.audio_output_dir)


def sqlite_path(database_url: str) -> str:
    if database_url == "sqlite:///:memory:":
        return ":memory:"
    if database_url.startswith("sqlite:////"):
        return "/" + database_url.removeprefix("sqlite:////")
    if database_url.startswith("sqlite:///"):
        return database_url.removeprefix("sqlite:///")
    raise ValueError("Only sqlite:/// DATABASE_URL values are supported in the MVP.")
