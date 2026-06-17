from __future__ import annotations

import json
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent
TRAIN_PATH = ROOT / "marvin_router_train.jsonl"
EVAL_PATH = ROOT / "marvin_router_eval.jsonl"
SEED = 42

TRAIN_COUNTS = {
    "start_timer": 300,
    "stop_timer": 130,
    "shopping_list_add": 300,
    "radio_play": 180,
    "radio_stop": 100,
    "forward_to_llm": 250,
}

EVAL_COUNTS = {
    "start_timer": 35,
    "stop_timer": 20,
    "shopping_list_add": 35,
    "radio_play": 25,
    "radio_stop": 15,
    "forward_to_llm": 20,
}

ID_PREFIX = {
    "start_timer": "timer_start",
    "stop_timer": "timer_stop",
    "shopping_list_add": "shopping_add",
    "radio_play": "radio_play",
    "radio_stop": "radio_stop",
    "forward_to_llm": "fallback",
}


@dataclass(frozen=True)
class Example:
    input: str
    function: str
    arguments: dict[str, Any]
    source: str


def format_output(function: str, arguments: dict[str, Any]) -> str:
    if not arguments:
        return f"<start_function_call>call:{function}{{}}<end_function_call>"
    args = ",".join(f"{key}:{format_value(value)}" for key, value in arguments.items())
    return f"<start_function_call>call:{function}{{{args}}}<end_function_call>"


def format_value(value: Any) -> str:
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, list):
        return "[" + ",".join(format_value(item) for item in value) + "]"
    return f"<escape>{value}<escape>"


def record(example_id: str, example: Example) -> dict[str, Any]:
    return {
        "id": example_id,
        "input": example.input,
        "function": example.function,
        "arguments": example.arguments,
        "output": format_output(example.function, example.arguments),
        "source": example.source,
    }


def dedupe(examples: list[Example]) -> list[Example]:
    seen: set[tuple[str, str]] = set()
    unique: list[Example] = []
    for example in examples:
        key = (example.function, example.input.casefold())
        if key in seen:
            continue
        seen.add(key)
        unique.append(example)
    return unique


def split_examples(function: str, examples: list[Example]) -> tuple[list[Example], list[Example]]:
    required = TRAIN_COUNTS[function] + EVAL_COUNTS[function]
    examples = dedupe(examples)
    if len(examples) < required:
        raise ValueError(f"{function} needs {required} examples, got {len(examples)}")
    seed = SEED + sum((i + 1) * ord(ch) for i, ch in enumerate(function))
    random.Random(seed).shuffle(examples)
    return examples[: TRAIN_COUNTS[function]], examples[TRAIN_COUNTS[function] : required]


def is_notiere_einkauf(record: dict[str, Any]) -> bool:
    return (
        record["function"] == "shopping_list_add"
        and record["input"].startswith("Notiere ")
        and record["input"].endswith(" für den Einkauf.")
    )


def timer_durations() -> list[tuple[str, int]]:
    return [
        ("10 Sekunden", 10),
        ("zehn Sekunden", 10),
        ("15 Sekunden", 15),
        ("fünfzehn Sekunden", 15),
        ("30 Sekunden", 30),
        ("dreißig Sekunden", 30),
        ("45 Sekunden", 45),
        ("60 Sekunden", 60),
        ("eine Minute", 60),
        ("1 Minute", 60),
        ("zwei Minuten", 120),
        ("2 Minuten", 120),
        ("drei Minuten", 180),
        ("3 Minuten", 180),
        ("vier Minuten", 240),
        ("4 Minuten", 240),
        ("fünf Minuten", 300),
        ("5 Minuten", 300),
        ("sechs Minuten", 360),
        ("6 Minuten", 360),
        ("sieben Minuten", 420),
        ("7 Minuten", 420),
        ("acht Minuten", 480),
        ("8 Minuten", 480),
        ("neun Minuten", 540),
        ("9 Minuten", 540),
        ("zehn Minuten", 600),
        ("10 Minuten", 600),
        ("elf Minuten", 660),
        ("12 Minuten", 720),
        ("zwölf Minuten", 720),
        ("15 Minuten", 900),
        ("fünfzehn Minuten", 900),
        ("20 Minuten", 1200),
        ("zwanzig Minuten", 1200),
        ("25 Minuten", 1500),
        ("30 Minuten", 1800),
        ("dreißig Minuten", 1800),
        ("40 Minuten", 2400),
        ("vierzig Minuten", 2400),
        ("45 Minuten", 2700),
        ("50 Minuten", 3000),
        ("fünfzig Minuten", 3000),
        ("eine Stunde", 3600),
        ("1 Stunde", 3600),
        ("anderthalb Stunden", 5400),
        ("zwei Stunden", 7200),
        ("2 Stunden", 7200),
        ("drei Stunden", 10800),
        ("3 Stunden", 10800),
    ]


def generate_start_timer() -> list[Example]:
    templates = [
        ("Starte Timer für {duration}.", "synthetic_clean"),
        ("Starte einen Timer für {duration}.", "synthetic_clean"),
        ("Stell einen Timer auf {duration}.", "synthetic_clean"),
        ("Stelle den Timer auf {duration}.", "synthetic_clean"),
        ("Mach einen Timer für {duration}.", "synthetic_clean"),
        ("Timer für {duration} starten.", "synthetic_clean"),
        ("Setze einen Timer auf {duration}.", "synthetic_clean"),
        ("Bitte einen Timer für {duration}.", "synthetic_clean"),
        ("Starte den Countdown für {duration}.", "synthetic_clean"),
        ("Mach mir einen Countdown von {duration}.", "synthetic_clean"),
        ("Stell den Wecker auf {duration}.", "synthetic_clean"),
        ("Küchenwecker {duration}.", "synthetic_clean"),
        ("Startet Heimat für {duration}.", "synthetic_stt_confusion"),
        ("Stell Heimat auf {duration}.", "synthetic_stt_confusion"),
        ("Mach Heimat für {duration}.", "synthetic_stt_confusion"),
        ("Starte Dimer für {duration}.", "synthetic_stt_confusion"),
        ("Stell den Keimer auf {duration}.", "synthetic_stt_confusion"),
        ("Starte Tai Mer für {duration}.", "synthetic_stt_confusion"),
        ("Timer {duration}.", "synthetic_truncated"),
        ("Noch {duration} bitte.", "synthetic_truncated"),
        ("Für {duration} starten.", "synthetic_truncated"),
        ("{duration} Countdown.", "synthetic_truncated"),
    ]
    examples = []
    for template, source in templates:
        for duration, seconds in timer_durations():
            examples.append(Example(template.format(duration=duration), "start_timer", {"duration_seconds": seconds}, source))
    return examples


def generate_stop_timer() -> list[Example]:
    phrases = [
        ("Stoppe den Timer.", "current", "synthetic_clean"),
        ("Timer stoppen.", "current", "synthetic_clean"),
        ("Timer aus.", "current", "synthetic_clean"),
        ("Mach den Timer aus.", "current", "synthetic_clean"),
        ("Beende den Timer.", "current", "synthetic_clean"),
        ("Halt den Timer an.", "current", "synthetic_clean"),
        ("Stoppe den laufenden Timer.", "current", "synthetic_clean"),
        ("Mach den Wecker aus.", "current", "synthetic_clean"),
        ("Beende den Countdown.", "current", "synthetic_clean"),
        ("Countdown aus.", "current", "synthetic_clean"),
        ("Stoppt Timer.", "current", "synthetic_stt_confusion"),
        ("Stoppe Heimat.", "current", "synthetic_stt_confusion"),
        ("Mach Heimat aus.", "current", "synthetic_stt_confusion"),
        ("Beende Keimer.", "current", "synthetic_stt_confusion"),
        ("Timer ausmachen.", "current", "synthetic_clean"),
        ("Kannst du den Timer stoppen?", "current", "synthetic_clean"),
        ("Könntest du den Timer stoppen?", "current", "synthetic_clean"),
        ("Kannst du den Wecker ausmachen?", "current", "synthetic_clean"),
        ("Könntest du den Countdown beenden?", "current", "synthetic_clean"),
        ("Kannst du alle Timer stoppen?", "all", "synthetic_clean"),
        ("Alle Timer stoppen.", "all", "synthetic_clean"),
        ("Stoppe alle Timer.", "all", "synthetic_clean"),
        ("Alle Wecker aus.", "all", "synthetic_clean"),
        ("Lösche alle Timer.", "all", "synthetic_clean"),
        ("Beende alle Countdowns.", "all", "synthetic_clean"),
        ("Mach alle Timer aus.", "all", "synthetic_clean"),
        ("Alle Heimat stoppen.", "all", "synthetic_stt_confusion"),
        ("Alle Keimer aus.", "all", "synthetic_stt_confusion"),
        ("Timer weg.", "current", "synthetic_truncated"),
        ("Stopp.", "current", "synthetic_truncated"),
    ]
    prefixes = ["", "Bitte ", "Marvin, ", "Hey Marvin, ", "Jetzt "]
    examples = []
    for phrase, target, source in phrases:
        for prefix in prefixes:
            examples.append(Example(prefix + phrase, "stop_timer", {"target": target}, source))
    return examples


PRODUCTS = [
    "milch",
    "eier",
    "butter",
    "brot",
    "kaffee",
    "tee",
    "klopapier",
    "küchenrolle",
    "zahnpasta",
    "shampoo",
    "duschgel",
    "reis",
    "nudeln",
    "tomaten",
    "bananen",
    "äpfel",
    "kartoffeln",
    "zwiebeln",
    "knoblauch",
    "käse",
    "joghurt",
    "müsli",
    "haferflocken",
    "mehl",
    "zucker",
    "salz",
    "pfeffer",
    "olivenöl",
    "spülmittel",
    "waschmittel",
    "hundefutter",
    "katzenfutter",
    "windeln",
    "batterien",
    "kerzen",
    "seife",
    "limetten",
    "zitronen",
    "orangensaft",
    "wasser",
    "cola",
    "pizza",
    "spinat",
    "salat",
    "gurken",
    "paprika",
    "karotten",
    "honig",
    "marmelade",
    "senf",
    "ketchup",
    "mayonnaise",
    "brötchen",
    "toast",
    "schokolade",
    "kekse",
    "taschentücher",
    "rasierklingen",
    "zahnbürsten",
    "müllbeutel",
    "backpapier",
    "hafermilch",
    "mandelmilch",
    "mineralwasser",
    "cornflakes",
    "erdbeeren",
    "trauben",
    "avocado",
    "lachs",
    "hähnchen",
    "tofu",
    "linsen",
    "bohnen",
    "creme fraiche",
    "sahne",
]


def item_phrase(items: list[str]) -> str:
    if len(items) == 1:
        return items[0]
    if len(items) == 2:
        return f"{items[0]} und {items[1]}"
    return ", ".join(items[:-1]) + f" und {items[-1]}"


def generate_shopping_list_add() -> list[Example]:
    templates = [
        ("Schreibe {items} auf die Einkaufsliste.", "synthetic_clean"),
        ("Setze {items} auf die Einkaufsliste.", "synthetic_clean"),
        ("Füge {items} zur Einkaufsliste hinzu.", "synthetic_clean"),
        ("Packe {items} auf die Einkaufsliste.", "synthetic_clean"),
        ("Notiere {items} für den Einkauf.", "synthetic_clean"),
        ("Schreib {items} auf die Liste.", "synthetic_truncated"),
        ("Kauf {items} ein.", "synthetic_truncated"),
        ("{items} auf Einkaufsliste.", "synthetic_truncated"),
        ("Schreibe {items} auf die Eingangshütte.", "synthetic_stt_confusion"),
        ("Setze {items} auf die Eingangshütte.", "synthetic_stt_confusion"),
        ("Packe {items} auf die Einkaufshütte.", "synthetic_stt_confusion"),
        ("Notiere {items} auf der Eingangshütte.", "synthetic_stt_confusion"),
    ]
    examples = []
    for template, source in templates:
        for index, product in enumerate(PRODUCTS):
            if index % 5 == 0:
                items = [product, PRODUCTS[(index + 1) % len(PRODUCTS)]]
            elif index % 11 == 0:
                items = [product, PRODUCTS[(index + 1) % len(PRODUCTS)], PRODUCTS[(index + 2) % len(PRODUCTS)]]
            else:
                items = [product]
            examples.append(
                Example(
                    template.format(items=item_phrase(items)),
                    "shopping_list_add",
                    {"items": items},
                    source,
                )
            )
    return examples


STATIONS = {
    "swr3": ["SWR3", "SWR drei", "ess weh er drei", "S W R drei", "SWR 3", "S W R 3"],
    "dlf": ["Deutschlandfunk", "DLF", "D L F", "deutschland funk", "Deutschland Funk"],
    "dlfnova": ["Deutschlandfunk Nova", "DLF Nova", "D L F Nova", "Nova", "deutschland funk nova"],
}


def generate_radio_play() -> list[Example]:
    templates = [
        ("Spiele {station} Radio.", "synthetic_clean"),
        ("Spiel {station}.", "synthetic_clean"),
        ("Mach {station} an.", "synthetic_clean"),
        ("Starte {station} Radio.", "synthetic_clean"),
        ("Ich möchte {station} hören.", "synthetic_clean"),
        ("Radio {station}.", "synthetic_truncated"),
        ("Sender {station}.", "synthetic_truncated"),
        ("Leg {station} auf.", "synthetic_clean"),
        ("Mach mal {station} Radio.", "synthetic_clean"),
        ("Startet {station} Radio.", "synthetic_stt_confusion"),
        ("Spiele Sender {station}.", "synthetic_clean"),
        ("Bitte {station} einschalten.", "synthetic_clean"),
        ("Ich will {station}.", "synthetic_truncated"),
        ("Schalte {station} ein.", "synthetic_clean"),
    ]
    examples = []
    for canonical, aliases in STATIONS.items():
        for alias in aliases:
            for template, source in templates:
                examples.append(Example(template.format(station=alias), "radio_play", {"station": canonical}, source))
    return examples


def generate_radio_stop() -> list[Example]:
    phrases = [
        ("Radio aus.", "synthetic_clean"),
        ("Stoppe das Radio.", "synthetic_clean"),
        ("Mach das Radio aus.", "synthetic_clean"),
        ("Beende die Wiedergabe.", "synthetic_clean"),
        ("Stoppe Musik.", "synthetic_clean"),
        ("Musik aus.", "synthetic_clean"),
        ("Mach den Sender aus.", "synthetic_clean"),
        ("Radio stoppen.", "synthetic_clean"),
        ("Wiedergabe beenden.", "synthetic_clean"),
        ("Stopp Radio.", "synthetic_clean"),
        ("Mach mal leise und stoppe Radio.", "synthetic_clean"),
        ("Sender aus.", "synthetic_truncated"),
        ("Aus mit Radio.", "synthetic_truncated"),
        ("Beende das Lied.", "synthetic_clean"),
        ("Stoppe den Stream.", "synthetic_clean"),
        ("Mach den Stream aus.", "synthetic_clean"),
        ("Stopp die Wiedergabe.", "synthetic_clean"),
        ("Hör auf Radio zu spielen.", "synthetic_clean"),
        ("Radio ausmachen.", "synthetic_clean"),
        ("Marvin Radio aus.", "synthetic_clean"),
        ("Kannst du das Radio ausmachen?", "synthetic_clean"),
        ("Könntest du die Musik stoppen?", "synthetic_clean"),
        ("Kannst du den Stream beenden?", "synthetic_clean"),
    ]
    prefixes = ["", "Bitte ", "Hey Marvin, ", "Marvin, ", "Jetzt "]
    examples = []
    for phrase, source in phrases:
        for prefix in prefixes:
            examples.append(Example(prefix + phrase, "radio_stop", {}, source))
    return examples


FALLBACK_TOPICS = [
    "Himmel",
    "Photosynthese",
    "Quantencomputer",
    "Berlin",
    "gesunden Schlaf",
    "Zeitmanagement",
    "Python",
    "Docker",
    "gute Gewohnheiten",
    "Motivation",
    "Kaffee",
    "Tee",
    "Wetterphänomene",
    "Geschichte Europas",
    "Musiktheorie",
    "Klimawandel",
    "Sterne",
    "Planeten",
    "KI Modelle",
    "Datenschutz",
    "Projektplanung",
    "Meditation",
    "Laufen",
    "Krafttraining",
    "gesunde Ernährung",
    "Reisen nach Italien",
    "Kochen mit Gemüse",
    "Brot backen",
    "Finanzen",
    "Steuern",
    "Bewerbungen",
    "Präsentationen",
    "E-Mail Formulierungen",
    "Lernmethoden",
    "Konzentration",
    "Bücher",
    "Filme",
    "Spiele",
    "Sprachlernen",
    "Deutsch Grammatik",
    "Englisch Vokabeln",
    "Hausarbeit",
    "Minimalismus",
    "Gartenpflege",
    "Zimmerpflanzen",
    "Fahrradreparatur",
    "Fotografie",
    "Bildbearbeitung",
    "Softwarearchitektur",
    "REST APIs",
]


def generate_forward_to_llm() -> list[Example]:
    templates = [
        "Warum ist {topic} wichtig?",
        "Erkläre mir {topic} einfach.",
        "Was weißt du über {topic}?",
        "Schreib mir einen kurzen Text über {topic}.",
        "Wie funktioniert {topic}?",
        "Gib mir eine Idee für {topic}.",
        "Kannst du mir etwas zu {topic} sagen?",
        "Fasse {topic} in drei Sätzen zusammen.",
        "Was sind typische Fehler bei {topic}?",
        "Welche Tipps hast du für {topic}?",
    ]
    examples = []
    for topic in FALLBACK_TOPICS:
        for template in templates:
            query = template.format(topic=topic)
            examples.append(Example(query, "forward_to_llm", {"query": query}, "synthetic_fallback"))

    extra_queries = [
        "Wie geht es dir heute?",
        "Erzähl mir einen kurzen Witz.",
        "Was kann ich heute Abend kochen?",
        "Schreib eine freundliche Nachricht an einen Kollegen.",
        "Hilf mir eine Entscheidung zu treffen.",
        "Was ist der Unterschied zwischen HTTP und HTTPS?",
        "Formuliere das höflicher.",
        "Mach daraus eine kurze Zusammenfassung.",
        "Ich brauche eine Idee für ein Geburtstagsgeschenk.",
        "Was bedeutet lokale Inferenz?",
    ]
    for query in extra_queries:
        examples.append(Example(query, "forward_to_llm", {"query": query}, "synthetic_fallback"))
    return examples


GENERATORS = {
    "start_timer": generate_start_timer,
    "stop_timer": generate_stop_timer,
    "shopping_list_add": generate_shopping_list_add,
    "radio_play": generate_radio_play,
    "radio_stop": generate_radio_stop,
    "forward_to_llm": generate_forward_to_llm,
}


def build_dataset() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    train: list[dict[str, Any]] = []
    evals: list[dict[str, Any]] = []

    for function, generator in GENERATORS.items():
        train_examples, eval_examples = split_examples(function, generator())
        prefix = ID_PREFIX[function]
        train.extend(record(f"{prefix}_{index:04d}", example) for index, example in enumerate(train_examples, start=1))
        evals.extend(record(f"eval_{prefix}_{index:04d}", example) for index, example in enumerate(eval_examples, start=1))

    random.Random(SEED).shuffle(train)
    random.Random(SEED + 1).shuffle(evals)
    validate(train, TRAIN_COUNTS, "train")
    validate(evals, EVAL_COUNTS, "eval")
    return train, evals


def validate(records: list[dict[str, Any]], expected_counts: dict[str, int], name: str) -> None:
    ids = [record["id"] for record in records]
    if len(ids) != len(set(ids)):
        raise ValueError(f"{name}: duplicate ids")

    outputs = [record["output"] for record in records]
    if any(not output.startswith("<start_function_call>") for output in outputs):
        raise ValueError(f"{name}: invalid output prefix")
    if any(not output.endswith("<end_function_call>") for output in outputs):
        raise ValueError(f"{name}: invalid output suffix")

    counts = {function: 0 for function in expected_counts}
    for record in records:
        counts[record["function"]] = counts.get(record["function"], 0) + 1
        expected_output = format_output(record["function"], record["arguments"])
        if record["output"] != expected_output:
            raise ValueError(f"{name}: output mismatch for {record['id']}")

    if counts != expected_counts:
        raise ValueError(f"{name}: expected {expected_counts}, got {counts}")

    if expected_counts.get("shopping_list_add") and not any(is_notiere_einkauf(record) for record in records):
        raise ValueError(f"{name}: missing shopping_list_add 'Notiere ... für den Einkauf.' examples")


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.write_text(
        "\n".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) for row in rows) + "\n",
        encoding="utf-8",
    )


def main() -> None:
    train, evals = build_dataset()
    write_jsonl(TRAIN_PATH, train)
    write_jsonl(EVAL_PATH, evals)
    print(f"Wrote {len(train)} training rows to {TRAIN_PATH}")
    print(f"Wrote {len(evals)} eval rows to {EVAL_PATH}")


if __name__ == "__main__":
    main()
