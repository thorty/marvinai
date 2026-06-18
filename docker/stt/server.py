import json
import logging
import os
import shutil
import subprocess
import tempfile
import time
import uuid
import wave
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from faster_whisper import WhisperModel


app = FastAPI(title="Marvin STT")
logger = logging.getLogger("uvicorn.error")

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
        logger.info("stt_ffmpeg_error returncode=%s stderr=%r", result.returncode, result.stderr.strip())
        try:
            os.unlink(output_path)
        except FileNotFoundError:
            pass
        raise HTTPException(
            status_code=422,
            detail={
                "code": "invalid_audio",
                "message": "Audio could not be decoded. Record a little longer and try again.",
                "ffmpeg_error": result.stderr.strip(),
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


def env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def env_int(name: str, default: int) -> int:
    value = os.getenv(name)
    if value is None:
        return default
    try:
        return int(value)
    except ValueError:
        return default


def env_float(name: str, default: float) -> float:
    value = os.getenv(name)
    if value is None:
        return default
    try:
        return float(value)
    except ValueError:
        return default


def wav_duration_seconds(path: str) -> float | None:
    try:
        with wave.open(path, "rb") as wav:
            frames = wav.getnframes()
            rate = wav.getframerate()
            return frames / rate if rate else None
    except (OSError, wave.Error):
        return None


def run_transcription(
    normalized_path: str,
    *,
    requested_language: str,
    vad_filter: bool,
    beam_size: int,
    condition_on_previous_text: bool,
    initial_prompt: str | None,
) -> tuple[str, object, list[dict[str, float | str]]]:
    segments, info = get_model().transcribe(
        normalized_path,
        language=requested_language,
        vad_filter=vad_filter,
        beam_size=beam_size,
        condition_on_previous_text=condition_on_previous_text,
        initial_prompt=initial_prompt,
    )
    segment_items = [
        {"start": segment.start, "end": segment.end, "text": segment.text}
        for segment in segments
    ]
    text = " ".join(segment["text"].strip() for segment in segment_items).strip()
    return text, info, segment_items


@app.post("/transcribe")
async def transcribe(
    audio: UploadFile = File(...),
    language: str | None = Form(default=None),
) -> dict[str, object]:
    started_at = time.perf_counter()
    suffix = safe_suffix(audio.filename)
    audio_bytes = await audio.read()
    audio_byte_count = len(audio_bytes)
    requested_language = language or os.getenv("DEFAULT_LANGUAGE", "de")
    logger.info(
        "stt_transcribe_start file_name=%r content_type=%r bytes=%s language=%s",
        audio.filename,
        audio.content_type,
        audio_byte_count,
        requested_language,
    )
    if len(audio_bytes) < MIN_AUDIO_BYTES:
        logger.info(
            "stt_transcribe_error code=audio_too_short bytes=%s elapsed_seconds=%.3f",
            audio_byte_count,
            time.perf_counter() - started_at,
        )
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
        normalized_bytes = os.path.getsize(normalized_path)
        normalized_duration = wav_duration_seconds(normalized_path)
        if debug_dir:
            copy_debug_file(normalized_path, debug_dir / f"{stem}_normalized.wav")
        beam_size = env_int("WHISPER_BEAM_SIZE", 1)
        vad_filter = env_bool("WHISPER_VAD_FILTER", True)
        condition_on_previous_text = env_bool("WHISPER_CONDITION_ON_PREVIOUS_TEXT", False)
        initial_prompt = os.getenv("WHISPER_INITIAL_PROMPT") or None
        empty_retry_without_vad = env_bool("WHISPER_EMPTY_RETRY_WITHOUT_VAD", True)
        empty_retry_min_seconds = env_float("WHISPER_EMPTY_RETRY_MIN_SECONDS", 0.8)
        text, info, segment_items = run_transcription(
            normalized_path,
            vad_filter=vad_filter,
            requested_language=requested_language,
            beam_size=beam_size,
            condition_on_previous_text=condition_on_previous_text,
            initial_prompt=initial_prompt,
        )
        retried_without_vad = False
        retry_seconds: float | None = None
        retry_text: str | None = None
        retry_segment_items: list[dict[str, float | str]] | None = None
        if (
            not text
            and vad_filter
            and empty_retry_without_vad
            and (normalized_duration is None or normalized_duration >= empty_retry_min_seconds)
        ):
            retry_started_at = time.perf_counter()
            logger.info(
                "stt_transcribe_retry_without_vad reason=empty_after_vad audio_seconds=%s",
                normalized_duration,
            )
            retry_text, retry_info, retry_segment_items = run_transcription(
                normalized_path,
                vad_filter=False,
                requested_language=requested_language,
                beam_size=beam_size,
                condition_on_previous_text=condition_on_previous_text,
                initial_prompt=initial_prompt,
            )
            retry_seconds = time.perf_counter() - retry_started_at
            if retry_text:
                text = retry_text
                info = retry_info
                segment_items = retry_segment_items
                retried_without_vad = True
        elapsed_seconds = time.perf_counter() - started_at
        result = {
            "text": text,
            "language": info.language,
            "language_probability": info.language_probability,
            "segments": segment_items,
        }
        logger.info(
            "stt_transcribe_done text=%r language=%s probability=%.4f bytes=%s normalized_bytes=%s audio_seconds=%s vad_filter=%s retried_without_vad=%s elapsed_seconds=%.3f",
            text,
            info.language,
            info.language_probability,
            audio_byte_count,
            normalized_bytes,
            normalized_duration,
            vad_filter,
            retried_without_vad,
            elapsed_seconds,
        )
        if debug_dir:
            write_debug_json(
                debug_dir / f"{stem}_transcript.json",
                {
                    "file_name": audio.filename,
                    "content_type": audio.content_type,
                    "requested_language": language,
                    "input_bytes": audio_byte_count,
                    "normalized_bytes": normalized_bytes,
                    "audio_duration_seconds": normalized_duration,
                    "transcription_seconds": elapsed_seconds,
                    "model": os.getenv("WHISPER_MODEL", "small"),
                    "device": os.getenv("WHISPER_DEVICE", "cpu"),
                    "compute_type": os.getenv("WHISPER_COMPUTE_TYPE", "int8"),
                    "beam_size": beam_size,
                    "vad_filter": vad_filter,
                    "condition_on_previous_text": condition_on_previous_text,
                    "initial_prompt": initial_prompt,
                    "empty_retry_without_vad": empty_retry_without_vad,
                    "empty_retry_min_seconds": empty_retry_min_seconds,
                    "retried_without_vad": retried_without_vad,
                    "retry_seconds": retry_seconds,
                    "retry_text": retry_text,
                    "retry_segments": retry_segment_items,
                    **result,
                },
            )
        return result
    except HTTPException as error:
        logger.info(
            "stt_transcribe_error code=%s bytes=%s elapsed_seconds=%.3f",
            error.detail.get("code") if isinstance(error.detail, dict) else "invalid_audio",
            audio_byte_count,
            time.perf_counter() - started_at,
        )
        if debug_dir:
            write_debug_json(
                debug_dir / f"{stem}_error.json",
                {
                    "file_name": audio.filename,
                    "content_type": audio.content_type,
                    "requested_language": language,
                    "input_bytes": audio_byte_count,
                    "transcription_seconds": time.perf_counter() - started_at,
                    "error": error.detail,
                },
            )
        raise
    finally:
        os.unlink(temp_path)
        if normalized_path:
            os.unlink(normalized_path)
