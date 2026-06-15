from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


Intent = Literal[
    "play_radio",
    "stop_radio",
    "stop_timer",
    "set_timer",
    "list_timers",
    "shopping_list_add",
    "shopping_list_read",
    "shopping_list_done",
    "start_my_day",
    "free_question",
    "unknown",
]


class Action(BaseModel):
    type: str
    label: str | None = None
    url: str | None = None
    timer_id: str | None = None
    duration_seconds: int | None = None
    ends_at: str | None = None
    level: Literal["info", "warning", "error"] | None = None
    message: str | None = None


class AssistantError(BaseModel):
    code: str
    message: str


class AssistantResponse(BaseModel):
    session_id: str
    transcript: str
    intent: Intent
    reply_text: str
    reply_audio_url: str | None
    actions: list[Action] = Field(default_factory=list)
    error: AssistantError | None = None


class HealthResponse(BaseModel):
    status: Literal["ok"]
    service: Literal["marvin-api"]


class StatusResponse(BaseModel):
    api: Literal["ok"] = "ok"
    stt: Literal["ok", "degraded", "unavailable"]
    tts: Literal["ok", "degraded", "unavailable"]
    llm: Literal["ok", "degraded", "unavailable"]


class TextRequest(BaseModel):
    text: str
    session_id: str = "local"


class RadioPreset(BaseModel):
    id: str
    name: str
    aliases: list[str]
    stream_url: str
    is_default: bool = False


class RadioPresetList(BaseModel):
    items: list[RadioPreset]


class TimerCreate(BaseModel):
    duration_seconds: int = Field(gt=0)
    label: str | None = None


class TimerPatch(BaseModel):
    status: Literal["running", "finished", "cancelled"] | None = None


class Timer(BaseModel):
    id: str
    label: str
    duration_seconds: int
    start_time: str
    end_time: str
    status: Literal["running", "finished", "cancelled"]


class TimerList(BaseModel):
    items: list[Timer]


class ShoppingItemCreate(BaseModel):
    text: str
    quantity: float | None = None
    unit: str | None = None


class ShoppingItemPatch(BaseModel):
    text: str | None = None
    quantity: float | None = None
    unit: str | None = None
    done: bool | None = None


class ShoppingItem(BaseModel):
    id: str
    text: str
    quantity: float | None = None
    unit: str | None = None
    done: bool
    created_at: str
    updated_at: str


class ShoppingList(BaseModel):
    items: list[ShoppingItem]


class AppSettings(BaseModel):
    default_radio_preset_id: str
    tts_voice: str
    llm_model: str
    language: str


class SettingsPatch(BaseModel):
    default_radio_preset_id: str | None = None
    tts_voice: str | None = None
    llm_model: str | None = None
    language: str | None = None


class ErrorDetail(BaseModel):
    code: str
    message: str


class ErrorEnvelope(BaseModel):
    detail: ErrorDetail


JsonDict = dict[str, Any]
