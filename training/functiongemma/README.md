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

## Local macOS Fine-tuning

Use `Finetune_FunctionGemma_270M_for_mavin_with_Hugging_Fac.ipynb` for local training. It is a macOS/Jupyter notebook and intentionally does not use Google Colab, Google Drive, or automatic Hugging Face Hub uploads.

Run from the repository root:

```sh
cd /Users/A743293/Documents/marvin
python3 -m venv training/functiongemma/.venv
source training/functiongemma/.venv/bin/activate
pip install -U pip
pip install torch transformers==4.57.1 trl==0.25.1 datasets==4.4.1 accelerate huggingface_hub pandas matplotlib jupyter
huggingface-cli login
jupyter lab
```

Before loading the model, accept the Hugging Face license for `google/functiongemma-270m-it`. If you prefer environment-based auth, export `HF_TOKEN` before starting Jupyter instead of running `huggingface-cli login`.

The notebook auto-selects the best local PyTorch device:

- Apple Silicon: `mps`
- CUDA if available
- CPU fallback

Training defaults are intentionally conservative for local Mac hardware:

- `per_device_train_batch_size=1`
- `gradient_accumulation_steps=8`
- `num_train_epochs=3`
- `learning_rate=2e-5`
- `eval_steps=50`
- `save_steps=100`

Local outputs are written to:

- `training/functiongemma/outputs/marvin-router-functiongemma`
- `training/functiongemma/outputs/scored_df_base.json`
- `training/functiongemma/outputs/scored_df_trained.json`

These output directories are ignored by git. Export to Ollama/GGUF is a separate step.
