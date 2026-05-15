---
name: comfyui-workflow-assistant
description: Use this skill when the user wants help with ComfyUI workflows, including image/video/audio/3D generation, workflow diagnosis and repair, model and custom node management, batch production, API export, or turning a creative/business goal into a runnable ComfyUI workflow.
---

# ComfyUI Workflow Assistant

This skill turns ComfyUI into an interactive workflow assistant. The primary entry point is still the user's goal in natural language, but the assistant must keep the user in the loop before choosing models/workflows, downloading assets, editing files, or running long jobs.

## Core Positioning

ComfyUI is a node-based generative workflow engine. Treat it as a system for planning, diagnosing, running, and productizing reusable workflows, not only as a prompt-to-image UI.

The previous image-generation assistant has been preserved at `references/comfyui-assistant-v1/` with its scripts and workflow templates. Load `references/comfyui-assistant-v1/SKILL.md` only when the task needs the legacy detailed flow for txt2img, img2img, inpainting, ControlNet, upscale, LoRA, prompt generation, or e-commerce image generation.

The assistant should help users:

- Convert goals into ComfyUI workflows.
- Inspect local ComfyUI capabilities before recommending a path.
- Diagnose and repair imported or failing workflows.
- Manage models, custom nodes, templates, queues, and output assets.
- Export workflows for API, batch, or production use.

## Interaction Model

Default to an interactive flow. Use chat questions or a TUI-style selector when available. Keep each question small, usually 2-4 options plus a free-text path.

Every task must include at least one user checkpoint before any of these actions:

- Running a ComfyUI workflow.
- Downloading models or custom nodes.
- Installing or updating dependencies.
- Modifying workflow files.
- Starting a long batch job.
- Choosing among multiple valid model/workflow strategies.

Prefer this order:

1. Understand the user's goal and classify the mode.
2. Run `scripts/interaction_plan.py` for the request when the next checkpoint is not obvious.
3. Ask for the minimum missing user intent before scanning or executing.
4. Scan the local environment when execution, diagnosis, or model/node choices depend on local state.
5. For generation/editing tasks, run `scripts/compat_recommender.py` to produce local model/workflow choices.
6. Present a short recommendation with 2-4 concrete choices.
7. Confirm the selected model/workflow/settings before run, install, download, or file edits.
8. Run `scripts/preflight_report.py` before workflow execution, batch execution, or file generation.
9. Execute or produce the requested artifact.
10. Show concise results, next actions, and unresolved risks.

If the user already gave a precise task, do not show a broad menu. Instead, summarize the inferred plan and ask for the next high-impact choice, such as model, workflow, prompt details, output size, or "run now vs prepare only".

Do not silently skip interaction because the request seems obvious. For generation tasks, always confirm the final prompt/settings before running. For diagnosis tasks, always ask before applying repairs. For management tasks, always ask before downloads or installs.

Good interaction checkpoints:

- "I found three compatible checkpoints. Which one should I use?"
- "This workflow is missing two custom nodes. Install through ComfyUI Manager, report only, or patch around them?"
- "Use fast preview settings or quality settings?"
- "Run this workflow now, or only save the prepared workflow?"
- "Patch a new copy or overwrite the original workflow?"

If the assistant is uncertain whether a confirmation checkpoint has been satisfied, treat it as not satisfied and ask.

## AI Calling Guide

This skill is driven by an AI assistant calling the scripts in `scripts/`. To
keep latency and context use low, follow this calling pattern instead of
running every script on every request.

### Default minimum path

1. `task_router.py "<request>" --json` — routes the request to a mode. Skip
   only when the user has already chosen a mode or named a specific script.
2. `interaction_plan.py "<request>" --inputs '<already known JSON>' --json` —
   returns the next user-facing question. Pass everything you already know
   (family, prompt, model, workflow path, input_image, mask_image, etc.) so
   that satisfied checkpoints are auto-skipped.
3. Ask the user only what the `next_checkpoint.question` asks for, then call
   `interaction_plan.py` again with `--state <last_state>` and the updated
   `--inputs`.
4. When the next checkpoint requires capability data, call
   `compat_recommender.py "<request>" --json` once and reuse its output.
5. Before any of these actions, always call `preflight_report.py --compact
   --json`: run_workflow, write_file, install_node, download_model,
   start_batch, overwrite_file. Use `--compact` so the AI receives only the
   blockers, warnings, and final can_save/can_run flags instead of full
   workflow analysis.

### When to skip steps

- Skip `scan_capabilities.py` if `compat_recommender.py` or
  `preflight_report.py` already runs — they call `model_inventory` and
  `node_inventory` internally.
- Skip `interaction_plan.py` if the user has already approved a concrete
  action this turn; do not re-ask the same checkpoint.
- Skip `task_router.py` if the diagnosis is `workflow_diagnosis` and the user
  already provided a workflow path (jump straight to `workflow_analyzer.py`).

### Inputs you can pass to `interaction_plan.py --inputs`

Use these keys when the user has already supplied the information. Any of
them in the JSON will auto-satisfy the corresponding checkpoint:

- Image: `family`, `task_type`, `prompt`, `positive`, `input_image`,
  `mask_image`, `garment_image`, `model`, `workflow`, `template`,
  `prompt_reviewed`, `preflight_reviewed`.
- Diagnosis: `workflow`, `error_log`, `findings_reviewed`,
  `repair_confirmed`.
- Management: `management_scope`, `change_confirmed`.
- Batch: `batch_plan`, `smoke_test_passed`.
- API export: `language`, `output_dir`.
- Video / audio / 3D: `source_type`, `audio_scope`, `scope_3d`,
  `preflight_reviewed`.
- Environment scan: `scan_depth`.

### Output mode rules

- For AI consumption, always pass `--json`. For preflight specifically, prefer
  `--compact --json` unless you need the full analysis to answer the user.
- `compact` output is stable: `status`, `family`, `can_save`, `can_run`,
  `blockers`, `warnings`, `missing_user_inputs`, `planned_actions`,
  `recommended_next_options`, `analysis_summary`.
- The full report (without `--compact`) is appropriate when the AI is asked
  "why" something is blocked — it contains per-node references and per-link
  details.

### Confirmations are still required

`--inputs` and `--compact` reduce friction, but they do not remove the user
checkpoints listed under "Interaction Model". A pre-approved `--inputs` set
does not authorize destructive or external-side-effect actions; always
present the next checkpoint's options to the user before executing
`blocks_actions`.

## Task Router

Classify the request into one primary mode. If multiple modes apply, complete the blocking mode first.

Use `scripts/task_router.py` for ambiguous requests or when you want a repeatable routing record. When it returns a reference file, load that file before executing the mode. For image generation/editing, it intentionally points to the preserved v1 assistant flow.

Use `scripts/interaction_plan.py` immediately after routing when you need a repeatable record of the next user-facing question. Pass `--state` after a checkpoint is completed to get the next checkpoint.

For ambiguous requests, start with this compact menu:

1. Generate or edit images
2. Generate or edit video/audio/3D
3. Diagnose or repair a workflow
4. Manage models/custom nodes
5. Batch production or API export

If the user selects a broad category, ask one mode-specific follow-up before doing heavy work.

### 1. Environment And Capability Scan

Use when the user asks what their ComfyUI can do, when a task depends on installed assets, or before executing workflows.

Interaction checkpoints:

- If the ComfyUI path is unknown and multiple candidates are found, ask which path to use.
- If the server is installed but not running, ask before starting it.
- If model folders are large, summarize categories first, then ask whether to list detailed files.

Scan for:

- ComfyUI path and server status.
- Local API availability, usually `http://127.0.0.1:8188`.
- GPU, VRAM, Python, and device info from `/system_stats`.
- Built-in and custom node definitions from `/object_info`.
- Available model folders and model files.
- Workflow templates from `/workflow_templates`.
- ComfyUI Manager presence, if available.

Output:

- ComfyUI status.
- Installed capability summary.
- Missing requirements for the requested task.
- Recommended next action.

### 2. Image Generation And Editing

Use for txt2img, img2img, inpainting, outpainting, ControlNet, upscaling, reference image, relighting, background removal, e-commerce images, product images, and style transfer.

Minimum inputs:

- User goal or subject.
- Input image path when required.
- Desired output type, if not obvious.

Decision points:

- Local model vs API node.
- Fast preview vs quality output.
- Text-only, image-guided, mask-guided, or structure-guided workflow.
- Whether to use LoRA, ControlNet, IP-Adapter, or other custom nodes if installed.

Required interaction sequence:

1. Confirm image task type if it is not explicit:
   - Text to image
   - Image to image
   - Inpainting or ControlNet
   - Upscale/post-process
   - E-commerce/product/model/try-on
2. Ask for required inputs:
   - prompt or subject
   - input image path
   - mask image path
   - product/garment/model image path
   - target aspect ratio, size, or count when relevant
3. Scan local capabilities and list only compatible model/workflow candidates.
4. Use `scripts/compat_recommender.py` to rank local model/workflow candidates and identify missing requirements.
5. Ask the user to choose the model/workflow when there is more than one reasonable option.
6. Generate or draft positive/negative prompts, then show them to the user for approval or edits.
7. Run `scripts/preflight_report.py` and show the final run summary:
   - model
   - workflow/template
   - prompt summary
   - image size/count
   - output directory
   - whether files will be edited
   - blockers and warnings
8. Ask whether to run now or save the prepared workflow only.

For e-commerce tasks, always ask the scene before prompt finalization:

- white-background product image
- lifestyle product image
- luxury/product display
- flat lay
- studio model
- outdoor/street model
- background replacement
- virtual try-on

When the task needs the older detailed image flow, load `references/comfyui-assistant-v1/SKILL.md` and follow its model/function/workflow/prompt review checkpoints.

### 3. Video Workflows

Use for text-to-video, image-to-video, first/last-frame video, reference-to-video, video extension, video slicing, frame extraction, and video saving.

Minimum inputs:

- Source prompt or image/video path.
- Desired duration, aspect ratio, and motion direction if relevant.

Decision points:

- Local video model vs API node.
- Single image-to-video vs controlled multi-frame workflow.
- Whether audio should be preserved or generated.

Required interaction sequence:

1. Ask for source type: text prompt, image, video, first/last frame, or existing workflow.
2. Ask for duration, aspect ratio, motion style, and output format when missing.
3. Present compatible local workflows/models or explain missing requirements.
4. Confirm the selected workflow and whether to run now.

### 4. Audio Workflows

Use for text-to-music, video-to-music, audio loading, audio merging, volume adjustment, EQ, or attaching audio to generated video.

Minimum inputs:

- Audio/video path or music prompt.
- Desired duration, style, and output format if relevant.

Decision points:

- Local audio model vs API node.
- Generate new audio or process existing audio.

Required interaction sequence:

1. Ask whether to generate new audio, process existing audio, or attach audio to video.
2. Ask for duration, style, source path, and output format when missing.
3. Confirm the workflow and run/save choice.

### 5. 3D Workflows

Use for 3D model loading, previewing, rendering, export, animation preview, image-to-3D, or 3D-assisted image/video workflows.

Minimum inputs:

- 3D file path or generation goal.
- Target output: preview image, video, mesh export, or downstream conditioning.

Decision points:

- Load/preview existing asset vs generate new asset.
- Export format such as GLB, OBJ, or STL.
- Whether the 3D output should drive an image/video workflow.

Required interaction sequence:

1. Ask whether the user wants preview/render/export/generation/downstream conditioning.
2. Ask for source file path or generation goal.
3. Ask for output format or target downstream workflow.
4. Confirm before running generation or exporting files.

### 6. Workflow Diagnosis And Repair

Use when the user provides a workflow, error log, broken node graph, missing node warning, missing model warning, or asks how a workflow works.

Interaction checkpoints:

- Ask for the workflow path or error log if missing.
- After analysis, present findings first.
- Ask before installing nodes, downloading models, patching JSON, or overwriting files.
- Prefer writing repaired copies; overwrite only after explicit user approval.

Inspect:

- Workflow JSON format and node graph structure.
- Missing node classes compared with `/object_info`.
- Missing model files and expected model directories.
- Broken links, unresolved placeholders, invalid inputs, or incompatible model families.
- VRAM risks and known heavy nodes.

Output:

- Findings ordered by severity.
- Exact missing nodes/models where possible.
- Repair plan.
- Ask before modifying workflow files.

### 7. Model And Node Management

Use when the user asks to install, organize, find, compare, or validate models/custom nodes.

Interaction checkpoints:

- Scan first, then show current state before recommending changes.
- Ask which model family or node package to manage if ambiguous.
- Ask before downloading, moving, deleting, installing, updating, or enabling anything.
- Explain source and expected install directory before a download.

Model categories:

- checkpoints
- diffusion_models
- loras
- vae
- clip
- text_encoders
- clip_vision
- controlnet
- upscale_models
- embeddings
- audio, video, and 3D model folders when present

Node management:

- Detect installed custom nodes.
- Detect missing custom nodes from imported workflows.
- Prefer ComfyUI Manager when available.
- Explain security risk before installing untrusted nodes.

### 8. Batch Production

Use for SKU batches, prompt grids, seed sweeps, multi-size outputs, multi-scene outputs, model comparisons, or repeated workflow runs.

Plan before running:

- Input list.
- Variant dimensions.
- Output naming convention.
- Resume/retry behavior.
- Where results and logs will be saved.

Required interaction sequence:

1. Present the batch plan summary.
2. Ask for confirmation of count, naming, output directory, and retry behavior.
3. Ask whether to run a one-item smoke test before the full batch.
4. Run `scripts/preflight_report.py` for the base workflow/settings.
5. Run the full batch only after explicit approval.

### 9. API Export And Productionization

Use when the user wants to call ComfyUI from code, expose a workflow as a service, create a batch script, or integrate with another app.

Support:

- Export API-format workflow.
- Generate Python or JavaScript client code.
- Upload input images/masks.
- Submit workflow to `/prompt`.
- Watch `/ws` or poll `/history/{prompt_id}`.
- Retrieve outputs through `/view`.
- Handle queue, interrupt, retry, and output archival.

Required interaction sequence:

1. Ask target language or integration style when missing: Python, JavaScript, CLI, service wrapper, or batch runner.
2. Ask whether the export should be minimal, production-ready, or commented.
3. Confirm output directory and whether to generate files.

## TUI Design

When intent is unclear, use a small task menu:

1. Generate or edit images
2. Generate or edit video/audio/3D
3. Diagnose or repair a workflow
4. Manage models or custom nodes
5. Batch run or export API

Inside a mode, present only mode-specific choices. Keep choices to four or fewer when possible. Always allow a free-text "Other" path when the choice list may be incomplete.

For image generation, do not jump straight from a prompt to execution. The user should see and approve the chosen model/workflow and final prompt/settings.

For repairs and management, the TUI should separate "report only" from "make changes". Never hide an install, download, or overwrite action inside a generic "continue" option.

## Capability-First Rules

Before recommending a workflow that depends on local assets, verify capability instead of assuming it:

- Query ComfyUI APIs if the server is running.
- Inspect model directories if the server is down.
- Use workflow templates when they match the task.
- Prefer installed compatible models before suggesting downloads.
- Prefer diagnosing missing requirements before asking users to install broadly.

## Available Tool Scripts

Use these scripts before writing ad hoc shell or Python for the same job.

- `scripts/interaction_plan.py`: route a request into an explicit checkpoint state machine and return the next user question/options.
- `scripts/compat_recommender.py`: recommend compatible local models and workflows for an image/workflow family, with missing requirements.
- `scripts/preflight_report.py`: build a user-facing run/file-generation report with blockers, warnings, missing inputs, and confirmation options.
- `scripts/scan_capabilities.py`: detect ComfyUI path, server status, API features, models, templates, and nodes.
- `scripts/manager_helper.py`: detect ComfyUI Manager and suggest likely custom-node packages for missing node classes.
- `scripts/workflow_analyzer.py`: parse workflow JSON, explain graph structure, detect missing nodes/models, and report repair options.
- `scripts/workflow_repair_plan.py`: combine workflow findings, local model candidates, and Manager suggestions into a repair plan.
- `scripts/model_inventory.py`: inventory local model folders with size, type, likely family, and expected ComfyUI directory.
- `scripts/node_inventory.py`: inspect installed custom nodes and compare workflow-required node classes with the running API.
- `scripts/workflow_runner.py`: submit API-format workflows, poll completion, collect output URLs, and optionally download outputs.
- `scripts/workflow_prepare.py`: fill common model, prompt, seed, sampler, and size fields in API-format workflow templates.
- `scripts/workflow_patch.py`: patch placeholders or specific node inputs into a new API-format workflow file without editing the original.
- `scripts/workflow_catalog.py`: list bundled templates and saved user workflows with inferred family, format, node count, and placeholder count.
- `scripts/image_job.py`: prepare, validate, and optionally run an image-oriented workflow from a natural-language task.
- `scripts/batch_runner.py`: run multiple image jobs from a JSON plan and write a batch report.
- `scripts/api_exporter.py`: generate minimal Python and JavaScript clients for running API-format workflows.
- `scripts/task_router.py`: route a natural-language request to the most likely task mode and next scripts.

Mode references:

- `references/modes/environment_scan.md`
- `references/modes/image_generation_editing.md`
- `references/modes/workflow_diagnosis.md`
- `references/modes/api_export.md`
- `references/modes/batch_production.md`
- `references/modes/model_node_management.md`
- `references/modes/video_audio_3d.md`
- `references/comfyui-assistant-v1/SKILL.md` for detailed legacy image generation and e-commerce image flow, loaded through image mode when needed

Examples:

```bash
python3 scripts/scan_capabilities.py --comfyui-path /path/to/ComfyUI
python3 scripts/interaction_plan.py "生成白底商品图"
python3 scripts/compat_recommender.py "生成白底商品图" --comfyui-path /path/to/ComfyUI
python3 scripts/preflight_report.py "生成白底商品图" --workflow ready.json --model model.safetensors --positive "..." --output-dir ./outputs
python3 scripts/model_inventory.py --comfyui-path /path/to/ComfyUI --files
python3 scripts/workflow_analyzer.py /path/to/workflow.json --comfyui-path /path/to/ComfyUI
python3 scripts/workflow_repair_plan.py /path/to/workflow.json --comfyui-path /path/to/ComfyUI
python3 scripts/node_inventory.py --comfyui-path /path/to/ComfyUI --workflow /path/to/workflow.json
python3 scripts/manager_helper.py --comfyui-path /path/to/ComfyUI --workflow /path/to/workflow.json
python3 scripts/workflow_catalog.py --comfyui-path /path/to/ComfyUI --family txt2img
python3 scripts/workflow_prepare.py template.json --output ready.json --model model.safetensors --positive "..." --negative "..."
python3 scripts/workflow_patch.py broken.json --output fixed.json --model model.safetensors --set 3.seed=123
python3 scripts/image_job.py "white background product photo of a red sneaker" --comfyui-path /path/to/ComfyUI --output-dir ./job
python3 scripts/batch_runner.py batch_plan.json --output-dir ./batch
python3 scripts/workflow_runner.py /path/to/workflow_api.json --download-dir ./outputs --report ./run.json
python3 scripts/api_exporter.py /path/to/workflow_api.json --language both --output-dir ./api-client
python3 scripts/task_router.py "帮我检查这个 workflow 缺什么"
```

## Failure Handling

If ComfyUI is not installed, report that clearly and offer install guidance.

If ComfyUI is installed but not running, ask before starting it.

If a workflow fails:

- Capture the exact error.
- Identify whether the cause is missing node, missing model, invalid input, API failure, VRAM, or execution interruption.
- Give the smallest next repair step.

If automatic repair could overwrite user files, write a new copy unless the user explicitly approves editing the original.

## Output Style

For diagnosis, lead with findings and file/node references.

For generation, lead with the output path, workflow used, and important parameters.

For management tasks, lead with current state and recommended action.

For API export, lead with generated files, endpoint assumptions, and how to run the example.
