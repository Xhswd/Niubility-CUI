# Changelog

All notable changes to Niubility-CUI.

## [Unreleased]

### Added
- `safe_base_url` helper enforcing loopback-only `--base-url` policy across every script. Non-loopback hosts require `--allow-remote-api`.
- `--inputs` flag on `interaction_plan.py`: pass JSON of known inputs and matching checkpoints are auto-marked completed.
- `--compact` flag on `preflight_report.py`: trims the JSON output to the fields an AI agent actually needs, plus a counts-only `analysis_summary`.
- `AI Calling Guide` section in `SKILL.md` documenting the recommended script-call sequence, skip rules, and `--inputs` keys.
- Per-file download cap (`--max-download-bytes`, default 1 GiB) on `workflow_runner.py`; outputs stream into `.part` files and atomically rename on success.
- Subfolder-aware filename layout in `workflow_runner.download_outputs`: ComfyUI outputs from different subfolders no longer overwrite each other.
- Legacy `references/comfyui-assistant-v1/scripts/download_model.py` and `lora_manager.py` accept `--max-bytes` and forward it to `wget --quota`, `curl --max-filesize`, and the urllib fallback.
- `README.md` (English) and `README.zh-CN.md` (中文) describing install paths for Claude Code / Codex CLI / Continue, a 5-minute quick start, env-var config, and the safety model.
- `LICENSE` (MIT).
- 15-test `unittest` suite covering path traversal rejection, family inference, JSON validation, `--inputs` auto-skip, and `--compact` output shape.

### Changed
- `workflow_runner.wait_for_history` now waits for `status.completed is True` or a terminal `status_str` (`success` / `error` / `failed` / `interrupted`) before returning. Previously it returned as soon as the prompt id appeared in history, sometimes before ComfyUI had finished executing.
- `workflow_prepare` generates KSampler seeds in `0..2**32-1` to match the range ComfyUI's stock sampler nodes accept.
- `compat_recommender.FAMILY_REQUIREMENTS` now lists video and audio entries so missing-requirements checks no longer silently fall back to txt2img defaults.
- `workflow_analyzer.fetch_object_info` returns a `(node_classes, detail)` tuple so callers can distinguish connect failures from HTTP errors, JSON decode failures, and unexpected payload shapes; the `api_unreachable` finding now carries a `detail` field.
- `preflight_report.infer_family` falls back to `inspect_workflow` for `--workflow` as well as `--template` when neither `--task` nor `--family` is given.
- `download_model.py` pre-validates filenames through `safe_output_path` *before* invoking any downloader, so a malicious repo listing cannot escape the output directory through huggingface-cli.

### Fixed
- Path traversal in output names (`image_job.py`, `batch_runner.py` jobs reject names containing `/`, `\`, `..`, or absolute paths).
- Friendly error messages with concrete "Next steps:" hints across `image_job`, `compat_recommender`, `workflow_analyzer`, and `model_inventory`.

[Unreleased]: https://github.com/Xhswd/Niubility-CUI/compare/HEAD...HEAD
