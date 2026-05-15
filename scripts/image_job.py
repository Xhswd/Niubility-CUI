#!/usr/bin/env python3
"""Prepare, validate, and optionally run an image-oriented ComfyUI job."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from model_inventory import build_inventory, find_comfyui_path
from report_style import bullet, kv, section, title
from safe_base_url import BaseUrlError, add_base_url_args, resolved_base_url
from workflow_analyzer import analyze
from workflow_catalog import collect_workflows


FAMILY_ALIASES = {
    "text": "txt2img",
    "txt": "txt2img",
    "txt2img": "txt2img",
    "image": "img2img",
    "img2img": "img2img",
    "inpaint": "inpainting",
    "inpainting": "inpainting",
    "control": "controlnet",
    "controlnet": "controlnet",
    "upscale": "upscale",
    "product": "ecommerce_product",
    "ecommerce": "ecommerce_product",
    "ecommerce_product": "ecommerce_product",
    "model": "ecommerce_model",
    "ecommerce_model": "ecommerce_model",
    "background": "ecommerce_background_replace",
    "bg": "ecommerce_background_replace",
    "tryon": "ecommerce_tryon",
    "virtual_tryon": "ecommerce_tryon",
}


PROMPT_OPTIONAL_FAMILIES = {"upscale"}


def validate_output_name(name: str) -> str:
    if not name:
        raise ValueError("Output name must not be empty.")
    path = Path(name)
    if path.is_absolute() or name in {".", ".."} or "/" in name or "\\" in name or ".." in path.parts:
        raise ValueError("Output name must be a plain filename without path separators.")
    return name


def choose_family(task: str, requested: str | None) -> str:
    if requested:
        return FAMILY_ALIASES.get(requested.lower(), requested)
    lowered = task.lower()
    rules = [
        ("ecommerce_tryon", ("tryon", "试穿", "换衣")),
        ("ecommerce_model", ("模特", "model photo", "fashion model")),
        ("ecommerce_background_replace", ("换背景", "replace background", "background replacement", "replace bg", "change background")),
        ("ecommerce_product", ("商品", "product", "白底", "电商")),
        ("inpainting", ("局部", "重绘", "inpaint", "mask")),
        ("controlnet", ("controlnet", "姿势", "pose", "线稿", "depth")),
        ("upscale", ("放大", "upscale", "高清")),
        ("img2img", ("图生图", "img2img", "source image")),
    ]
    for family, markers in rules:
        if any(marker in lowered for marker in markers):
            return family
    return "txt2img"


def default_positive_for_family(family: str) -> str | None:
    if family == "upscale":
        return "high quality, sharp, detailed image"
    return None


def choose_template(family: str, explicit_template: str | None, comfyui_path: Path | None) -> Path:
    if explicit_template:
        path = Path(explicit_template).expanduser().resolve()
        if not path.exists():
            raise FileNotFoundError(f"Template not found: {path}")
        return path

    legacy_dir = Path(__file__).resolve().parent.parent / "references" / "comfyui-assistant-v1" / "workflows"
    workflows = collect_workflows(legacy_dir, comfyui_path)
    matches = [item for item in workflows if item["family"] == family and item["ok"]]
    if not matches:
        available = sorted({item["family"] for item in workflows if item["ok"]})
        available_msg = ", ".join(available) if available else "(none)"
        raise ValueError(
            f"No workflow template found for family {family!r}. Available: {available_msg}. "
            f"Next steps: pass --template path/to/workflow.json, or use one of the bundled "
            f"families: references/comfyui-assistant-v1/workflows/*.json."
        )
    return Path(matches[0]["path"])


def choose_model(comfyui_path: Path | None, requested: str | None) -> str:
    if requested:
        return requested
    if not comfyui_path:
        raise ValueError(
            "No model provided and ComfyUI path was not found. "
            "Next steps: pass --comfyui-path /path/to/ComfyUI, set COMFYUI_PATH, "
            "or specify --model <filename> directly."
        )
    inventory = build_inventory(comfyui_path, max_depth=5)
    checkpoints = inventory["categories"].get("checkpoints", {}).get("files", [])
    checkpoints = [item for item in checkpoints if not item.get("suspicious")]
    if not checkpoints:
        raise ValueError(
            "No usable checkpoint models found under models/checkpoints/. "
            "Next steps: drop a .safetensors checkpoint into your ComfyUI "
            "models/checkpoints folder, or pass --model <filename> to use a "
            "specific file from another category."
        )
    preferred = sorted(
        checkpoints,
        key=lambda item: (
            0 if item["family"] in {"sdxl", "sd15"} else 1,
            item["relative_path"].lower(),
        ),
    )
    return preferred[0]["relative_path"]


def run_command(command: list[str]) -> tuple[int, str]:
    completed = subprocess.run(command, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)
    return completed.returncode, completed.stdout


def prepare_workflow(args: argparse.Namespace, template: Path, model: str, ready_path: Path) -> tuple[int, str]:
    command = [
        sys.executable,
        str(Path(__file__).resolve().parent / "workflow_prepare.py"),
        str(template),
        "--output",
        str(ready_path),
        "--model",
        model,
    ]
    optional_pairs = [
        ("--positive", args.positive or args.prompt),
        ("--negative", args.negative),
        ("--input-image", args.input_image),
        ("--mask-image", args.mask_image),
        ("--controlnet", args.controlnet),
        ("--lora", args.lora),
        ("--vae", args.vae),
        ("--sampler", args.sampler),
        ("--scheduler", args.scheduler),
    ]
    for flag, value in optional_pairs:
        if value:
            command.extend([flag, value])
    numeric_pairs = [
        ("--seed", args.seed),
        ("--steps", args.steps),
        ("--cfg", args.cfg),
        ("--denoise", args.denoise),
        ("--width", args.width),
        ("--height", args.height),
        ("--batch-size", args.batch_size),
    ]
    for flag, value in numeric_pairs:
        if value is not None:
            command.extend([flag, str(value)])
    return run_command(command)


def run_workflow(args: argparse.Namespace, ready_path: Path, output_dir: Path, report_path: Path) -> tuple[int, str]:
    command = [
        sys.executable,
        str(Path(__file__).resolve().parent / "workflow_runner.py"),
        str(ready_path),
        "--base-url",
        args.base_url,
        "--download-dir",
        str(output_dir),
        "--report",
        str(report_path),
    ]
    if args.no_wait:
        command.append("--no-wait")
    return run_command(command)


def print_report(report: dict[str, Any], run_report: Path | None = None) -> None:
    title("ComfyUI Image Job")
    kv("Status", report["status"])
    kv("Family", report["family"])
    kv("Model", report["model"])
    kv("Template", report["template"])
    kv("Workflow", report["ready_workflow"])
    if run_report:
        kv("Run report", run_report)

    if report.get("analysis_findings"):
        section("Notes")
        for item in report["analysis_findings"]:
            bullet(f"{item['type']}: {item['message']}")
    else:
        section("Notes")
        bullet("Prepared workflow passed validation.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", nargs="*", help="Natural-language image task")
    parser.add_argument("--family", help="Workflow family, e.g. txt2img, img2img, ecommerce_product")
    parser.add_argument("--template", help="Explicit workflow template path")
    parser.add_argument("--comfyui-path", help="Path to ComfyUI root")
    add_base_url_args(parser)
    parser.add_argument("--output-dir", default="image_job_outputs")
    parser.add_argument("--name", default="image_job", help="Base name for generated files")
    parser.add_argument("--model", help="Checkpoint filename")
    parser.add_argument("--positive", help="Positive prompt")
    parser.add_argument("--prompt", help="Alias for --positive")
    parser.add_argument("--negative", default="blurry, low quality, distorted")
    parser.add_argument("--input-image")
    parser.add_argument("--mask-image")
    parser.add_argument("--controlnet")
    parser.add_argument("--lora")
    parser.add_argument("--vae")
    parser.add_argument("--seed", type=int)
    parser.add_argument("--steps", type=int)
    parser.add_argument("--cfg", type=float)
    parser.add_argument("--denoise", type=float)
    parser.add_argument("--width", type=int)
    parser.add_argument("--height", type=int)
    parser.add_argument("--batch-size", type=int)
    parser.add_argument("--sampler")
    parser.add_argument("--scheduler")
    parser.add_argument("--run", action="store_true", help="Submit the prepared workflow to ComfyUI")
    parser.add_argument("--no-wait", action="store_true", help="Submit and return immediately when --run is set")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    task = " ".join(args.task).strip()
    family = choose_family(task or args.positive or args.prompt or "", args.family)
    positive = args.positive or args.prompt
    if not positive and task:
        args.prompt = task
        positive = task
    if not positive and family in PROMPT_OPTIONAL_FAMILIES:
        args.prompt = default_positive_for_family(family)
        positive = args.prompt
    if not positive:
        print("Provide a task text or --positive prompt.")
        return 2

    try:
        base_url = resolved_base_url(args)
    except BaseUrlError as exc:
        print(str(exc))
        return 2
    args.base_url = base_url

    comfyui_path = find_comfyui_path(args.comfyui_path)
    try:
        output_name = validate_output_name(args.name)
        template = choose_template(family, args.template, comfyui_path)
        model = choose_model(comfyui_path, args.model)
    except (FileNotFoundError, ValueError) as exc:
        print(f"Failed to plan image job: {exc}")
        return 2

    output_dir = Path(args.output_dir).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    ready_path = output_dir / f"{output_name}.workflow.json"
    run_report = output_dir / f"{output_name}.run.json"

    prepare_code, prepare_output = prepare_workflow(args, template, model, ready_path)
    if prepare_code != 0:
        print(prepare_output)
        return prepare_code

    analysis = analyze(ready_path, comfyui_path, args.base_url, timeout=2.0)
    report: dict[str, Any] = {
        "task": task,
        "family": family,
        "template": str(template),
        "model": model,
        "ready_workflow": str(ready_path),
        "analysis_findings": analysis["findings"],
        "can_save": False,
        "can_run": False,
        "ran": False,
    }

    blocking_types = {"unresolved_placeholders"}
    blocking = [
        item
        for item in analysis["findings"]
        if item["severity"] == "error" or item["type"] in blocking_types
    ]
    if blocking:
        report["status"] = "validation_failed"
        if args.json:
            print(json.dumps(report, indent=2, ensure_ascii=False))
        else:
            title("ComfyUI Image Job")
            kv("Status", report["status"])
            kv("Workflow", ready_path)
            section("Validation Failed")
            for item in blocking:
                bullet(f"{item['type']}: {item['message']}")
        return 1

    api_unreachable = any(item["type"] == "api_unreachable" for item in analysis["findings"])
    report["can_save"] = True
    report["can_run"] = not api_unreachable
    if args.run and api_unreachable:
        report["status"] = "preflight_failed"
        report["preflight_blocker"] = "ComfyUI API is not reachable; prepared workflow was saved but not run."
        if args.json:
            print(json.dumps(report, indent=2, ensure_ascii=False))
        else:
            title("ComfyUI Image Job")
            kv("Status", report["status"])
            kv("Workflow", ready_path)
            section("Blocker")
            bullet(report["preflight_blocker"])
        return 1

    if args.run:
        run_code, run_output = run_workflow(args, ready_path, output_dir, run_report)
        report["ran"] = True
        report["run_report"] = str(run_report)
        report["run_output"] = run_output
        report["status"] = "run_completed" if run_code == 0 else "run_failed"
        if run_code != 0:
            if args.json:
                print(json.dumps(report, indent=2, ensure_ascii=False))
            else:
                print(run_output)
            return run_code
    else:
        report["status"] = "prepared"

    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print_report(report, run_report if args.run else None)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
