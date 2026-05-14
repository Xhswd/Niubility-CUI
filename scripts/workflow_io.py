#!/usr/bin/env python3
"""Shared JSON loading helpers for ComfyUI API workflows."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def unwrap_prompt(payload: Any) -> Any:
    if isinstance(payload, dict) and isinstance(payload.get("prompt"), dict):
        return payload["prompt"]
    return payload


def is_ui_workflow(payload: Any) -> bool:
    return isinstance(payload, dict) and isinstance(payload.get("nodes"), list)


def api_node_ids(payload: dict[str, Any]) -> list[str]:
    return [
        str(node_id)
        for node_id, node in payload.items()
        if isinstance(node, dict) and isinstance(node.get("class_type"), str)
    ]


def require_api_workflow(payload: Any) -> dict[str, Any]:
    workflow = unwrap_prompt(payload)
    if not isinstance(workflow, dict):
        raise ValueError("Workflow JSON must be an object.")
    if is_ui_workflow(workflow):
        raise ValueError("This looks like UI-format JSON. Export ComfyUI workflow in API format first.")
    if not api_node_ids(workflow):
        raise ValueError("Expected API-format ComfyUI workflow JSON with at least one class_type node.")
    return workflow


def load_api_workflow(path: Path) -> dict[str, Any]:
    return require_api_workflow(load_json(path))
