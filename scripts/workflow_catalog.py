#!/usr/bin/env python3
"""Catalog workflow templates and saved ComfyUI workflows."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from model_inventory import find_comfyui_path
from workflow_analyzer import find_string_placeholders, load_workflow, normalize_nodes


def infer_family(path: Path, node_classes: set[str]) -> str:
    name = path.stem.lower()
    if "tryon" in name:
        return "ecommerce_tryon"
    if "ecommerce" in name and "bg" in name:
        return "ecommerce_background_replace"
    if "ecommerce" in name and "model" in name:
        return "ecommerce_model"
    if "ecommerce" in name or "product" in name:
        return "ecommerce_product"
    if "controlnet" in name:
        return "controlnet"
    if "inpaint" in name:
        return "inpainting"
    if "upscale" in name:
        return "upscale"
    if "img2img" in name:
        return "img2img"
    if "lora" in name:
        return "txt2img_lora"

    if "SetLatentNoiseMask" in node_classes or "LoadImageMask" in node_classes:
        return "inpainting"
    if "LatentUpscale" in node_classes or "ImageScale" in node_classes or "UpscaleModelLoader" in node_classes:
        return "upscale"
    if "ControlNetApply" in node_classes or "ControlNetLoader" in node_classes:
        return "controlnet"
    if "LoadImage" in node_classes and "VAEEncode" in node_classes:
        return "img2img"
    if "LoraLoader" in node_classes and "EmptyLatentImage" in node_classes:
        return "txt2img_lora"
    if "KSampler" in node_classes and "EmptyLatentImage" in node_classes:
        return "txt2img"
    return "unknown"


def inspect_workflow(path: Path, source: str) -> dict[str, Any]:
    try:
        workflow = load_workflow(path)
        workflow_format, nodes = normalize_nodes(workflow)
        node_classes = {node["class_type"] for node in nodes if node.get("class_type")}
        placeholders = find_string_placeholders(nodes)
        return {
            "path": str(path),
            "name": path.stem,
            "source": source,
            "format": workflow_format,
            "family": infer_family(path, node_classes),
            "node_count": len(nodes),
            "node_classes": sorted(node_classes),
            "placeholder_count": len(placeholders),
            "ok": workflow_format != "unknown",
        }
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        return {
            "path": str(path),
            "name": path.stem,
            "source": source,
            "format": "unknown",
            "family": "unknown",
            "node_count": 0,
            "node_classes": [],
            "placeholder_count": 0,
            "ok": False,
            "error": str(exc),
        }


def collect_workflows(legacy_dir: Path | None, comfyui_path: Path | None) -> list[dict[str, Any]]:
    workflows = []
    if legacy_dir and legacy_dir.exists():
        for path in sorted(legacy_dir.glob("*.json"), key=lambda p: p.name.lower()):
            workflows.append(inspect_workflow(path, "legacy_template"))

    if comfyui_path:
        user_dir = comfyui_path / "user" / "workflows"
        if user_dir.exists():
            for path in sorted(user_dir.glob("*.json"), key=lambda p: p.name.lower()):
                workflows.append(inspect_workflow(path, "user_workflow"))
    return workflows


def print_text(workflows: list[dict[str, Any]]) -> None:
    if not workflows:
        print("No workflows found.")
        return
    for item in workflows:
        status = "ok" if item["ok"] else "invalid"
        print(
            f"- {item['name']} [{item['source']}] "
            f"{item['family']} {item['format']} {status} "
            f"nodes={item['node_count']} placeholders={item['placeholder_count']}"
        )
        print(f"  {item['path']}")
        if item.get("error"):
            print(f"  error: {item['error']}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--comfyui-path", help="Path to ComfyUI root")
    parser.add_argument("--legacy-dir", help="Directory containing bundled workflow templates")
    parser.add_argument("--family", help="Filter by inferred family")
    parser.add_argument("--json", action="store_true", help="Print JSON")
    args = parser.parse_args()

    script_dir = Path(__file__).resolve().parent
    default_legacy = script_dir.parent / "references" / "comfyui-assistant-v1" / "workflows"
    legacy_dir = Path(args.legacy_dir).expanduser().resolve() if args.legacy_dir else default_legacy
    comfyui_path = find_comfyui_path(args.comfyui_path)

    workflows = collect_workflows(legacy_dir, comfyui_path)
    if args.family:
        workflows = [item for item in workflows if item["family"] == args.family]

    if args.json:
        print(json.dumps({"workflows": workflows}, indent=2, ensure_ascii=False))
    else:
        print_text(workflows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
