import os
import subprocess
import tempfile
from functools import lru_cache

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


@app.post("/transcribe")
async def transcribe(
    audio: UploadFile = File(...),
    language: str | None = Form(default=None),
) -> dict[str, object]:
    suffix = os.path.splitext(audio.filename or "")[1] or ".webm"
    audio_bytes = await audio.read()
    if len(audio_bytes) < MIN_AUDIO_BYTES:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "audio_too_short",
                "message": "Audio recording is too short for transcription.",
            },
        )

    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as temp_file:
        temp_file.write(audio_bytes)
        temp_path = temp_file.name

    normalized_path: str | None = None
    try:
        normalized_path = normalize_audio(temp_path)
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
        return {
            "text": text,
            "language": info.language,
            "language_probability": info.language_probability,
            "segments": segment_items,
        }
    finally:
        os.unlink(temp_path)
        if normalized_path:
            os.unlink(normalized_path)
