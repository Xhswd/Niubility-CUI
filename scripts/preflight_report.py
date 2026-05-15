#!/usr/bin/env python3
"""Build a user-facing preflight report before running a ComfyUI workflow."""

from __future__ import annotations

import argparse
import json
from types import SimpleNamespace
from pathlib import Path
from typing import Any

from image_job import choose_family, default_positive_for_family
from model_inventory import find_comfyui_path
from report_style import bullet, kv, section, state, title
from safe_base_url import BaseUrlError, add_base_url_args, resolved_base_url
from workflow_analyzer import analyze, analyze_workflow
from workflow_catalog import inspect_workflow
from workflow_prepare import load_workflow as load_api_workflow, prepare as prepare_workflow


BLOCKING_FINDING_TYPES = {
    "workflow_format",
    "missing_nodes",
    "missing_models",
    "broken_links",
    "unresolved_placeholders",
}


def summarize_findings(findings: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    blockers = []
    warnings = []
    for item in findings:
        if item["severity"] == "error" or item["type"] in BLOCKING_FINDING_TYPES:
            blockers.append(item)
        else:
            warnings.append(item)
    return blockers, warnings


def infer_workflow_path(args: argparse.Namespace) -> Path | None:
    candidate = args.workflow or args.template
    if not candidate:
        return None
    path = Path(candidate).expanduser().resolve()
    if not path.exists():
        raise FileNotFoundError(f"Workflow/template not found: {path}")
    return path


def infer_family(args: argparse.Namespace, workflow_path: Path | None) -> str:
    task = " ".join(args.task).strip()
    if args.family:
        return choose_family(task, args.family)
    if task:
        return choose_family(task, None)
    if workflow_path:
        source = "template" if args.template else "workflow"
        inspected = inspect_workflow(workflow_path, source)
        if inspected["ok"] and inspected["family"] != "unknown":
            return inspected["family"]
    return choose_family(args.positive or args.prompt or "", None)


def prepare_args_for_template(args: argparse.Namespace, family: str) -> SimpleNamespace:
    positive = args.positive or args.prompt or default_positive_for_family(family)
    return SimpleNamespace(
        model=args.model,
        lora=args.lora,
        vae=args.vae,
        controlnet=args.controlnet,
        positive=positive,
        negative=args.negative,
        input_image=args.input_image,
        mask_image=args.mask_image,
        seed=args.seed,
        steps=args.steps,
        cfg=args.cfg,
        sampler=args.sampler,
        scheduler=args.scheduler,
        denoise=args.denoise,
        width=args.width,
        height=args.height,
        batch_size=args.batch_size,
    )


def analyze_preflight_workflow(
    args: argparse.Namespace,
    family: str,
    workflow_path: Path,
    comfyui_path: Path | None,
) -> dict[str, Any]:
    base_url = None if args.no_api else args.base_url
    if args.template:
        workflow = prepare_workflow(load_api_workflow(workflow_path), prepare_args_for_template(args, family))
        return analyze_workflow(
            workflow=workflow,
            workflow_path=f"{workflow_path} (prepared preview)",
            comfyui_path=comfyui_path,
            base_url=base_url,
            timeout=args.timeout,
        )
    return analyze(
        workflow_path=workflow_path,
        comfyui_path=comfyui_path,
        base_url=base_url,
        timeout=args.timeout,
    )


def build_report(args: argparse.Namespace) -> dict[str, Any]:
    task = " ".join(args.task).strip()
    comfyui_path = find_comfyui_path(args.comfyui_path)
    workflow_path = infer_workflow_path(args)
    family = infer_family(args, workflow_path)

    analysis = None
    blockers: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    missing_user_inputs = []
    if workflow_path:
        analysis = analyze_preflight_workflow(args, family, workflow_path, comfyui_path)
        blockers, warnings = summarize_findings(analysis["findings"])
    else:
        missing_user_inputs.append("workflow or template path")

    if family in {"txt2img", "txt2img_lora", "ecommerce_product", "ecommerce_model"} and not (args.positive or args.prompt):
        missing_user_inputs.append("positive prompt or subject")
    if family in {"img2img", "inpainting", "controlnet", "upscale", "ecommerce_background_replace"} and not args.input_image:
        missing_user_inputs.append("input image")
    if family == "inpainting" and not args.mask_image:
        missing_user_inputs.append("mask image")
    if family == "controlnet" and not args.controlnet:
        missing_user_inputs.append("ControlNet model")
    if family == "ecommerce_tryon":
        if not args.garment_image:
            missing_user_inputs.append("garment image")
        if not args.input_image:
            missing_user_inputs.append("model image or model prompt")

    planned_actions = []
    if args.run:
        planned_actions.append("run_workflow")
    else:
        planned_actions.append("save_or_prepare_workflow")
    if args.output:
        planned_actions.append("write_report")

    api_unreachable = any(item["type"] == "api_unreachable" for item in warnings)
    can_save = bool(workflow_path) and not blockers and not missing_user_inputs
    can_run = can_save and not api_unreachable
    first_option = "Run now" if can_run else "Start ComfyUI or fix blockers before running"
    second_option = "Save prepared workflow only" if can_save else "Prepare/fix workflow first"
    return {
        "task": task,
        "family": family,
        "comfyui_path": str(comfyui_path) if comfyui_path else None,
        "api_base_url": args.base_url,
        "workflow": str(workflow_path) if workflow_path else None,
        "model": args.model,
        "prompts": {
            "positive": args.positive or args.prompt or default_positive_for_family(family),
            "negative": args.negative,
        },
        "inputs": {
            "input_image": args.input_image,
            "mask_image": args.mask_image,
            "garment_image": args.garment_image,
            "controlnet": args.controlnet,
        },
        "settings": {
            "width": args.width,
            "height": args.height,
            "batch_size": args.batch_size,
            "steps": args.steps,
            "cfg": args.cfg,
            "seed": args.seed,
            "output_dir": args.output_dir,
        },
        "analysis": analysis,
        "blockers": blockers,
        "warnings": warnings,
        "missing_user_inputs": missing_user_inputs,
        "planned_actions": planned_actions,
        "user_confirmation_required": bool(planned_actions),
        "can_save": can_save,
        "can_run": can_run,
        "recommended_next_options": [
            first_option,
            second_option,
            "Change settings",
            "Cancel",
        ],
    }


def print_text(report: dict[str, Any]) -> None:
    title("ComfyUI Preflight")
    kv("Status", "ready" if report["can_run"] else "needs attention")
    kv("Can save", state(report["can_save"], "yes", "no"))
    kv("Can run", state(report["can_run"], "yes", "no"))
    kv("Family", report["family"])
    if report["task"]:
        kv("Task", report["task"])
    kv("Workflow", report["workflow"])
    kv("Model", report["model"])
    kv("Output dir", report["settings"]["output_dir"])

    if report["missing_user_inputs"]:
        section("Missing Inputs")
        for item in report["missing_user_inputs"]:
            bullet(item)
    if report["blockers"]:
        section("Blockers")
        for item in report["blockers"]:
            bullet(f"{item['type']}: {item['message']}")
    if report["warnings"]:
        section("Warnings")
        for item in report["warnings"]:
            bullet(f"{item['type']}: {item['message']}")
    if not report["missing_user_inputs"] and not report["blockers"] and not report["warnings"]:
        section("Checks")
        bullet("No blocking issues found.")

    section("Planned Actions")
    for item in report["planned_actions"]:
        bullet(item)
    section("Next Options")
    for item in report["recommended_next_options"]:
        bullet(item)


def compact_report(report: dict[str, Any]) -> dict[str, Any]:
    analysis = report.get("analysis") or {}
    findings = analysis.get("findings") or []
    summary = {
        "findings_total": len(findings),
        "blockers": len(report.get("blockers") or []),
        "warnings": len(report.get("warnings") or []),
        "node_count": analysis.get("node_count"),
        "missing_node_classes": len(analysis.get("missing_nodes") or []),
        "missing_models": sum(
            1
            for item in (analysis.get("model_references") or [])
            if item.get("exists") is False and not item.get("is_placeholder")
        ),
        "string_placeholders": len(analysis.get("string_placeholders") or []),
        "broken_links": len(analysis.get("broken_links") or []),
    }
    return {
        "task": report.get("task"),
        "family": report.get("family"),
        "workflow": report.get("workflow"),
        "model": report.get("model"),
        "can_save": report.get("can_save"),
        "can_run": report.get("can_run"),
        "missing_user_inputs": report.get("missing_user_inputs", []),
        "blockers": report.get("blockers", []),
        "warnings": report.get("warnings", []),
        "planned_actions": report.get("planned_actions", []),
        "recommended_next_options": report.get("recommended_next_options", []),
        "user_confirmation_required": report.get("user_confirmation_required"),
        "analysis_summary": summary,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", nargs="*", help="Natural-language task")
    parser.add_argument("--family", help="Workflow family")
    parser.add_argument("--workflow", help="Prepared workflow JSON")
    parser.add_argument("--template", help="Template workflow JSON")
    parser.add_argument("--comfyui-path", help="Path to ComfyUI root")
    add_base_url_args(parser)
    parser.add_argument("--no-api", action="store_true")
    parser.add_argument("--timeout", type=float, default=2.0)
    parser.add_argument("--model")
    parser.add_argument("--positive")
    parser.add_argument("--prompt")
    parser.add_argument("--negative", default="blurry, low quality, distorted")
    parser.add_argument("--input-image")
    parser.add_argument("--mask-image")
    parser.add_argument("--garment-image")
    parser.add_argument("--controlnet")
    parser.add_argument("--lora")
    parser.add_argument("--vae")
    parser.add_argument("--width", type=int)
    parser.add_argument("--height", type=int)
    parser.add_argument("--batch-size", type=int)
    parser.add_argument("--steps", type=int)
    parser.add_argument("--cfg", type=float)
    parser.add_argument("--denoise", type=float)
    parser.add_argument("--sampler")
    parser.add_argument("--scheduler")
    parser.add_argument("--seed", type=int)
    parser.add_argument("--output-dir")
    parser.add_argument("--run", action="store_true", help="Mark run_workflow as the planned action")
    parser.add_argument("--output", help="Optional JSON report path to write")
    parser.add_argument("--json", action="store_true")
    parser.add_argument(
        "--compact",
        action="store_true",
        help="Trim the report to status, blockers, missing inputs, and a short analysis summary.",
    )
    args = parser.parse_args()

    if not args.no_api:
        try:
            args.base_url = resolved_base_url(args)
        except BaseUrlError as exc:
            print(str(exc))
            return 2

    try:
        report = build_report(args)
    except FileNotFoundError as exc:
        print(str(exc))
        return 2
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"Failed to build preflight report: {exc}")
        return 2

    output_report = compact_report(report) if args.compact else report

    if args.output:
        output = Path(args.output).expanduser().resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(
            json.dumps(output_report, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    if args.json:
        print(json.dumps(output_report, indent=2, ensure_ascii=False))
    else:
        print_text(report)
    ok = report["can_run"] if args.run else report["can_save"]
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
