import json
import os
import shutil
import subprocess
import tempfile
import uuid
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from faster_whisper import WhisperModel


app = FastAPI(title="Marvin STT")

MIN_AUDIO_BYTES = 1024


@lru_cache(maxsize=1)
def get_model() -> WhisperModel:
    return WhisperModel(
        os.getenv("WHISPER_MODEL", "small"),
        device=os.getenv("WHISPER_DEVICE", "cpu"),
        compute_type=os.getenv("WHISPER_COMPUTE_TYPE", "int8"),
    )


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "marvin-stt"}


def normalize_audio(input_path: str) -> str:
    output_file = tempfile.NamedTemporaryFile(delete=False, suffix=".wav")
    output_path = output_file.name
    output_file.close()

    command = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        input_path,
        "-ac",
        "1",
        "-ar",
        "16000",
        "-f",
        "wav",
        output_path,
    ]
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        try:
            os.unlink(output_path)
        except FileNotFoundError:
            pass
        raise HTTPException(
            status_code=422,
            detail={
                "code": "invalid_audio",
                "message": "Audio could not be decoded. Record a little longer and try again.",
            },
        )
    return output_path


def debug_audio_dir() -> Path | None:
    raw_path = os.getenv("STT_DEBUG_AUDIO_DIR")
    if not raw_path:
        return None
    path = Path(raw_path)
    path.mkdir(parents=True, exist_ok=True)
    return path


def safe_suffix(file_name: str | None) -> str:
    suffix = os.path.splitext(file_name or "")[1].lower()
    if suffix and len(suffix) <= 10 and suffix.replace(".", "").isalnum():
        return suffix
    return ".webm"


def debug_stem() -> str:
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    return f"{timestamp}_{uuid.uuid4().hex[:8]}"


def copy_debug_file(source: str, destination: Path) -> None:
    try:
        shutil.copyfile(source, destination)
    except OSError:
        pass


def write_debug_json(path: Path, payload: dict[str, object]) -> None:
    try:
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except OSError:
        pass


@app.post("/transcribe")
async def transcribe(
    audio: UploadFile = File(...),
    language: str | None = Form(default=None),
) -> dict[str, object]:
    suffix = safe_suffix(audio.filename)
    audio_bytes = await audio.read()
    if len(audio_bytes) < MIN_AUDIO_BYTES:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "audio_too_short",
                "message": "Audio recording is too short for transcription.",
            },
        )

    debug_dir = debug_audio_dir()
    stem = debug_stem() if debug_dir else ""

    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as temp_file:
        temp_file.write(audio_bytes)
        temp_path = temp_file.name

    if debug_dir:
        raw_debug_path = debug_dir / f"{stem}_raw{suffix}"
        try:
            raw_debug_path.write_bytes(audio_bytes)
        except OSError:
            pass

    normalized_path: str | None = None
    try:
        normalized_path = normalize_audio(temp_path)
        if debug_dir:
            copy_debug_file(normalized_path, debug_dir / f"{stem}_normalized.wav")
        segments, info = get_model().transcribe(
            normalized_path,
            language=language or os.getenv("DEFAULT_LANGUAGE", "de"),
            vad_filter=True,
        )
        segment_items = [
            {"start": segment.start, "end": segment.end, "text": segment.text}
            for segment in segments
        ]
        text = " ".join(segment["text"].strip() for segment in segment_items).strip()
        result = {
            "text": text,
            "language": info.language,
            "language_probability": info.language_probability,
            "segments": segment_items,
        }
        if debug_dir:
            write_debug_json(
                debug_dir / f"{stem}_transcript.json",
                {
                    "file_name": audio.filename,
                    "content_type": audio.content_type,
                    "requested_language": language,
                    "model": os.getenv("WHISPER_MODEL", "small"),
                    "device": os.getenv("WHISPER_DEVICE", "cpu"),
                    "compute_type": os.getenv("WHISPER_COMPUTE_TYPE", "int8"),
                    **result,
                },
            )
        return result
    finally:
        os.unlink(temp_path)
        if normalized_path:
            os.unlink(normalized_path)
