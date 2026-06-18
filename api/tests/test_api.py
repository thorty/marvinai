from __future__ import annotations

from pathlib import Path
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.intent import IntentMatch
from app.clients import STTClient, STTTranscriptionError
from app.main import create_app


class FakeTTS:
    async def speak(self, text: str, voice: str) -> str:
        return "/api/audio/fake.wav"


class FailingTTS:
    async def speak(self, text: str, voice: str) -> str:
        raise RuntimeError("tts down")


class FakeLLM:
    async def chat(self, prompt: str, model: str, language: str = "de") -> str:
        return "Das ist eine kurze lokale Antwort."


class StaticModelRouter:
    def __init__(self, match: IntentMatch | None):
        self.match = match

    def route(self, text: str) -> IntentMatch | None:
        return self.match


class FailingModelRouter:
    def route(self, text: str) -> IntentMatch | None:
        raise RuntimeError("router down")


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    settings = Settings(
        database_url=f"sqlite:///{tmp_path / 'marvin.db'}",
        audio_output_dir=str(tmp_path / "audio"),
        service_timeout_seconds=0.01,
    )
    app = create_app(settings)
    with TestClient(app) as client:
        client.app.state.assistant.tts = FakeTTS()
        client.app.state.assistant.llm = FakeLLM()
        client.app.state.assistant.model_router = None
        yield client


def test_health(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "marvin-api"}


@pytest.mark.parametrize(
    ("code", "message"),
    [
        ("audio_too_short", "Audio recording is too short for transcription."),
        ("invalid_audio", "Audio could not be decoded."),
    ],
)
def test_voice_stt_validation_errors_return_unknown_without_routing(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    code: str,
    message: str,
) -> None:
    async def fail_transcribe(self: STTClient, audio_bytes: bytes, file_name: str, content_type: str, language: str) -> str:
        raise STTTranscriptionError(code, message)

    monkeypatch.setattr(STTClient, "transcribe", fail_transcribe)

    response = client.post(
        "/api/voice",
        files={"audio": ("short.webm", b"not-real-audio", "audio/webm")},
        data={"session_id": "local", "language": "de"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["intent"] == "unknown"
    assert payload["transcript"] == ""
    assert payload["reply_text"] == "Ich konnte die Aufnahme nicht auswerten."
    assert payload["reply_audio_url"] == "/api/audio/fake.wav"
    assert payload["error"] == {"code": code, "message": message}


def test_voice_stt_unavailable_returns_unknown_without_routing(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fail_transcribe(self: STTClient, audio_bytes: bytes, file_name: str, content_type: str, language: str) -> str:
        raise RuntimeError("stt down")

    monkeypatch.setattr(STTClient, "transcribe", fail_transcribe)

    response = client.post(
        "/api/voice",
        files={"audio": ("command.webm", b"not-real-audio", "audio/webm")},
        data={"session_id": "local", "language": "de"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["intent"] == "unknown"
    assert payload["transcript"] == ""
    assert payload["reply_text"] == "Ich konnte die Aufnahme gerade nicht transkribieren."
    assert payload["error"] == {
        "code": "stt_unavailable",
        "message": "STT service is unavailable; returning degraded response.",
    }


def test_voice_empty_transcript_returns_unknown_without_routing(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def empty_transcribe(self: STTClient, audio_bytes: bytes, file_name: str, content_type: str, language: str) -> str:
        return ""

    monkeypatch.setattr(STTClient, "transcribe", empty_transcribe)

    response = client.post(
        "/api/voice",
        files={"audio": ("command.webm", b"not-real-audio", "audio/webm")},
        data={"session_id": "local", "language": "de"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["intent"] == "unknown"
    assert payload["transcript"] == ""
    assert payload["reply_text"] == "Ich habe nichts verstanden."
    assert payload["error"] == {
        "code": "stt_empty_transcript",
        "message": "STT returned an empty transcript.",
    }


def test_voice_successful_transcript_uses_existing_pipeline(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client.post("/api/text", json={"text": "stell einen timer auf 5 minuten"})

    async def transcribe(self: STTClient, audio_bytes: bytes, file_name: str, content_type: str, language: str) -> str:
        return "Stoppe den Timer."

    monkeypatch.setattr(STTClient, "transcribe", transcribe)

    response = client.post(
        "/api/voice",
        files={"audio": ("command.webm", b"not-real-audio", "audio/webm")},
        data={"session_id": "local", "language": "de"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["intent"] == "stop_timer"
    assert payload["transcript"] == "Stoppe den Timer."
    assert payload["reply_text"] == "Ich stoppe den Timer."


def test_text_spiel_swr3_returns_play_radio(client: TestClient) -> None:
    response = client.post("/api/text", json={"text": "spiel swr3", "session_id": "local"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["intent"] == "play_radio"
    assert payload["reply_audio_url"] == "/api/audio/fake.wav"
    assert payload["actions"][0]["type"] == "play_audio_stream"
    assert payload["actions"][0]["label"] == "SWR3"


def test_text_sets_timer_and_calls_tts(client: TestClient) -> None:
    response = client.post("/api/text", json={"text": "stell einen timer auf 10 minuten", "session_id": "local"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["intent"] == "set_timer"
    assert payload["reply_audio_url"] == "/api/audio/fake.wav"
    assert payload["actions"][0]["type"] == "set_timer"
    assert payload["actions"][0]["duration_seconds"] == 600

    timers = client.get("/api/timers").json()["items"]
    assert len(timers) == 1
    assert timers[0]["status"] == "running"


def test_timer_intent_tolerates_stt_confusions(client: TestClient) -> None:
    response = client.post("/api/text", json={"text": "Startet Heimat für fünf Minuten.", "session_id": "local"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["intent"] == "set_timer"
    assert payload["actions"][0]["duration_seconds"] == 300


def test_stop_timer_intent_tolerates_stt_confusions(client: TestClient) -> None:
    client.post("/api/text", json={"text": "stell einen timer auf 5 minuten"})
    response = client.post("/api/text", json={"text": "Stoppe den Dimer."})
    assert response.status_code == 200
    assert response.json()["intent"] == "stop_timer"


def test_timer_intent_works_without_timer_keyword(client: TestClient) -> None:
    response = client.post("/api/text", json={"text": "starte für 5 minuten", "session_id": "local"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["intent"] == "set_timer"
    assert payload["actions"][0]["duration_seconds"] == 300


def test_shopping_list_intents(client: TestClient) -> None:
    add = client.post("/api/text", json={"text": "fuege milch und eier zur einkaufsliste hinzu"})
    assert add.status_code == 200
    assert add.json()["intent"] == "shopping_list_add"

    items = client.get("/api/shopping-list").json()["items"]
    assert [item["text"] for item in items] == ["milch", "eier"]

    done = client.post("/api/text", json={"text": "markiere milch als erledigt auf der einkaufsliste"})
    assert done.status_code == 200
    assert done.json()["intent"] == "shopping_list_done"
    items = client.get("/api/shopping-list").json()["items"]
    assert any(item["text"] == "milch" and item["done"] for item in items)


def test_shopping_list_intent_tolerates_stt_target_confusion(client: TestClient) -> None:
    response = client.post("/api/text", json={"text": "Schreibe Klopapier auf die Eingangshütte."})
    assert response.status_code == 200
    payload = response.json()
    assert payload["intent"] == "shopping_list_add"

    items = client.get("/api/shopping-list").json()["items"]
    assert [item["text"] for item in items] == ["klopapier"]


def test_radio_and_settings_endpoints(client: TestClient) -> None:
    presets = client.get("/api/radio-presets").json()["items"]
    assert presets[0]["id"] == "swr3"

    text = client.post("/api/text", json={"text": "Spiel Deutschlandfunk Nova"})
    assert text.status_code == 200
    payload = text.json()
    assert payload["intent"] == "play_radio"
    assert payload["actions"][0]["label"] == "Deutschlandfunk Nova"

    settings = client.patch("/api/settings", json={"language": "de"}).json()
    assert settings["language"] == "de"


def test_text_degrades_when_piper_unavailable(client: TestClient) -> None:
    client.app.state.assistant.tts = FailingTTS()
    response = client.post("/api/text", json={"text": "spiel swr3"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["intent"] == "play_radio"
    assert payload["reply_text"]
    assert payload["reply_audio_url"] is None
    assert payload["error"] == {
        "code": "tts_unavailable",
        "message": "Piper TTS is unavailable; returning text-only response.",
    }


def test_text_stops_timer(client: TestClient) -> None:
    client.post("/api/text", json={"text": "stell einen timer auf 5 minuten"})
    response = client.post("/api/text", json={"text": "stoppe timer"})
    assert response.status_code == 200
    assert response.json()["intent"] == "stop_timer"

    timers = client.get("/api/timers").json()["items"]
    assert timers[0]["status"] == "cancelled"


def test_model_router_shopping_add_wins_over_rules(client: TestClient) -> None:
    client.app.state.assistant.model_router = StaticModelRouter(
        IntentMatch("shopping_list_add", shopping_items=["tee", "klopapier"])
    )

    response = client.post("/api/text", json={"text": "Notiere tee und klopapier für den Einkauf."})

    assert response.status_code == 200
    payload = response.json()
    assert payload["intent"] == "shopping_list_add"
    items = client.get("/api/shopping-list").json()["items"]
    assert [item["text"] for item in items] == ["tee", "klopapier"]


def test_model_forward_to_llm_allows_rule_rescue(client: TestClient) -> None:
    client.app.state.assistant.model_router = StaticModelRouter(IntentMatch("free_question"))

    response = client.post("/api/text", json={"text": "fuege milch und eier zur einkaufsliste hinzu"})

    assert response.status_code == 200
    payload = response.json()
    assert payload["intent"] == "shopping_list_add"
    items = client.get("/api/shopping-list").json()["items"]
    assert [item["text"] for item in items] == ["milch", "eier"]


def test_model_router_failure_falls_back_to_rules(client: TestClient) -> None:
    client.app.state.assistant.model_router = FailingModelRouter()

    response = client.post("/api/text", json={"text": "stell einen timer auf 10 minuten"})

    assert response.status_code == 200
    payload = response.json()
    assert payload["intent"] == "set_timer"
    assert payload["actions"][0]["duration_seconds"] == 600


def test_model_radio_station_uses_preset_id_before_text_search(client: TestClient) -> None:
    client.app.state.assistant.model_router = StaticModelRouter(IntentMatch("play_radio", radio_station="dlfnova"))

    response = client.post("/api/text", json={"text": "spiel swr3"})

    assert response.status_code == 200
    payload = response.json()
    assert payload["intent"] == "play_radio"
    assert payload["actions"][0]["label"] == "Deutschlandfunk Nova"
