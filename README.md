# Niubility-CUI

> A ComfyUI workflow assistant designed for AI coding agents (Claude Code, Cursor, Codex CLI, Continue, etc.) — not a standalone CLI tool.

**This repository is a Skill**, a folder of scripts plus a `SKILL.md` that an AI agent loads when the user asks for help with ComfyUI. The agent reads `SKILL.md`, decides which script to call, asks the user for missing inputs at the right checkpoints, and only then runs workflows / downloads models / edits files.

中文说明：[README.zh-CN.md](README.zh-CN.md)

---

## What this skill does

- **Route** a natural-language ComfyUI request ("生成白底商品图", "fix this broken workflow") to the right working mode.
- **Scan** local ComfyUI for installed models, custom nodes, API status, and saved workflows.
- **Analyze** workflow JSON for missing nodes, missing models, unresolved placeholders, and broken links.
- **Prepare** workflow templates with prompts, models, seed, sampler, and size filled in.
- **Run** the prepared workflow against a local ComfyUI API and download outputs.
- **Repair** broken workflows with conservative patch suggestions and never overwrites originals by default.
- **Batch** image jobs from a JSON plan with smoke-test and dry-run modes.
- **Export** Python or JavaScript clients for calling a workflow programmatically.

The full mode reference and interaction model live in [`SKILL.md`](SKILL.md).

---

## Install

Drop the repository into the place your AI coding agent looks for skills:

### Claude Code

```bash
mkdir -p ~/.claude/skills
git clone https://github.com/Xhswd/Niubility-CUI ~/.claude/skills/niubility-cui
```

After cloning, Claude Code picks up the skill on next start; trigger it by mentioning ComfyUI (`"帮我用 ComfyUI 生成 X"`, `"check this workflow"`, etc.).

### Codex CLI / Continue / other agents

The folder structure is self-contained. Point your agent's skill / instruction loader at this directory. The only entry the agent needs to read is `SKILL.md`.

### Standalone (manual)

You can also call the scripts directly. Every script supports `--help` and `--json`:

```bash
git clone https://github.com/Xhswd/Niubility-CUI
cd Niubility-CUI
python3 scripts/scan_capabilities.py --json
```

---

## 5-minute quick start

```bash
# 1. Confirm the skill sees your local ComfyUI:
python3 scripts/scan_capabilities.py

# 2. Ask which models/workflows match a task:
python3 scripts/compat_recommender.py "white-background product photo of a red sneaker"

# 3. Build a runnable preflight report before doing anything destructive:
python3 scripts/preflight_report.py \
    "white-background product photo of a red sneaker" \
    --template references/comfyui-assistant-v1/workflows/txt2img.json \
    --model sd_xl_base_1.0.safetensors \
    --positive "red sneaker, white background, studio lighting" \
    --compact --json

# 4. Submit the prepared workflow when you are happy:
python3 scripts/workflow_runner.py prepared_workflow.json --download-dir ./outputs
```

When invoked through an AI agent, steps 1-4 happen automatically and pause at the checkpoints declared in `SKILL.md`.

---

## Configuration

These environment variables are honored as defaults; CLI flags always win:

| Variable | Used for | Default |
|---|---|---|
| `COMFYUI_BASE_URL` | ComfyUI API URL | `http://127.0.0.1:8188` |
| `COMFYUI_PATH` | ComfyUI install root | autodetected (`~/ComfyUI`, `/workspace/ComfyUI`, `/opt/ComfyUI`, cwd) |

---

## Safety model

This skill is meant to be **non-destructive by default**. The conventions:

- **No remote API by default.** `--base-url` must resolve to `127.0.0.1`/`::1`/`localhost` unless `--allow-remote-api` is passed. This blocks SSRF / metadata-service probing when running unfamiliar batch plans.
- **No file overwrite by default.** Workflow patches go to a new file; `workflow_patch.py` and `workflow_prepare.py` write to `--output`, never edit the original.
- **No path traversal.** Output names with `..`, `/`, `\`, or absolute paths are rejected.
- **No unbounded downloads.** `workflow_runner.py` caps each output file at `--max-download-bytes` (default 1 GiB) and streams to a `.part` file before atomic rename.
- **Interaction checkpoints.** Before running a workflow, starting a batch, downloading a model, or installing a custom node, the agent is expected to surface the planned action and wait for user approval. See `## Interaction Model` and `## AI Calling Guide` in `SKILL.md`.

---

## Repo layout

```
SKILL.md                            # Entry point an AI agent reads
README.md / README.zh-CN.md         # This file
LICENSE                             # MIT
scripts/                            # All the runnable helpers
  task_router.py
  interaction_plan.py
  scan_capabilities.py
  compat_recommender.py
  preflight_report.py
  workflow_analyzer.py
  workflow_prepare.py
  workflow_patch.py
  workflow_runner.py
  workflow_repair_plan.py
  workflow_catalog.py
  image_job.py
  batch_runner.py
  api_exporter.py
  model_inventory.py
  node_inventory.py
  manager_helper.py
  safe_base_url.py                  # Shared SSRF guard
  workflow_io.py / report_style.py  # Internal helpers
tests/                              # unittest suite for the highest-risk paths
references/
  modes/                            # Mode reference docs loaded on demand
  comfyui-assistant-v1/             # Legacy v1 image-generation assistant
                                    # (kept for txt2img/img2img/e-commerce flows)
```

---

## Development checks

```bash
python3 -m py_compile scripts/*.py
python3 -m unittest discover -s tests
```

The 15 tests cover the highest-risk behavior: path traversal rejection, family inference, JSON validation, compact preflight output, interaction_plan auto-skip, and graceful failure on malformed input.

---

## License

[MIT](LICENSE).
