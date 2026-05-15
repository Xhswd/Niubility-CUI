#!/usr/bin/env python3
"""Plan the next interactive checkpoint for a ComfyUI assistant task."""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from typing import Any

from task_router import route_task


@dataclass(frozen=True)
class Checkpoint:
    state: str
    question: str
    options: tuple[str, ...]
    blocks_actions: tuple[str, ...] = ()
    needs: tuple[str, ...] = ()
    satisfied_by: tuple[str, ...] = ()


MODE_PLANS: dict[str, tuple[Checkpoint, ...]] = {
    "image_generation_editing": (
        Checkpoint(
            "task_type_confirmed",
            "Confirm the image task type before choosing a workflow.",
            (
                "Text to image",
                "Image to image",
                "Inpainting or ControlNet",
                "Upscale/post-process",
                "E-commerce/product/model/try-on",
            ),
            needs=("image task type",),
            satisfied_by=("family", "task_type"),
        ),
        Checkpoint(
            "inputs_collected",
            "Collect the required visual inputs and output intent.",
            (
                "Prompt/subject only",
                "Source image path",
                "Source image plus mask/control image",
                "Product/garment/model image paths",
            ),
            needs=("prompt or subject", "required image paths", "size/count when relevant"),
            satisfied_by=("prompt", "positive", "input_image", "garment_image"),
        ),
        Checkpoint(
            "model_workflow_selected",
            "Choose from compatible local model and workflow candidates.",
            (
                "Use recommended local candidate",
                "Pick another local model/workflow",
                "Report missing requirements",
                "Search/download after approval",
            ),
            blocks_actions=("download_model", "install_node"),
            needs=("capability scan", "compatible candidates"),
            satisfied_by=("model", "workflow", "template"),
        ),
        Checkpoint(
            "prompt_reviewed",
            "Review positive and negative prompts before preparing the final workflow.",
            (
                "Approve prompts",
                "Edit prompt text",
                "Change style/scene",
                "Regenerate prompts",
            ),
            needs=("positive prompt", "negative prompt"),
            satisfied_by=("prompt_reviewed", "prompt_approved"),
        ),
        Checkpoint(
            "preflight_reviewed",
            "Review the preflight report before running or saving.",
            (
                "Run now",
                "Save prepared workflow only",
                "Change settings",
                "Cancel",
            ),
            blocks_actions=("run_workflow", "overwrite_file", "start_batch"),
            needs=("model", "workflow", "output directory", "risk summary"),
            satisfied_by=("preflight_reviewed", "preflight_approved"),
        ),
    ),
    "workflow_diagnosis": (
        Checkpoint(
            "workflow_received",
            "Ask for the workflow JSON path or the exact error log.",
            ("Workflow JSON path", "Error log text", "Both workflow and log"),
            needs=("workflow path or error log",),
            satisfied_by=("workflow", "error_log"),
        ),
        Checkpoint(
            "findings_reviewed",
            "Present diagnosis findings in severity order before changing anything.",
            ("Report only", "Create repair plan", "Suggest installs/downloads"),
            blocks_actions=("install_node", "download_model", "patch_workflow"),
            needs=("analysis findings",),
            satisfied_by=("findings_reviewed", "analysis_shown"),
        ),
        Checkpoint(
            "repair_confirmed",
            "Confirm the repair action and target file policy.",
            ("Write repaired copy", "Overwrite original", "Install missing nodes", "Download missing models"),
            blocks_actions=("patch_workflow", "overwrite_file", "install_node", "download_model"),
            needs=("repair plan", "target output path"),
            satisfied_by=("repair_confirmed", "repair_approved"),
        ),
    ),
    "model_node_management": (
        Checkpoint(
            "management_scope_confirmed",
            "Confirm the model or node management scope.",
            ("Models", "LoRAs/VAE/ControlNet", "Custom nodes", "Full inventory"),
            needs=("management category",),
            satisfied_by=("management_scope", "management_category"),
        ),
        Checkpoint(
            "change_confirmed",
            "Confirm any filesystem, download, install, or update action.",
            ("Report only", "Download", "Install/update", "Move/organize"),
            blocks_actions=("download_model", "install_node", "move_file", "delete_file"),
            needs=("source", "destination", "expected size or package"),
            satisfied_by=("change_confirmed", "change_approved"),
        ),
    ),
    "batch_production": (
        Checkpoint(
            "batch_plan_reviewed",
            "Review the batch plan before running.",
            ("Run one-item smoke test", "Run full batch", "Change plan", "Save plan only"),
            blocks_actions=("start_batch", "run_workflow"),
            needs=("input list", "variant dimensions", "naming", "output directory", "retry policy"),
            satisfied_by=("batch_plan_reviewed", "batch_plan",),
        ),
        Checkpoint(
            "smoke_test_reviewed",
            "Review the smoke test result before full production.",
            ("Run full batch", "Adjust settings", "Stop"),
            blocks_actions=("start_batch",),
            needs=("smoke test result",),
            satisfied_by=("smoke_test_reviewed", "smoke_test_passed"),
        ),
    ),
    "api_export": (
        Checkpoint(
            "export_scope_confirmed",
            "Confirm the API export target and output style.",
            ("Python client", "JavaScript client", "Both", "Service/batch wrapper"),
            needs=("workflow path", "language or integration style"),
            satisfied_by=("language", "export_language"),
        ),
        Checkpoint(
            "file_generation_confirmed",
            "Confirm output directory before generating export files.",
            ("Generate files", "Show plan only", "Change output directory"),
            blocks_actions=("write_file", "overwrite_file"),
            needs=("output directory", "file list"),
            satisfied_by=("output_dir", "file_generation_approved"),
        ),
    ),
    "video_workflow": (
        Checkpoint(
            "video_scope_confirmed",
            "Confirm the video source type and output intent.",
            ("Text to video", "Image to video", "First/last frame", "Process existing video"),
            needs=("source type", "duration", "aspect ratio", "motion style"),
            satisfied_by=("video_source_type", "source_type"),
        ),
        Checkpoint(
            "video_preflight_reviewed",
            "Review workflow, model, duration, and output settings before running.",
            ("Run now", "Save workflow only", "Change settings"),
            blocks_actions=("run_workflow",),
            needs=("compatible workflow", "model", "duration", "output directory"),
            satisfied_by=("preflight_reviewed", "preflight_approved"),
        ),
    ),
    "audio_workflow": (
        Checkpoint(
            "audio_scope_confirmed",
            "Confirm whether to generate, process, or attach audio.",
            ("Generate new audio", "Process existing audio", "Attach audio to video"),
            needs=("source path or prompt", "duration", "output format"),
            satisfied_by=("audio_scope", "audio_source_type"),
        ),
        Checkpoint(
            "audio_preflight_reviewed",
            "Review audio workflow settings before running.",
            ("Run now", "Save workflow only", "Change settings"),
            blocks_actions=("run_workflow",),
            needs=("workflow", "duration", "output path"),
            satisfied_by=("preflight_reviewed", "preflight_approved"),
        ),
    ),
    "3d_workflow": (
        Checkpoint(
            "3d_scope_confirmed",
            "Confirm the 3D task target.",
            ("Preview/render", "Export mesh", "Generate 3D", "Use 3D as conditioning"),
            needs=("source file or generation goal", "target output"),
            satisfied_by=("threed_scope", "scope_3d", "source_file"),
        ),
        Checkpoint(
            "3d_preflight_reviewed",
            "Review 3D workflow settings before running or exporting.",
            ("Run/export now", "Save workflow only", "Change settings"),
            blocks_actions=("run_workflow", "write_file"),
            needs=("workflow", "output format", "output path"),
            satisfied_by=("preflight_reviewed", "preflight_approved"),
        ),
    ),
    "environment_scan": (
        Checkpoint(
            "scan_scope_confirmed",
            "Confirm how much local environment detail to collect.",
            ("Quick status", "Detailed model inventory", "Node/API capability scan", "Full scan"),
            needs=("scan depth",),
            satisfied_by=("scan_depth", "scan_scope"),
        ),
    ),
}


STATE_ALIASES = {
    "start": "",
    "intent_detected": "",
    "clarify": "",
    "done": "__done__",
    "complete": "__done__",
}


def checkpoint_to_dict(item: Checkpoint) -> dict[str, Any]:
    return {
        "state": item.state,
        "question": item.question,
        "options": list(item.options),
        "blocks_actions": list(item.blocks_actions),
        "needs": list(item.needs),
        "satisfied_by": list(item.satisfied_by),
    }


def _input_satisfies(item: Checkpoint, inputs: dict[str, Any]) -> bool:
    if not item.satisfied_by:
        return False
    for key in item.satisfied_by:
        if key in inputs:
            value = inputs[key]
            if value is None:
                continue
            if isinstance(value, str) and not value.strip():
                continue
            if isinstance(value, (list, tuple, dict)) and len(value) == 0:
                continue
            if value is False:
                continue
            return True
    return False


def build_plan(
    request: str,
    state: str | None,
    inputs: dict[str, Any] | None = None,
) -> dict[str, Any]:
    route = route_task(request)
    mode = route["mode"]
    checkpoints = MODE_PLANS.get(mode, MODE_PLANS["environment_scan"])
    normalized_state = STATE_ALIASES.get((state or "").strip().lower(), state or "")
    inputs = inputs or {}

    completed = []
    next_checkpoint: Checkpoint | None = checkpoints[0]
    if normalized_state == "__done__":
        completed = [item.state for item in checkpoints]
        next_checkpoint = None
    elif normalized_state:
        for index, item in enumerate(checkpoints):
            completed.append(item.state)
            if item.state == normalized_state:
                next_checkpoint = checkpoints[index + 1] if index + 1 < len(checkpoints) else None
                break
        else:
            completed = []
            next_checkpoint = checkpoints[0]

    auto_satisfied: list[str] = []
    if inputs and next_checkpoint is not None:
        cursor_state = next_checkpoint.state
        cursor_index = next(
            (idx for idx, item in enumerate(checkpoints) if item.state == cursor_state),
            None,
        )
        if cursor_index is not None:
            new_next: Checkpoint | None = None
            for item in checkpoints[cursor_index:]:
                if _input_satisfies(item, inputs):
                    auto_satisfied.append(item.state)
                    continue
                new_next = item
                break
            next_checkpoint = new_next

    effective_completed: list[str] = []
    seen: set[str] = set()
    for state_name in list(completed) + auto_satisfied:
        if state_name not in seen:
            effective_completed.append(state_name)
            seen.add(state_name)

    report: dict[str, Any] = {
        "request": request,
        "mode": mode,
        "confidence": route["confidence"],
        "matched_score": route["matched_score"],
        "references": route["references"],
        "next_scripts": route["next_scripts"],
        "completed_states": completed,
        "auto_satisfied_states": auto_satisfied,
        "effective_completed_states": effective_completed,
        "provided_inputs": sorted(inputs.keys()) if inputs else [],
        "all_checkpoints": [checkpoint_to_dict(item) for item in checkpoints],
        "next_checkpoint": checkpoint_to_dict(next_checkpoint) if next_checkpoint else None,
    }
    if next_checkpoint:
        report["instruction"] = "Ask this question or present these options before executing blocked actions."
    else:
        report["instruction"] = "No remaining checkpoints in this mode plan."
    return report


def print_text(report: dict[str, Any]) -> None:
    print(f"Mode: {report['mode']} ({report['confidence']})")
    if report["completed_states"]:
        print("Completed states: " + ", ".join(report["completed_states"]))
    if report.get("auto_satisfied_states"):
        print("Auto-satisfied by inputs: " + ", ".join(report["auto_satisfied_states"]))
    if report.get("provided_inputs"):
        print("Provided inputs: " + ", ".join(report["provided_inputs"]))
    checkpoint = report["next_checkpoint"]
    if not checkpoint:
        print("Next checkpoint: none")
        return
    print(f"Next checkpoint: {checkpoint['state']}")
    print(f"Question: {checkpoint['question']}")
    if checkpoint["needs"]:
        print("Needs:")
        for item in checkpoint["needs"]:
            print(f"- {item}")
    if checkpoint["options"]:
        print("Options:")
        for item in checkpoint["options"]:
            print(f"- {item}")
    if checkpoint["blocks_actions"]:
        print("Do not do these before confirmation:")
        for item in checkpoint["blocks_actions"]:
            print(f"- {item}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("request", nargs="*", help="User request text")
    parser.add_argument("--state", help="Last completed state, e.g. prompt_reviewed")
    parser.add_argument(
        "--inputs",
        help=(
            "JSON object of inputs already collected (e.g. "
            "'{\"family\":\"upscale\",\"input_image\":\"x.png\"}'). "
            "Checkpoints whose satisfied_by keys are present will be auto-marked completed."
        ),
    )
    parser.add_argument("--json", action="store_true", help="Print JSON")
    args = parser.parse_args()

    request = " ".join(args.request).strip()
    if not request:
        print("Provide a request to plan.")
        return 2

    inputs: dict[str, Any] | None = None
    if args.inputs:
        try:
            parsed = json.loads(args.inputs)
        except json.JSONDecodeError as exc:
            print(f"Failed to parse --inputs JSON: {exc}")
            return 2
        if not isinstance(parsed, dict):
            print("--inputs must be a JSON object.")
            return 2
        inputs = parsed

    report = build_plan(request, args.state, inputs)
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print_text(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
