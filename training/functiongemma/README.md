# Marvin FunctionGemma Router Dataset

This directory contains synthetic training data for fine-tuning `google/functiongemma-270m-it` as Marvin's local intent router.

## Files

- `generate_marvin_router_data.py`: deterministic dataset generator.
- `marvin_router_train.jsonl`: generated training split.
- `marvin_router_eval.jsonl`: generated holdout evaluation split.

## Schema

Each JSONL row contains one German user/STT utterance and exactly one FunctionGemma function call.

```json
{
  "id": "timer_start_0001",
  "input": "Startet Heimat für fünf Minuten.",
  "function": "start_timer",
  "arguments": {
    "duration_seconds": 300
  },
  "output": "<start_function_call>call:start_timer{duration_seconds:300}<end_function_call>",
  "source": "synthetic_stt_confusion"
}
```

## Functions

- `start_timer(duration_seconds)`
- `stop_timer(target)`
- `shopping_list_add(items)`
- `radio_play(station)`
- `radio_stop()`
- `forward_to_llm(query)`

## Regenerate

```sh
python3 training/functiongemma/generate_marvin_router_data.py
```

The generator validates row counts, unique ids, and output consistency before writing files.
