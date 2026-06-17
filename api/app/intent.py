from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass
class IntentMatch:
    intent: str
    duration_seconds: int | None = None
    shopping_items: list[str] = field(default_factory=list)
    shopping_done_text: str | None = None
    radio_station: str | None = None


NUMBER_WORDS = {
    "ein": 1,
    "eine": 1,
    "einen": 1,
    "eins": 1,
    "zwei": 2,
    "drei": 3,
    "vier": 4,
    "fuenf": 5,
    "fünf": 5,
    "sechs": 6,
    "sieben": 7,
    "acht": 8,
    "neun": 9,
    "zehn": 10,
    "elf": 11,
    "zwoelf": 12,
    "zwölf": 12,
    "fuenfzehn": 15,
    "fünfzehn": 15,
    "zwanzig": 20,
    "dreissig": 30,
    "dreißig": 30,
    "vierzig": 40,
    "fuenfzig": 50,
    "fünfzig": 50,
    "sechzig": 60,
}


def normalize(text: str) -> str:
    return " ".join(text.strip().casefold().split())


def route_intent(text: str) -> IntentMatch:
    normalized = normalize(text)
    if not normalized:
        return IntentMatch("unknown")
    duration = parse_duration_seconds(normalized)

    if any(phrase in normalized for phrase in ["guten morgen marvin", "starte meinen tag", "start my day", "morgenroutine"]):
        return IntentMatch("start_my_day")
    if any(phrase in normalized for phrase in ["stoppe das radio", "radio aus", "musik aus", "stop radio"]):
        return IntentMatch("stop_radio")
    if any(word in normalized for word in ["spiel ", "spiele ", "radio an", "starte radio"]):
        return IntentMatch("play_radio")
    if is_timer_phrase(normalized) and any(word in normalized for word in ["stoppe", "stopp", "stop", "beende", "lösche", "loesche", "aus"]):
        return IntentMatch("stop_timer")        
    if is_timer_phrase(normalized) and any(word in normalized for word in ["welche", "laufen", "liste", "status"]):
        return IntentMatch("list_timers")
    if is_timer_phrase(normalized) or (duration and looks_like_timer_command(normalized)):
        return IntentMatch("set_timer" if duration else "unknown", duration_seconds=duration)
    if is_shopping_list_phrase(normalized):
        if any(word in normalized for word in ["was steht", "lies", "lese", "zeige"]):
            return IntentMatch("shopping_list_read")
        if any(word in normalized for word in ["markiere", "erledigt", "streiche", "abhaken", "abgehakt"]):
            return IntentMatch("shopping_list_done", shopping_done_text=extract_done_text(normalized))
        if any(word in normalized for word in ["fuege", "füge", "hinzu", "setze", "packe", "schreib"]):
            return IntentMatch("shopping_list_add", shopping_items=extract_shopping_items(normalized))
    if any(phrase in normalized for phrase in ["motivier", "spruch", "priorisieren", "frage", "formuliere"]):
        return IntentMatch("free_question")
    return IntentMatch("free_question" if normalized.endswith("?") or len(normalized.split()) > 2 else "unknown")


def parse_duration_seconds(text: str) -> int | None:
    pattern = re.compile(r"(\d+|[a-zäöüß]+)\s*(sekunden?|minuten?|stunden?)")
    match = pattern.search(text)
    if not match:
        return None
    raw_number, unit = match.groups()
    amount = int(raw_number) if raw_number.isdigit() else NUMBER_WORDS.get(raw_number)
    if not amount:
        return None
    if unit.startswith("sek"):
        return amount
    if unit.startswith("min"):
        return amount * 60
    if unit.startswith("st"):
        return amount * 3600
    return None


def is_timer_phrase(text: str) -> bool:
    # Common German STT confusion: "Timer" can become "Heimat" in short commands.
    return any(word in text for word in ["timer", "dimer", "heimat", "wecker", "countdown"])


def looks_like_timer_command(text: str) -> bool:
    command_words = [
        "starte",
        "startet",
        "stell",
        "stelle",
        "stellt",
        "setze",
        "mach",
        "mache",
        "timer",
        "wecker",
        "countdown",
    ]
    return any(word in text for word in command_words)


def is_shopping_list_phrase(text: str) -> bool:
    # Common German STT confusions for "Einkaufsliste" in short household commands.
    shopping_targets = [
        "einkaufsliste",
        "einkaufen",
        "einkaufs liste",
        "einkauf liste",
        "eingangshuette",
        "eingangshütte",
        "einkaufshuette",
        "einkaufshütte",
    ]
    return any(target in text for target in shopping_targets)


def extract_shopping_items(text: str) -> list[str]:
    cleaned = text
    for marker in [
        "zur einkaufsliste",
        "auf die einkaufsliste",
        "auf der einkaufsliste",
        "zur eingangshuette",
        "zur eingangshütte",
        "auf die eingangshuette",
        "auf die eingangshütte",
        "auf der eingangshuette",
        "auf der eingangshütte",
        "einkaufsliste",
        "eingangshuette",
        "eingangshütte",
        "einkaufshuette",
        "einkaufshütte",
    ]:
        cleaned = cleaned.replace(marker, " ")
    cleaned = re.sub(r"\b(fuege|füge|hinzu|setze|packe|schreib|schreibe|notiere|bitte|und zwar)\b", " ", cleaned)
    parts = re.split(r"\s+und\s+|,", cleaned)
    items = [part.strip(" .") for part in parts if part.strip(" .")]
    return [item for item in items if item not in {"zur", "auf die"}]


def extract_done_text(text: str) -> str:
    cleaned = re.sub(r"\b(markiere|als|erledigt|streiche|von der einkaufsliste|einkaufsliste|abgehakt|abhaken)\b", " ", text)
    return " ".join(cleaned.split()).strip()
