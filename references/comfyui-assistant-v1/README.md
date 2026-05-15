# comfyui-assistant-v1 (legacy)

This directory holds the v1 ComfyUI assistant that the current `SKILL.md`
loads on demand for **detailed image-generation flows** (txt2img, img2img,
inpainting, ControlNet, upscale, LoRA, e-commerce product/model/try-on,
prompt generation). It is preserved for two reasons:

1. The v1 flow includes Chinese-language UI prompts and a more opinionated
   review sequence for e-commerce work (white-background product images,
   garment try-on, model photo, background replacement) that the main skill
   does not duplicate.
2. The bundled `workflows/*.json` are tested fixtures used by the main
   tests, e.g. `references/comfyui-assistant-v1/workflows/txt2img.json` and
   `upscale.json`.

## What lives here

- `SKILL.md` — the v1 entry point (Chinese-leaning). The main skill loads
  this only when the user explicitly enters the detailed image flow.
- `comfyui-assistant-guideline.md` — long-form ComfyUI API reference and
  prompt templates used by the v1 flow.
- `requirements.txt` — optional Python dependencies for the v1 scripts.
- `scripts/` — v1-era helpers, of which only the following are still
  referenced by the main skill or maintained:
  - `download_model.py` — HuggingFace model download with mirror support
    and a `--max-bytes` cap (default 5 GiB).
  - `lora_manager.py` — LoRA search/download/install-preset helper with a
    `--max-bytes` cap (default 2 GiB).
- `workflows/` — bundled API-format workflow templates that the main skill
  enumerates via `workflow_catalog.py` and reuses in tests.

## What to use instead

For everything except the detailed e-commerce image flow, prefer the
top-level `scripts/` in this repository:

| Old (v1) approach | Current replacement |
|---|---|
| `scripts/comfyui_client.py` for HTTP calls | `scripts/workflow_runner.py` |
| `scripts/batch_generate.py` | `scripts/batch_runner.py` |
| `scripts/workflow_builder.py` | `scripts/workflow_prepare.py` |
| `scripts/history_manager.py` | (no replacement; v1 only) |
| `scripts/image_postprocess.py` | (no replacement; v1 only) |
| `scripts/generate_prompts.py` | Drive prompts through the AI agent directly |

The v1 scripts intentionally do not go through `safe_base_url`; their
downloaders and HTTP helpers were hardened in place (path-traversal guard,
`--max-bytes`), but new development should target the main `scripts/`
folder.
