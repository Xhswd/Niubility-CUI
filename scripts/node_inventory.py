#!/usr/bin/env python3
"""Inspect ComfyUI custom nodes and compare workflow node requirements."""

from __future__ import annotations

import argparse
import json
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from model_inventory import find_comfyui_path
from safe_base_url import BaseUrlError, add_base_url_args, resolved_base_url
from workflow_analyzer import load_workflow, normalize_nodes


def fetch_object_info(base_url: str, timeout: float) -> dict[str, Any] | None:
    try:
        with urllib.request.urlopen(base_url.rstrip("/") + "/object_info", timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
        return payload if isinstance(payload, dict) else None
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError):
        return None


def list_custom_nodes(comfyui_path: Path | None) -> list[dict[str, Any]]:
    if not comfyui_path:
        return []
    root = comfyui_path / "custom_nodes"
    if not root.exists():
        return []
    result = []
    skip_names = {"__pycache__", ".ipynb_checkpoints"}
    for path in sorted(root.iterdir(), key=lambda p: p.name.lower()):
        if not path.is_dir() or path.name.startswith(".") or path.name in skip_names:
            continue
        files = {child.name for child in path.iterdir() if child.is_file()}
        result.append(
            {
                "name": path.name,
                "path": str(path),
                "has_requirements": "requirements.txt" in files,
                "has_install_script": any(name in files for name in ["install.py", "install.sh"]),
                "is_manager": path.name.lower() in {"comfyui-manager", "comfyui_manager"},
            }
        )
    return result


def workflow_required_classes(workflow_path: Path | None) -> list[str]:
    if not workflow_path:
        return []
    workflow = load_workflow(workflow_path)
    _, nodes = normalize_nodes(workflow)
    return sorted({node["class_type"] for node in nodes if node.get("class_type")})


def build_report(
    comfyui_path: Path | None,
    workflow_path: Path | None,
    base_url: str,
    timeout: float,
) -> dict[str, Any]:
    object_info = fetch_object_info(base_url, timeout)
    available_classes = sorted(object_info.keys()) if object_info else []
    required_classes = workflow_required_classes(workflow_path)
    missing_classes = (
        [node_class for node_class in required_classes if node_class not in object_info]
        if object_info is not None
        else []
    )
    custom_nodes = list_custom_nodes(comfyui_path)

    return {
        "comfyui_found": comfyui_path is not None,
        "comfyui_path": str(comfyui_path) if comfyui_path else None,
        "api_reachable": object_info is not None,
        "available_node_class_count": len(available_classes),
        "required_node_classes": required_classes,
        "missing_node_classes": missing_classes,
        "custom_nodes": custom_nodes,
        "custom_node_count": len(custom_nodes),
        "has_manager": any(node["is_manager"] for node in custom_nodes),
    }


def print_text(report: dict[str, Any]) -> None:
    print(f"ComfyUI found: {report['comfyui_found']}")
    if report.get("comfyui_path"):
        print(f"Path: {report['comfyui_path']}")
    print(f"API node info: {'reachable' if report['api_reachable'] else 'not reachable'}")
    if report["api_reachable"]:
        print(f"Available node classes: {report['available_node_class_count']}")
    print(f"Custom nodes: {report['custom_node_count']} (manager: {report['has_manager']})")
    for node in report["custom_nodes"]:
        print(f"- {node['name']}")
    if report["required_node_classes"]:
        print("Workflow required node classes:")
        for node_class in report["required_node_classes"]:
            print(f"- {node_class}")
    if report["missing_node_classes"]:
        print("Missing node classes:")
        for node_class in report["missing_node_classes"]:
            print(f"- {node_class}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--comfyui-path", help="Path to ComfyUI root")
    parser.add_argument("--workflow", help="Optional workflow JSON to compare against running node classes")
    add_base_url_args(parser, help_text="ComfyUI API base URL.")
    parser.add_argument("--timeout", type=float, default=2.0, help="HTTP timeout in seconds")
    parser.add_argument("--json", action="store_true", help="Print JSON")
    args = parser.parse_args()

    try:
        base_url = resolved_base_url(args)
    except BaseUrlError as exc:
        print(str(exc))
        return 2

    comfyui_path = find_comfyui_path(args.comfyui_path)
    workflow_path = Path(args.workflow).expanduser().resolve() if args.workflow else None
    if workflow_path and not workflow_path.exists():
        print(f"Workflow not found: {workflow_path}")
        return 2

    report = build_report(comfyui_path, workflow_path, base_url, args.timeout)
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print_text(report)
    return 0 if report["comfyui_found"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
