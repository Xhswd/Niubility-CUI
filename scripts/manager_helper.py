#!/usr/bin/env python3
"""Help diagnose ComfyUI Manager state and suggest custom-node installs."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from model_inventory import find_comfyui_path
from node_inventory import build_report as build_node_report
from safe_base_url import BaseUrlError, add_base_url_args, resolved_base_url


COMMON_NODE_PACKAGES = {
    "ACN_": ("ComfyUI-Advanced-ControlNet", "https://github.com/Kosinkadink/ComfyUI-Advanced-ControlNet"),
    "ADE_": ("ComfyUI-AnimateDiff-Evolved", "https://github.com/Kosinkadink/ComfyUI-AnimateDiff-Evolved"),
    "ApplyIPAdapter": ("ComfyUI_IPAdapter_plus", "https://github.com/cubiq/ComfyUI_IPAdapter_plus"),
    "ControlNetPreprocessor": ("comfyui_controlnet_aux", "https://github.com/Fannovel16/comfyui_controlnet_aux"),
    "CR ": ("ComfyUI_Comfyroll_CustomNodes", "https://github.com/Suzie1/ComfyUI_Comfyroll_CustomNodes"),
    "DWPreprocessor": ("comfyui_controlnet_aux", "https://github.com/Fannovel16/comfyui_controlnet_aux"),
    "FaceDetailer": ("ComfyUI-Impact-Pack", "https://github.com/ltdrdata/ComfyUI-Impact-Pack"),
    "Impact": ("ComfyUI-Impact-Pack", "https://github.com/ltdrdata/ComfyUI-Impact-Pack"),
    "Inspire": ("ComfyUI-Inspire-Pack", "https://github.com/ltdrdata/ComfyUI-Inspire-Pack"),
    "IPAdapter": ("ComfyUI_IPAdapter_plus", "https://github.com/cubiq/ComfyUI_IPAdapter_plus"),
    "KJ": ("ComfyUI-KJNodes", "https://github.com/kijai/ComfyUI-KJNodes"),
    "LayerUtility": ("ComfyUI_LayerStyle", "https://github.com/chflame163/ComfyUI_LayerStyle"),
    "LoadVideo": ("ComfyUI-VideoHelperSuite", "https://github.com/Kosinkadink/ComfyUI-VideoHelperSuite"),
    "Mikey": ("mikey_nodes", "https://github.com/bash-j/mikey_nodes"),
    "PreviewVideo": ("ComfyUI-VideoHelperSuite", "https://github.com/Kosinkadink/ComfyUI-VideoHelperSuite"),
    "ReActor": ("ComfyUI-ReActor", "https://github.com/Gourieff/comfyui-reactor-node"),
    "SaveVideo": ("ComfyUI-VideoHelperSuite", "https://github.com/Kosinkadink/ComfyUI-VideoHelperSuite"),
    "SegmentAnything": ("ComfyUI-segment-anything-2", "https://github.com/kijai/ComfyUI-segment-anything-2"),
    "Ultralytics": ("ComfyUI-Impact-Pack", "https://github.com/ltdrdata/ComfyUI-Impact-Pack"),
    "VHS_": ("ComfyUI-VideoHelperSuite", "https://github.com/Kosinkadink/ComfyUI-VideoHelperSuite"),
    "WAS": ("was-node-suite-comfyui", "https://github.com/WASasquatch/was-node-suite-comfyui"),
}


def manager_path(comfyui_path: Path | None) -> Path | None:
    if not comfyui_path:
        return None
    custom_nodes = comfyui_path / "custom_nodes"
    for name in ("ComfyUI-Manager", "comfyui-manager", "ComfyUI_Manager", "comfyui_manager"):
        path = custom_nodes / name
        if path.exists():
            return path
    return None


def suggest_for_node_class(node_class: str) -> dict[str, str] | None:
    lowered = node_class.lower()
    for marker, (package, url) in COMMON_NODE_PACKAGES.items():
        if marker.lower() in lowered:
            return {"node_class": node_class, "package": package, "url": url, "confidence": "heuristic"}
    return None


def install_hint(comfyui_path: Path | None, suggestion: dict[str, str]) -> str:
    if not comfyui_path:
        return f"Install custom node: {suggestion['url']}"
    target = comfyui_path / "custom_nodes" / suggestion["package"]
    return f"git clone {suggestion['url']} {target}"


def build_report(
    comfyui_path: Path | None,
    workflow_path: Path | None,
    base_url: str,
    timeout: float,
) -> dict[str, Any]:
    node_report = build_node_report(comfyui_path, workflow_path, base_url, timeout)
    path = manager_path(comfyui_path)
    suggestions = []
    for node_class in node_report.get("missing_node_classes", []):
        suggestion = suggest_for_node_class(node_class)
        if suggestion:
            suggestion["install_hint"] = install_hint(comfyui_path, suggestion)
            suggestions.append(suggestion)
        else:
            suggestions.append(
                {
                    "node_class": node_class,
                    "package": None,
                    "url": None,
                    "confidence": "unknown",
                    "install_hint": f"Search ComfyUI Manager for node class: {node_class}",
                }
            )

    return {
        "comfyui_found": comfyui_path is not None,
        "comfyui_path": str(comfyui_path) if comfyui_path else None,
        "manager_found": path is not None,
        "manager_path": str(path) if path else None,
        "manager_install_hint": (
            None
            if path or not comfyui_path
            else f"git clone https://github.com/ltdrdata/ComfyUI-Manager {comfyui_path / 'custom_nodes' / 'ComfyUI-Manager'}"
        ),
        "api_reachable": node_report.get("api_reachable", False),
        "custom_node_count": node_report.get("custom_node_count", 0),
        "missing_node_classes": node_report.get("missing_node_classes", []),
        "suggestions": suggestions,
        "notes": [
            "Suggestions are heuristic. Verify repository trust before installing.",
            "Prefer ComfyUI Manager UI for installation when available.",
        ],
    }


def print_text(report: dict[str, Any]) -> None:
    print(f"ComfyUI found: {report['comfyui_found']}")
    if report.get("comfyui_path"):
        print(f"Path: {report['comfyui_path']}")
    print(f"ComfyUI Manager: {'found' if report['manager_found'] else 'not found'}")
    if report.get("manager_path"):
        print(f"Manager path: {report['manager_path']}")
    if report.get("manager_install_hint"):
        print(f"Manager install hint: {report['manager_install_hint']}")
    print(f"API node info: {'reachable' if report['api_reachable'] else 'not reachable'}")
    print(f"Custom nodes: {report['custom_node_count']}")

    if report["missing_node_classes"]:
        print("Missing node classes:")
        for node_class in report["missing_node_classes"]:
            print(f"- {node_class}")
    if report["suggestions"]:
        print("Install suggestions:")
        for item in report["suggestions"]:
            print(f"- {item['node_class']}: {item.get('package') or 'unknown package'}")
            print(f"  {item['install_hint']}")
    for note in report["notes"]:
        print(f"Note: {note}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--comfyui-path", help="Path to ComfyUI root")
    parser.add_argument("--workflow", help="Optional workflow JSON to detect missing node classes")
    add_base_url_args(parser)
    parser.add_argument("--timeout", type=float, default=2.0)
    parser.add_argument("--json", action="store_true")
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
