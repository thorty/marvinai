import os
import subprocess
import tempfile
import urllib.request
from pathlib import Path

from starlette.background import BackgroundTask
from fastapi import FastAPI
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field


app = FastAPI(title="Marvin TTS")


class SpeakRequest(BaseModel):
    text: str = Field(min_length=1)
    voice: str | None = None
    speed: float | None = None


def voice_paths(voice: str | None = None) -> tuple[Path, Path]:
    voice_dir = Path(os.getenv("PIPER_VOICE_DIR", "/models"))
    voice_name = voice or os.getenv("PIPER_VOICE", "de_DE-thorsten-low")
    model_path = voice_dir / f"{voice_name}.onnx"
    config_path = voice_dir / f"{voice_name}.onnx.json"
    return model_path, config_path


def download_if_missing(path: Path, url_env: str) -> None:
    if path.exists():
        return
    url = os.getenv(url_env)
    if not url:
        raise RuntimeError(f"{path} is missing and {url_env} is not configured")
    path.parent.mkdir(parents=True, exist_ok=True)
    urllib.request.urlretrieve(url, path)


def ensure_voice(voice: str | None = None) -> Path:
    model_path, config_path = voice_paths(voice)
    download_if_missing(model_path, "PIPER_VOICE_URL")
    download_if_missing(config_path, "PIPER_VOICE_CONFIG_URL")
    return model_path


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "marvin-tts"}


@app.post("/speak")
def speak(request: SpeakRequest) -> FileResponse:
    model_path = ensure_voice(request.voice)
    with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as temp_file:
        output_path = temp_file.name

    command = [
        "piper",
        "--model",
        str(model_path),
        "--output_file",
        output_path,
    ]
    if request.speed:
        command.extend(["--length_scale", str(1 / request.speed)])

    subprocess.run(
        command,
        input=request.text,
        text=True,
        check=True,
    )

    return FileResponse(
        output_path,
        media_type="audio/wav",
        filename="reply.wav",
        background=BackgroundTask(os.unlink, output_path),
    )
