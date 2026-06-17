from __future__ import annotations

from app.model_router import parse_model_output


def test_parse_start_timer_output() -> None:
    match = parse_model_output("<start_function_call>call:start_timer{duration_seconds:600}<end_function_call>")

    assert match is not None
    assert match.intent == "set_timer"
    assert match.duration_seconds == 600
    
        
def test_parse_shopping_list_single_item() -> None:
    match = parse_model_output("<start_function_call>call:shopping_list_add{items:[<escape>milch<escape>]}<end_function_call>")

    assert match is not None
    assert match.intent == "shopping_list_add"
    assert match.shopping_items == ["milch"]


def test_parse_shopping_list_multiple_items() -> None:
    match = parse_model_output(
        "<start_function_call>call:shopping_list_add{items:[<escape>tee<escape>,<escape>klopapier<escape>,<escape>eier<escape>]}<end_function_call>"
    )

    assert match is not None
    assert match.intent == "shopping_list_add"
    assert match.shopping_items == ["tee", "klopapier", "eier"]


def test_parse_radio_play_output() -> None:
    match = parse_model_output("<start_function_call>call:radio_play{station:<escape>dlfnova<escape>}<end_function_call>")

    assert match is not None
    assert match.intent == "play_radio"
    assert match.radio_station == "dlfnova"


def test_parse_forward_to_llm_output() -> None:
    match = parse_model_output(
        "<start_function_call>call:forward_to_llm{query:<escape>Was ist HTTP, kurz erklärt?<escape>}<end_function_call>"
    )

    assert match is not None
    assert match.intent == "free_question"


def test_parse_invalid_output_returns_none() -> None:
    assert parse_model_output("call:shopping_list_add{items:[<escape>milch<escape>]}") is None
    assert parse_model_output("<start_function_call>call:start_timer{}<end_function_call>") is None
    assert parse_model_output("<start_function_call>call:unknown{}<end_function_call>") is None
