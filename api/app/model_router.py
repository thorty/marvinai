from __future__ import annotations

import json
import os
import re
import threading
from pathlib import Path
from typing import Any

from .config import Settings
from .intent import IntentMatch


GLOBAL_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "start_timer",
            "description": "Starts a timer for a duration in seconds.",
            "parameters": {
                "type": "object",
                "properties": {
                    "duration_seconds": {
                        "type": "integer",
                        "description": "Timer duration in seconds.",
                    }
                },
                "required": ["duration_seconds"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "stop_timer",
            "description": "Stops the current timer or all timers.",
            "parameters": {
                "type": "object",
                "properties": {
                    "target": {
                        "type": "string",
                        "description": "Which timer to stop: current or all.",
                    }
                },
                "required": ["target"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "shopping_list_add",
            "description": "Adds one or more items to the shopping list.",
            "parameters": {
                "type": "object",
                "properties": {
                    "items": {
                        "type": "array",
                        "description": "Shopping list item names.",
                        "items": {"type": "string"},
                    }
                },
                "required": ["items"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "radio_play",
            "description": "Starts playing a radio station.",
            "parameters": {
                "type": "object",
                "properties": {
                    "station": {
                        "type": "string",
                        "description": "Canonical station id, for example swr3, dlf, or dlfnova.",
                    }
                },
                "required": ["station"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "radio_stop",
            "description": "Stops radio playback.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "forward_to_llm",
            "description": "Forwards general questions or free-form requests to the larger assistant model.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "The original user query.",
                    }
                },
                "required": ["query"],
            },
        },
    },
]

GLOBAL_DEV_PROMPT_CONTENT = (
    "You are Marvin's local intent router. Convert German voice or text commands "
    "into exactly one function call using the available tools. Return only the "
    "function call and no explanatory text."
)

FUNCTION_CALL_PATTERN = re.compile(r"<start_function_call>(.*?)<end_function_call>", re.DOTALL)


class FunctionGemmaRouter:
    def __init__(self, settings: Settings):
        self.model_path = Path(settings.functiongemma_router_model_path).expanduser()
        self._lock = threading.Lock()
        self._model: Any | None = None
        self._tokenizer: Any | None = None
        self._torch: Any | None = None
        self._device: Any | None = None
        self._load_error: Exception | None = None

    def route(self, text: str) -> IntentMatch | None:
        if not text.strip():
            return None

        loaded = self._ensure_loaded()
        if not loaded:
            return None

        prompt = self._prompt(text)
        try:
            inputs = self._tokenizer(prompt, return_tensors="pt").to(self._device)
            with self._torch.inference_mode():
                output_ids = self._model.generate(
                    **inputs,
                    max_new_tokens=128,
                    do_sample=False,
                    pad_token_id=self._tokenizer.eos_token_id,
                )
            generated_ids = output_ids[0][inputs["input_ids"].shape[-1] :]
            output = self._tokenizer.decode(generated_ids, skip_special_tokens=False).strip()
        except Exception as exc:
            self._load_error = exc
            return None

        return parse_model_output(output)

    def _ensure_loaded(self) -> bool:
        if self._model is not None and self._tokenizer is not None:
            return True
        if self._load_error is not None:
            return False

        with self._lock:
            if self._model is not None and self._tokenizer is not None:
                return True
            if self._load_error is not None:
                return False
            try:
                self._load()
                return True
            except Exception as exc:
                self._load_error = exc
                return False

    def _load(self) -> None:
        if not self.model_path.exists():
            raise FileNotFoundError(f"FunctionGemma router adapter not found: {self.model_path}")

        os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
        import torch
        from peft import PeftModel
        from transformers import AutoModelForCausalLM, AutoTokenizer

        adapter_config = json.loads((self.model_path / "adapter_config.json").read_text(encoding="utf-8"))
        base_model_id = adapter_config["base_model_name_or_path"]
        device = best_device(torch)

        try:
            base_model = AutoModelForCausalLM.from_pretrained(
                base_model_id,
                dtype=torch.float32,
                attn_implementation="eager",
            )
        except TypeError:
            base_model = AutoModelForCausalLM.from_pretrained(
                base_model_id,
                torch_dtype=torch.float32,
                attn_implementation="eager",
            )

        tokenizer = AutoTokenizer.from_pretrained(str(self.model_path))
        if tokenizer.pad_token is None:
            tokenizer.pad_token = tokenizer.eos_token

        model = PeftModel.from_pretrained(base_model, str(self.model_path), is_trainable=False)
        model.config.pad_token_id = tokenizer.pad_token_id
        model.eval()
        model.to(device)

        self._torch = torch
        self._device = device
        self._tokenizer = tokenizer
        self._model = model

    def _prompt(self, text: str) -> str:
        messages = [
            {"role": "developer", "content": GLOBAL_DEV_PROMPT_CONTENT},
            {"role": "user", "content": text},
        ]
        return self._tokenizer.apply_chat_template(
            messages,
            tools=GLOBAL_TOOLS,
            tokenize=False,
            add_generation_prompt=True,
        ).removeprefix("<bos>")


def best_device(torch_module: Any) -> Any:
    if torch_module.backends.mps.is_available():
        return torch_module.device("mps")
    if torch_module.cuda.is_available():
        return torch_module.device("cuda")
    return torch_module.device("cpu")


def parse_model_output(output: str) -> IntentMatch | None:
    matches = FUNCTION_CALL_PATTERN.findall(output)
    if len(matches) != 1:
        return None

    raw_call = matches[0].strip()
    if not raw_call.startswith("call:"):
        return None

    try:
        pre_brace, args_segment = raw_call.split("{", 1)
    except ValueError:
        return None

    function_name = pre_brace.removeprefix("call:").strip()
    args_content = args_segment.strip()
    if not args_content.endswith("}"):
        return None
    arguments = parse_arguments(args_content[:-1])
    return map_function_call(function_name, arguments)


def map_function_call(function_name: str, arguments: dict[str, Any]) -> IntentMatch | None:
    if function_name == "start_timer":
        duration = arguments.get("duration_seconds")
        if not isinstance(duration, int) or duration <= 0:
            return None
        return IntentMatch("set_timer", duration_seconds=duration)

    if function_name == "stop_timer":
        return IntentMatch("stop_timer")

    if function_name == "shopping_list_add":
        items = arguments.get("items")
        if not isinstance(items, list):
            return None
        shopping_items = [item.strip() for item in items if isinstance(item, str) and item.strip()]
        if not shopping_items:
            return None
        return IntentMatch("shopping_list_add", shopping_items=shopping_items)

    if function_name == "radio_play":
        station = arguments.get("station")
        if not isinstance(station, str) or not station.strip():
            return None
        return IntentMatch("play_radio", radio_station=station.strip().casefold())

    if function_name == "radio_stop":
        return IntentMatch("stop_radio")

    if function_name == "forward_to_llm":
        return IntentMatch("free_question")

    return None


def parse_arguments(args_content: str) -> dict[str, Any]:
    if not args_content.strip():
        return {}

    arguments: dict[str, Any] = {}
    for part in split_argument_parts(args_content):
        if ":" not in part:
            continue
        key, value = part.split(":", 1)
        arguments[key.strip()] = parse_value(value.strip())
    return arguments


def split_argument_parts(args_content: str) -> list[str]:
    parts: list[str] = []
    current: list[str] = []
    depth = 0
    in_escape = False
    index = 0

    while index < len(args_content):
        if args_content.startswith("<escape>", index):
            in_escape = not in_escape
            current.append("<escape>")
            index += len("<escape>")
            continue

        char = args_content[index]
        if not in_escape:
            if char == "[":
                depth += 1
            elif char == "]":
                depth -= 1
            elif char == "," and depth == 0:
                parts.append("".join(current).strip())
                current = []
                index += 1
                continue

        current.append(char)
        index += 1

    if current:
        parts.append("".join(current).strip())
    return parts


def parse_value(value: str) -> Any:
    if value.startswith("[") and value.endswith("]"):
        inner = value[1:-1].strip()
        if not inner:
            return []
        return [parse_value(item.strip()) for item in split_argument_parts(inner)]
    if value.startswith("<escape>") and value.endswith("<escape>"):
        return value[len("<escape>") : -len("<escape>")]
    if value.isdigit():
        return int(value)
    try:
        return float(value)
    except ValueError:
        return value
