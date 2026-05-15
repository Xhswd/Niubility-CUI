#!/usr/bin/env python3
"""Scan a local ComfyUI installation and running API capabilities."""

from __future__ import annotations

import argparse
import json
import os
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from model_inventory import MODEL_EXTENSIONS, MODEL_FOLDERS, build_inventory, find_comfyui_path
from safe_base_url import BaseUrlError, add_base_url_args, resolved_base_url


API_PATHS = {
    "system_stats": "/system_stats",
    "features": "/features",
    "object_info": "/object_info",
    "models": "/models",
    "workflow_templates": "/workflow_templates",
    "queue": "/queue",
    "history": "/history",
}


def fetch_json(base_url: str, path: str, timeout: float) -> tuple[bool, Any]:
    url = base_url.rstrip("/") + path
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            raw = response.read().decode("utf-8")
        return True, json.loads(raw)
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        return False, str(exc)


def count_files(root: Path, extensions: set[str]) -> int:
    if not root.exists():
        return 0
    count = 0
    for path in root.rglob("*"):
        if path.is_file() and path.suffix.lower() in extensions:
            count += 1
    return count


def list_custom_nodes(comfyui_path: Path) -> list[dict[str, Any]]:
    root = comfyui_path / "custom_nodes"
    if not root.exists():
        return []
    nodes = []
    for child in sorted(root.iterdir(), key=lambda p: p.name.lower()):
        if not child.is_dir() or child.name.startswith("."):
            continue
        nodes.append(
            {
                "name": child.name,
                "path": str(child),
                "has_requirements": (child / "requirements.txt").exists(),
                "has_pyproject": (child / "pyproject.toml").exists(),
                "is_manager": child.name.lower() in {"comfyui-manager", "comfyui_manager"},
            }
        )
    return nodes


def summarize_api(base_url: str, timeout: float) -> dict[str, Any]:
    api: dict[str, Any] = {"base_url": base_url, "running": False, "endpoints": {}}
    for name, path in API_PATHS.items():
        ok, payload = fetch_json(base_url, path, timeout)
        api["endpoints"][name] = {"ok": ok}
        if ok:
            api["running"] = True
            if name == "object_info" and isinstance(payload, dict):
                api["endpoints"][name]["node_count"] = len(payload)
                api["node_classes"] = sorted(payload.keys())
            elif name == "workflow_templates" and isinstance(payload, dict):
                api["endpoints"][name]["template_groups"] = len(payload)
            elif name == "models" and isinstance(payload, list):
                api["endpoints"][name]["model_folders"] = payload
            elif name == "system_stats":
                api["system_stats"] = payload
            else:
                api["endpoints"][name]["available"] = True
        else:
            api["endpoints"][name]["error"] = payload
    return api


def build_report(comfyui_path: Path | None, base_url: str, timeout: float, max_depth: int) -> dict[str, Any]:
    report: dict[str, Any] = {
        "comfyui_found": comfyui_path is not None,
        "comfyui_path": str(comfyui_path) if comfyui_path else None,
        "api": summarize_api(base_url, timeout),
    }

    if not comfyui_path:
        return report

    report["custom_nodes"] = list_custom_nodes(comfyui_path)
    report["custom_node_count"] = len(report["custom_nodes"])
    report["has_manager"] = any(node["is_manager"] for node in report["custom_nodes"])

    inventory = build_inventory(comfyui_path, max_depth=max_depth)
    report["model_summary"] = {
        "total_count": inventory["total_count"],
        "total_size": inventory["total_size"],
        "categories": {
            name: {
                "exists": category["exists"],
                "count": category["count"],
                "size": category["size"],
            }
            for name, category in inventory["categories"].items()
        },
    }

    workflow_dir = comfyui_path / "user" / "workflows"
    report["saved_workflows"] = {
        "path": str(workflow_dir),
        "count": count_files(workflow_dir, {".json"}),
    }
    report["model_folder_types"] = MODEL_FOLDERS
    report["model_extensions"] = sorted(MODEL_EXTENSIONS)
    return report


def print_text(report: dict[str, Any]) -> None:
    print("ComfyUI Capability Scan")
    print(f"ComfyUI found: {report['comfyui_found']}")
    if report.get("comfyui_path"):
        print(f"Path: {report['comfyui_path']}")
    api = report["api"]
    print(f"API: {'running' if api['running'] else 'not reachable'} ({api['base_url']})")

    system = api.get("system_stats", {})
    devices = system.get("devices") or system.get("system", {}).get("devices") or []
    if devices:
        for device in devices:
            name = device.get("name", "unknown device")
            vram_total = device.get("vram_total")
            print(f"Device: {name}" + (f" ({vram_total} VRAM bytes)" if vram_total else ""))

    object_info = api["endpoints"].get("object_info", {})
    if object_info.get("ok"):
        print(f"Node classes from API: {object_info.get('node_count', 0)}")

    if "custom_node_count" in report:
        print(f"Custom nodes: {report['custom_node_count']} (manager: {report['has_manager']})")
    if "model_summary" in report:
        summary = report["model_summary"]
        print(f"Models: {summary['total_count']} files, {summary['total_size']}")
        for name, category in summary["categories"].items():
            if category["count"]:
                print(f"  - {name}: {category['count']} files, {category['size']}")
    if "saved_workflows" in report:
        print(f"Saved workflows: {report['saved_workflows']['count']}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--comfyui-path", help="Path to ComfyUI root")
    add_base_url_args(parser, help_text="ComfyUI API base URL.")
    parser.add_argument("--timeout", type=float, default=2.0, help="API timeout in seconds")
    parser.add_argument("--max-depth", type=int, default=4, help="Model scan depth")
    parser.add_argument("--json", action="store_true", help="Print JSON")
    args = parser.parse_args()

    try:
        base_url = resolved_base_url(args)
    except BaseUrlError as exc:
        print(str(exc))
        return 2

    comfyui_path = find_comfyui_path(args.comfyui_path)
    report = build_report(comfyui_path, base_url, args.timeout, args.max_depth)
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print_text(report)
    return 0 if report["comfyui_found"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
