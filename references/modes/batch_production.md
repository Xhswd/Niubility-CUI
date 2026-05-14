# Batch Production Mode

Use this mode for repeated ComfyUI runs: SKU images, prompt grids, seed sweeps, model comparisons, multi-scene assets, multi-size exports, or dataset generation.

## Default Procedure

1. Identify the base workflow.
2. Identify the variant dimensions:
   - prompts
   - seeds
   - input images
   - model choices
   - output sizes
   - scene/style variants
3. Define output naming and output directory.
4. Run a dry plan before execution.
5. Run a one-item smoke test before the full batch when the user wants execution.
6. Use `scripts/workflow_runner.py` for each API-format workflow run and write per-run reports.

For image-oriented batches, prefer:

```bash
python3 scripts/batch_runner.py BATCH_PLAN.json --output-dir OUTPUT_DIR
```

Before any execution, show the dry-run report:

```bash
python3 scripts/batch_runner.py BATCH_PLAN.json \
  --output-dir OUTPUT_DIR \
  --dry-run
```

For a smoke test after user approval:

```bash
python3 scripts/batch_runner.py BATCH_PLAN.json \
  --output-dir OUTPUT_DIR \
  --smoke-test \
  --run
```

Run the full batch only after the dry run and smoke test are acceptable to the user.

Plan shape:

```json
{
  "defaults": {
    "comfyui_path": "/path/to/ComfyUI",
    "family": "ecommerce_product",
    "width": 768,
    "height": 768
  },
  "jobs": [
    {"name": "red_sneaker", "prompt": "white background product photo of a red sneaker"},
    {"name": "blue_sneaker", "prompt": "white background product photo of a blue sneaker"}
  ]
}
```

## Safety Rules

- Do not start a large batch without confirming count, estimated runtime, and output path.
- Prefer a small sample run before the full batch.
- Preserve enough metadata to reproduce each output: prompt, seed, model, workflow path, and prompt_id.
- If `image_job.py` reports `preflight_failed`, stop and ask whether to start ComfyUI, save workflows only, or change settings.
