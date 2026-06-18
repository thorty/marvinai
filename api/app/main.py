from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from .clients import OllamaClient, STTClient, STTTranscriptionError, TTSClient
from .config import Settings
from .model_router import FunctionGemmaRouter
from .orchestrator import AssistantService
from .repository import Repository
from .schemas import (
    AppSettings,
    AssistantError,
    AssistantResponse,
    HealthResponse,
    RadioPresetList,
    SettingsPatch,
    ShoppingItem,
    ShoppingItemCreate,
    ShoppingItemPatch,
    ShoppingList,
    StatusResponse,
    TextRequest,
    Timer,
    TimerCreate,
    TimerList,
    TimerPatch,
)

logger = logging.getLogger("uvicorn.error")


def create_app(settings: Settings | None = None) -> FastAPI:
    app_settings = settings or Settings.from_env()
    repo = Repository(app_settings)
    stt = STTClient(app_settings)
    tts = TTSClient(app_settings)
    llm = OllamaClient(app_settings)
    model_router = FunctionGemmaRouter(app_settings)
    assistant = AssistantService(repo, tts, llm, model_router)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        app_settings.audio_dir.mkdir(parents=True, exist_ok=True)
        repo.init()
        yield

    app = FastAPI(title="Marvin API", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(app_settings.cors_origins),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.state.settings = app_settings
    app.state.repo = repo
    app.state.stt = stt
    app.state.tts = tts
    app.state.llm = llm
    app.state.model_router = model_router
    app.state.assistant = assistant

    @app.get("/health", response_model=HealthResponse)
    async def health() -> HealthResponse:
        return HealthResponse(status="ok", service="marvin-api")

    @app.get("/api/status", response_model=StatusResponse)
    async def status() -> StatusResponse:
        return StatusResponse(stt=await stt.health(), tts=await tts.health(), llm=await llm.health())

    @app.post("/api/text", response_model=AssistantResponse)
    async def text(request: TextRequest) -> AssistantResponse:
        if not request.text.strip():
            raise_api_error("validation_error", "Text must not be empty.", 422)
        return await assistant.handle_text(request.text, request.session_id)

    @app.post("/api/voice", response_model=AssistantResponse)
    async def voice(
        audio: UploadFile = File(...),
        session_id: str = Form("local"),
        language: str = Form(app_settings.default_language),
    ) -> AssistantResponse:
        audio_bytes = await audio.read()
        try:
            transcript = await stt.transcribe(audio_bytes, audio.filename or "audio.webm", audio.content_type or "audio/webm", language)
            logger.info("voice_transcript session_id=%s language=%s transcript=%r", session_id, language, transcript)
        except STTTranscriptionError as error:
            logger.info("voice_stt_error session_id=%s code=%s message=%r", session_id, error.code, error.message)
            return await voice_error_response(
                assistant,
                session_id,
                code=error.code,
                message=error.message,
                reply_text="Ich konnte die Aufnahme nicht auswerten.",
            )
        except Exception as error:
            logger.info("voice_stt_error session_id=%s code=stt_unavailable message=%r", session_id, str(error))
            return await voice_error_response(
                assistant,
                session_id,
                code="stt_unavailable",
                message="STT service is unavailable; returning degraded response.",
                reply_text="Ich konnte die Aufnahme gerade nicht transkribieren.",
            )
        if not transcript:
            logger.info("voice_stt_error session_id=%s code=stt_empty_transcript message=%r", session_id, "STT returned an empty transcript.")
            return await voice_error_response(
                assistant,
                session_id,
                code="stt_empty_transcript",
                message="STT returned an empty transcript.",
                reply_text="Ich habe nichts verstanden.",
            )
        return await assistant.handle_text(transcript, session_id)

    @app.get("/api/audio/{file_name}")
    async def audio_file(file_name: str) -> FileResponse:
        path = (app_settings.audio_dir / file_name).resolve()
        audio_root = app_settings.audio_dir.resolve()
        if audio_root not in path.parents and path != audio_root:
            raise_api_error("not_found", "Audio file not found.", 404)
        if not path.exists() or not path.is_file():
            raise_api_error("not_found", "Audio file not found.", 404)
        return FileResponse(path, media_type="audio/wav")

    @app.get("/api/radio-presets", response_model=RadioPresetList)
    async def radio_presets() -> RadioPresetList:
        return RadioPresetList(items=repo.list_radio_presets())

    @app.get("/api/timers", response_model=TimerList)
    async def list_timers() -> TimerList:
        return TimerList(items=repo.list_timers())

    @app.post("/api/timers", response_model=Timer)
    async def create_timer(request: TimerCreate) -> Timer:
        return repo.create_timer(request.duration_seconds, request.label)

    @app.patch("/api/timers/{timer_id}", response_model=Timer)
    async def patch_timer(timer_id: str, request: TimerPatch) -> Timer:
        if request.status is None:
            raise_api_error("validation_error", "Timer status is required.", 422)
        timer = repo.update_timer(timer_id, request.status)
        if not timer:
            raise_api_error("not_found", "Timer not found.", 404)
        return timer

    @app.get("/api/shopping-list", response_model=ShoppingList)
    async def shopping_list() -> ShoppingList:
        return ShoppingList(items=repo.list_shopping_items())

    @app.post("/api/shopping-list/items", response_model=ShoppingItem)
    async def create_shopping_item(request: ShoppingItemCreate) -> ShoppingItem:
        if not request.text.strip():
            raise_api_error("validation_error", "Shopping item text must not be empty.", 422)
        return repo.create_shopping_item(request.text, request.quantity, request.unit)

    @app.patch("/api/shopping-list/items/{item_id}", response_model=ShoppingItem)
    async def patch_shopping_item(item_id: str, request: ShoppingItemPatch) -> ShoppingItem:
        if not request.model_fields_set:
            raise_api_error("validation_error", "At least one shopping list field is required.", 422)
        item = repo.update_shopping_item(
            item_id,
            done=request.done,
            text=request.text,
            quantity=request.quantity,
            unit=request.unit,
        )
        if not item:
            raise_api_error("not_found", "Shopping item not found.", 404)
        return item

    @app.get("/api/settings", response_model=AppSettings)
    async def get_settings() -> AppSettings:
        return repo.get_settings()

    @app.patch("/api/settings", response_model=AppSettings)
    async def patch_settings(request: SettingsPatch) -> AppSettings:
        return repo.update_settings(**request.model_dump())

    return app


def raise_api_error(code: str, message: str, status_code: int) -> None:
    raise HTTPException(status_code=status_code, detail={"code": code, "message": message})


async def voice_error_response(
    assistant: AssistantService,
    session_id: str,
    *,
    code: str,
    message: str,
    reply_text: str,
) -> AssistantResponse:
    audio_url, _ = await assistant._speak(reply_text)
    return AssistantResponse(
        session_id=session_id,
        transcript="",
        intent="unknown",
        reply_text=reply_text,
        reply_audio_url=audio_url,
        actions=[],
        error=AssistantError(code=code, message=message),
    )


app = create_app()
