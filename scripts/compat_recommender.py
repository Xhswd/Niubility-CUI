#!/usr/bin/env python3
"""Recommend compatible local models and workflows for a ComfyUI task."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

from image_job import choose_family
from model_inventory import build_inventory, find_comfyui_path
from report_style import bullet, bullets, kv, section, title
from workflow_catalog import collect_workflows


FAMILY_MODEL_PREFERENCES = {
    "txt2img": ("sdxl", "sd15", "flux", "sd3", "qwen-image"),
    "txt2img_lora": ("sdxl", "sd15"),
    "img2img": ("sdxl", "sd15", "flux", "sd3"),
    "inpainting": ("sdxl", "sd15"),
    "controlnet": ("sdxl", "sd15"),
    "upscale": ("unknown", "sdxl", "sd15"),
    "ecommerce_product": ("sdxl", "flux", "sd15"),
    "ecommerce_model": ("sdxl", "flux", "sd15"),
    "ecommerce_background_replace": ("sdxl", "sd15", "flux"),
    "ecommerce_tryon": ("sdxl", "sd15"),
    "video": ("wan", "hunyuan", "ltx-video"),
    "audio": ("audio",),
}

FAMILY_REQUIREMENTS = {
    "txt2img": {"models": ("checkpoints",), "inputs": ("positive prompt", "negative prompt")},
    "txt2img_lora": {"models": ("checkpoints", "loras"), "inputs": ("positive prompt", "negative prompt")},
    "img2img": {"models": ("checkpoints",), "inputs": ("positive prompt", "input image")},
    "inpainting": {"models": ("checkpoints",), "inputs": ("positive prompt", "input image", "mask image")},
    "controlnet": {"models": ("checkpoints", "controlnet"), "inputs": ("positive prompt", "control image")},
    "upscale": {"models": ("checkpoints",), "inputs": ("input image",)},
    "ecommerce_product": {"models": ("checkpoints",), "inputs": ("product prompt or product image",)},
    "ecommerce_model": {"models": ("checkpoints",), "inputs": ("garment/model prompt or image",)},
    "ecommerce_background_replace": {"models": ("checkpoints",), "inputs": ("source image", "background intent")},
    "ecommerce_tryon": {"models": ("checkpoints",), "inputs": ("garment image", "model image or model prompt")},
    "video": {
        "models": ("diffusion_models", "checkpoints"),
        "inputs": ("prompt or source image", "duration", "aspect ratio"),
    },
    "audio": {
        "models": ("audio_encoders",),
        "inputs": ("prompt or source audio", "duration", "output format"),
    },
}

TASK_KEYWORDS = (
    ("ecommerce", ("商品", "电商", "product", "sku", "white background", "白底")),
    ("portrait", ("人像", "模特", "model", "portrait", "fashion")),
    ("anime", ("二次元", "动漫", "anime", "manga", "anything")),
    ("realistic", ("写实", "照片", "realistic", "photo", "photoreal")),
    ("video", ("视频", "video", "wan", "hunyuan")),
    ("upscale", ("放大", "upscale", "高清")),
)

MODEL_NAME_HINTS = {
    "ecommerce": ("real", "juggernaut", "sdxl", "flux", "product", "photo"),
    "portrait": ("real", "portrait", "juggernaut", "sdxl", "dreamshaper"),
    "anime": ("anime", "anything", "counterfeit", "meina", "animagine"),
    "realistic": ("real", "photo", "juggernaut", "epicrealism", "realistic"),
    "video": ("wan", "hunyuan", "ltx"),
    "upscale": ("upscale", "real-esrgan", "realesrgan", "4x"),
}


def task_tags(text: str) -> set[str]:
    lowered = text.lower()
    tags = set()
    for tag, keywords in TASK_KEYWORDS:
        if any(keyword.lower() in lowered for keyword in keywords):
            tags.add(tag)
    return tags


def score_model(item: dict[str, Any], family: str, tags: set[str]) -> int:
    score = 0
    preferred = FAMILY_MODEL_PREFERENCES.get(family, ())
    model_family = item.get("family", "unknown")
    if model_family in preferred:
        score += max(1, 20 - preferred.index(model_family) * 3)
    if item.get("suspicious"):
        score -= 50

    name = (item.get("relative_path") or item.get("name") or "").lower()
    for tag in tags:
        if any(hint in name for hint in MODEL_NAME_HINTS.get(tag, ())):
            score += 8
    if re.search(r"(base|refiner|preview)", name):
        score += 1
    return score


def collect_model_candidates(inventory: dict[str, Any], family: str, tags: set[str], limit: int) -> list[dict[str, Any]]:
    requirements = FAMILY_REQUIREMENTS.get(family, FAMILY_REQUIREMENTS["txt2img"])
    primary_categories = requirements["models"]
    primary = "checkpoints" if "checkpoints" in primary_categories else primary_categories[0]
    files = inventory["categories"].get(primary, {}).get("files", [])
    candidates = []
    for item in files:
        scored = {**item, "category": primary, "score": score_model(item, family, tags)}
        if scored["score"] > -20:
            candidates.append(scored)
    candidates.sort(key=lambda item: (-item["score"], item["relative_path"].lower()))
    return candidates[:limit]


def collect_workflow_candidates(
    comfyui_path: Path | None,
    family: str,
    limit: int,
) -> list[dict[str, Any]]:
    legacy_dir = Path(__file__).resolve().parent.parent / "references" / "comfyui-assistant-v1" / "workflows"
    workflows = collect_workflows(legacy_dir, comfyui_path)
    exact = [item for item in workflows if item["ok"] and item["family"] == family]
    fallback = [item for item in workflows if item["ok"] and item["family"] != family]
    ordered = exact + fallback
    return ordered[:limit]


def missing_requirements(inventory: dict[str, Any] | None, family: str) -> list[dict[str, Any]]:
    if not inventory:
        return [{
            "type": "comfyui_path",
            "message": (
                "ComfyUI path was not found; model availability is unknown. "
                "Pass --comfyui-path /path/to/ComfyUI or set the COMFYUI_PATH env var."
            ),
        }]
    requirements = FAMILY_REQUIREMENTS.get(family, FAMILY_REQUIREMENTS["txt2img"])
    missing = []
    for category in requirements["models"]:
        payload = inventory["categories"].get(category)
        if not payload or payload["count"] == 0:
            missing.append(
                {
                    "type": "model_category",
                    "category": category,
                    "message": f"No local files found in models/{category}.",
                }
            )
    return missing


def compatibility_warnings(model: dict[str, Any] | None, workflow: dict[str, Any] | None, family: str) -> list[dict[str, str]]:
    warnings = []
    if model:
        preferred = FAMILY_MODEL_PREFERENCES.get(family, ())
        model_family = model.get("family", "unknown")
        if preferred and model_family not in preferred and model_family != "unknown":
            warnings.append(
                {
                    "type": "model_family_low_match",
                    "message": (
                        f"Top local model family {model_family!r} is not a preferred family for {family!r}. "
                        "Ask the user before using it."
                    ),
                }
            )
        if model.get("score", 0) <= 0:
            warnings.append(
                {
                    "type": "low_model_score",
                    "message": "Top local model has a low compatibility score; present it as a fallback, not a confident recommendation.",
                }
            )
    if workflow and workflow.get("family") != family:
        warnings.append(
            {
                "type": "workflow_family_fallback",
                "message": f"Top workflow is {workflow.get('family')!r}, not requested family {family!r}.",
            }
        )
    return warnings


def build_report(args: argparse.Namespace) -> dict[str, Any]:
    task = " ".join(args.task).strip()
    family = choose_family(task, args.family)
    tags = task_tags(task)
    comfyui_path = find_comfyui_path(args.comfyui_path)
    inventory = build_inventory(comfyui_path, max_depth=args.max_depth) if comfyui_path else None
    model_candidates = collect_model_candidates(inventory, family, tags, args.limit) if inventory else []
    workflow_candidates = collect_workflow_candidates(comfyui_path, family, args.limit)
    missing = missing_requirements(inventory, family)

    recommended_model = model_candidates[0] if model_candidates else None
    recommended_workflow = workflow_candidates[0] if workflow_candidates else None
    warnings = compatibility_warnings(recommended_model, recommended_workflow, family)
    return {
        "task": task,
        "family": family,
        "tags": sorted(tags),
        "comfyui_path": str(comfyui_path) if comfyui_path else None,
        "required_inputs": list(FAMILY_REQUIREMENTS.get(family, FAMILY_REQUIREMENTS["txt2img"])["inputs"]),
        "required_model_categories": list(FAMILY_REQUIREMENTS.get(family, FAMILY_REQUIREMENTS["txt2img"])["models"]),
        "model_candidates": model_candidates,
        "workflow_candidates": workflow_candidates,
        "missing_requirements": missing,
        "compatibility_warnings": warnings,
        "recommended": {
            "model": recommended_model,
            "workflow": recommended_workflow,
            "can_prepare": bool(recommended_model and recommended_workflow and not missing),
        },
    }


def print_text(report: dict[str, Any]) -> None:
    title("ComfyUI Compatibility")
    kv("Family", report["family"])
    if report["tags"]:
        kv("Task tags", ", ".join(report["tags"]))

    section("Requirements")
    bullet("Inputs: " + ", ".join(report["required_inputs"]))
    bullet("Models: " + ", ".join(report["required_model_categories"]))

    if report["missing_requirements"]:
        section("Missing Requirements")
        for item in report["missing_requirements"]:
            bullet(item["message"])
    if report["compatibility_warnings"]:
        section("Compatibility Notes")
        for item in report["compatibility_warnings"]:
            bullet(item["message"])

    section("Model Candidates")
    bullets(
        (
            f"{item['relative_path']} ({item['family']}, score {item['score']}, {item['size']})"
            for item in report["model_candidates"]
        )
    )

    section("Workflow Candidates")
    if not report["workflow_candidates"]:
        bullet("none")
    for item in report["workflow_candidates"]:
        marker = "recommended" if report["recommended"]["workflow"] == item else "candidate"
        bullet(f"{item['name']} [{item['family']}, {item['source']}, {marker}]")
        print(f"  {item['path']}")

    section("Recommendation")
    if report["recommended"]["can_prepare"]:
        bullet("Ready to prepare after user confirms model, workflow, and prompts.")
    else:
        bullet("Resolve missing requirements before preparing.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", nargs="*", help="Natural-language task")
    parser.add_argument("--family", help="Override inferred workflow family")
    parser.add_argument("--comfyui-path", help="Path to ComfyUI root")
    parser.add_argument("--max-depth", type=int, default=5)
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    if not args.task and not args.family:
        print("Provide a task or --family.")
        return 2
    report = build_report(args)
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print_text(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
