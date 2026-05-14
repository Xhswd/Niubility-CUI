# ComfyUI Workflow Assistant Skill

This skill helps an assistant plan, inspect, prepare, repair, and run ComfyUI workflows with explicit user checkpoints before risky actions such as downloads, installs, overwrites, long runs, or batch production.

## What It Provides

- Interactive task routing for image, video, audio, 3D, workflow diagnosis, model management, batch, and API export work.
- Capability scans for local ComfyUI installs, models, custom nodes, API status, and saved workflows.
- Workflow analysis for API/UI JSON, missing nodes, missing models, unresolved placeholders, and broken links.
- Template preparation for common parameters such as model, prompt, seed, sampler, size, LoRA, VAE, ControlNet, and input images.
- Preflight reports that preview prepared templates before execution.
- API client export for Python and JavaScript.
- Batch execution helpers for repeated image jobs.

## Common Commands

```bash
python scripts/task_router.py "帮我检查这个 workflow 缺什么"
python scripts/scan_capabilities.py --comfyui-path /path/to/ComfyUI
python scripts/workflow_analyzer.py workflow_api.json --comfyui-path /path/to/ComfyUI
python scripts/compat_recommender.py "生成白底商品图" --comfyui-path /path/to/ComfyUI
python scripts/preflight_report.py "cat" --template references/comfyui-assistant-v1/workflows/txt2img.json --model model.safetensors --positive "cat"
python scripts/image_job.py --family upscale --template references/comfyui-assistant-v1/workflows/upscale.json --model model.safetensors --input-image input.png
python scripts/api_exporter.py workflow_api.json --language both --output-dir ./api-client
```

Use `--json` on the scripts when another tool needs stable machine-readable output.

## Safety Model

The skill is designed to ask for confirmation before:

- Running workflows or long batches.
- Downloading models or custom nodes.
- Installing or updating dependencies.
- Modifying workflow files.
- Overwriting user-owned artifacts.
- Choosing among multiple valid workflow/model strategies.

Prepared or repaired workflows should be written as new files unless the user explicitly approves overwriting the original.

## Development Checks

Run the lightweight regression suite before pushing changes:

```bash
python -m py_compile scripts/*.py
python -m unittest discover -s tests
```

The tests cover the highest-risk behavior:

- Template preflight analyzes the prepared workflow instead of raw placeholders.
- Upscale jobs can prepare from an input image without requiring user prompt text.
- Upscale recommendations match the bundled workflow's checkpoint dependency.
- Exported Python clients unwrap `{"prompt": ...}` workflow payloads before submission.
- API export and workflow patching reject non-workflow JSON instead of producing misleading files.
- Batch dry runs report invalid jobs as failures.
- Analyzer and preflight commands report malformed JSON without Python tracebacks.
