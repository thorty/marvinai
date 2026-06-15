from __future__ import annotations

import random

from .clients import OllamaClient, TTSClient
from .intent import route_intent
from .repository import Repository
from .schemas import Action, AssistantError, AssistantResponse


MOTIVATION_FALLBACKS = [
    "Heute zaehlt der naechste kleine Schritt.",
    "Du musst nicht alles auf einmal schaffen. Fang klar an.",
    "Ein ruhiger Start ist auch ein starker Start.",
]


class AssistantService:
    def __init__(self, repo: Repository, tts: TTSClient, llm: OllamaClient):
        self.repo = repo
        self.tts = tts
        self.llm = llm

    async def handle_text(self, text: str, session_id: str = "local") -> AssistantResponse:
        transcript = text.strip()
        if not transcript:
            return AssistantResponse(
                session_id=session_id,
                transcript="",
                intent="unknown",
                reply_text="Ich habe keinen Text bekommen.",
                reply_audio_url=None,
                actions=[Action(type="show_message", level="warning", message="Text must not be empty.")],
                error=AssistantError(code="validation_error", message="Text must not be empty."),
            )

        match = route_intent(transcript)
        reply_text, actions = await self._execute_intent(match.intent, transcript, match)
        audio_url, error = await self._speak(reply_text)
        return AssistantResponse(
            session_id=session_id,
            transcript=transcript,
            intent=match.intent,
            reply_text=reply_text,
            reply_audio_url=audio_url,
            actions=actions,
            error=error,
        )

    async def _execute_intent(self, intent: str, transcript: str, match) -> tuple[str, list[Action]]:
        if intent == "play_radio":
            preset = self.repo.find_radio_preset(transcript) or self.repo.default_radio_preset()
            if not preset:
                return "Ich kenne noch keinen Radiosender.", [Action(type="show_message", level="warning", message="No radio presets configured.")]
            return f"Ich spiele {preset.name}.", [Action(type="play_audio_stream", label=preset.name, url=preset.stream_url)]

        if intent == "stop_radio":
            return "Ich stoppe das Radio.", [Action(type="stop_audio_stream")]
        
        if intent == "stop_timer":
            timers = [timer for timer in self.repo.list_timers() if timer.status == "running"]
            if not timers:
                return "Es läuft gerade kein Timer.", []
            timer = timers[0]
            self.repo.update_timer(timer.id, "cancelled")
            return "Ich stoppe den Timer.", []
        if intent == "set_timer" and match.duration_seconds:
            timer = self.repo.create_timer(match.duration_seconds)
            return (
                f"Timer gestellt fuer {timer.label}.",
                [Action(type="set_timer", timer_id=timer.id, duration_seconds=timer.duration_seconds, ends_at=timer.end_time)],
            )
        if intent == "list_timers":
            timers = [timer for timer in self.repo.list_timers() if timer.status == "running"]
            if not timers:
                return "Es laufen gerade keine Timer.", []
            labels = ", ".join(timer.label for timer in timers)
            return f"Diese Timer laufen: {labels}.", []

        if intent == "shopping_list_add":
            items = [item for item in match.shopping_items if item]
            if not items:
                return "Ich konnte keine Eintraege fuer die Einkaufsliste erkennen.", [Action(type="show_shopping_list")]
            created = [self.repo.create_shopping_item(item) for item in items]
            names = ", ".join(item.text for item in created)
            return f"Ich habe {names} zur Einkaufsliste hinzugefuegt.", [Action(type="show_shopping_list")]

        if intent == "shopping_list_read":
            items = [item for item in self.repo.list_shopping_items() if not item.done]
            if not items:
                return "Deine Einkaufsliste ist leer.", [Action(type="show_shopping_list")]
            names = ", ".join(item.text for item in items)
            return f"Auf deiner Einkaufsliste steht: {names}.", [Action(type="show_shopping_list")]

        if intent == "shopping_list_done":
            item = self.repo.mark_shopping_done_by_text(match.shopping_done_text or transcript)
            if not item:
                return "Ich habe den Eintrag nicht auf der Einkaufsliste gefunden.", [Action(type="show_shopping_list")]
            return f"{item.text} ist erledigt.", [Action(type="show_shopping_list")]

        if intent == "start_my_day":
            settings = self.repo.get_settings()
            preset = self.repo.default_radio_preset()
            motivation = await self._motivation(settings.llm_model, settings.language)
            reply = f"Guten Morgen. {motivation}"
            actions = [Action(type="play_audio_stream", label=preset.name, url=preset.stream_url)] if preset else []
            return reply, actions

        if intent == "free_question":
            settings = self.repo.get_settings()
            try:
                answer = await self.llm.chat(transcript, settings.llm_model, settings.language)
            except Exception:
                answer = "Mein lokales Sprachmodell ist gerade nicht erreichbar. Ich kann aber Timer, Radio und Einkaufsliste weiter bedienen."
            return answer or "Ich habe gerade keine gute Antwort darauf.", []

        return "Ich habe dich nicht verstanden.", [Action(type="show_message", level="info", message="Ich habe dich nicht verstanden.")]

    async def _motivation(self, model: str, language: str) -> str:
        try:
            answer = await self.llm.chat("Gib mir einen kurzen motivierenden Satz fuer den Morgen.", model, language)
            return answer or random.choice(MOTIVATION_FALLBACKS)
        except Exception:
            return random.choice(MOTIVATION_FALLBACKS)

    async def _speak(self, text: str) -> tuple[str | None, AssistantError | None]:
        settings = self.repo.get_settings()
        try:
            audio_url = await self.tts.speak(text, settings.tts_voice)
            if audio_url:
                return audio_url, None
            return None, AssistantError(code="tts_no_audio", message="Piper TTS returned no audio URL.")
        except Exception:
            return None, AssistantError(code="tts_unavailable", message="Piper TTS is unavailable; returning text-only response.")
