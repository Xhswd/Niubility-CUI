#!/usr/bin/env python3
"""Create a conservative repair plan for an API-format ComfyUI workflow."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from manager_helper import build_report as build_manager_report
from model_inventory import build_inventory, find_comfyui_path
from safe_base_url import BaseUrlError, add_base_url_args, resolved_base_url
from workflow_analyzer import analyze


def model_candidates(
    inventory: dict[str, Any] | None,
    category: str | None,
    wanted: str,
    limit: int,
) -> list[dict[str, Any]]:
    if not inventory:
        return []
    categories = [category] if category and category in inventory["categories"] else list(inventory["categories"])
    wanted_lower = Path(wanted).stem.lower()
    scored = []
    for candidate_category in categories:
        for item in inventory["categories"][candidate_category]["files"]:
            name_lower = item["name"].lower()
            score = 0
            if wanted_lower and wanted_lower in name_lower:
                score += 5
            if item["family"] != "unknown" and item["family"] in wanted_lower:
                score += 3
            if candidate_category == category:
                score += 1
            if item.get("suspicious"):
                score -= 10
            scored.append((score, candidate_category, item))
    scored.sort(key=lambda row: (-row[0], row[2]["relative_path"].lower()))
    return [
        {
            "category": category_name,
            "name": item["name"],
            "relative_path": item["relative_path"],
            "family": item["family"],
            "size": item["size"],
            "suspicious": item.get("suspicious", False),
            "score": score,
        }
        for score, category_name, item in scored[:limit]
    ]


def build_plan(
    workflow_path: Path,
    comfyui_path: Path | None,
    base_url: str,
    timeout: float,
    candidate_limit: int,
) -> dict[str, Any]:
    analysis = analyze(workflow_path, comfyui_path, base_url, timeout)
    inventory = build_inventory(comfyui_path, max_depth=5) if comfyui_path else None
    manager = build_manager_report(comfyui_path, workflow_path, base_url, timeout)

    actions = []

    for finding in analysis["findings"]:
        if finding["type"] == "unresolved_placeholders":
            for item in finding.get("items", []):
                input_name = item.get("input")
                value = item.get("value")
                action: dict[str, Any] = {
                    "type": "fill_placeholder",
                    "node_id": item.get("node_id"),
                    "input": input_name,
                    "placeholder": value,
                }
                if input_name in {"ckpt_name", "lora_name", "vae_name", "control_net_name"}:
                    action["candidates"] = model_candidates(
                        inventory,
                        item.get("expected_category"),
                        value or "",
                        candidate_limit,
                    )
                actions.append(action)

        elif finding["type"] == "missing_models":
            for item in finding.get("items", []):
                actions.append(
                    {
                        "type": "replace_missing_model",
                        "node_id": item.get("node_id"),
                        "input": item.get("input"),
                        "missing": item.get("value"),
                        "expected_category": item.get("expected_category"),
                        "candidates": model_candidates(
                            inventory,
                            item.get("expected_category"),
                            item.get("value", ""),
                            candidate_limit,
                        ),
                    }
                )

        elif finding["type"] == "missing_nodes":
            suggestion_by_class = {
                item["node_class"]: item for item in manager.get("suggestions", []) if item.get("node_class")
            }
            for node_class in finding.get("items", []):
                actions.append(
                    {
                        "type": "install_missing_node",
                        "node_class": node_class,
                        "suggestion": suggestion_by_class.get(node_class),
                    }
                )

        elif finding["type"] == "broken_links":
            for item in finding.get("items", []):
                actions.append(
                    {
                        "type": "repair_broken_link_manually",
                        "target_node": item.get("target_node"),
                        "input": item.get("input"),
                        "missing_source_node": item.get("source_node"),
                        "note": "Structural link repair needs workflow-specific review before patching.",
                    }
                )

    patch_examples = []
    first_model = None
    for action in actions:
        if action["type"] in {"fill_placeholder", "replace_missing_model"} and action.get("candidates"):
            first_model = action["candidates"][0]["relative_path"]
            break
    if first_model:
        patch_examples.append(
            f"python3 scripts/workflow_patch.py {workflow_path} --output fixed_workflow.json --model {json.dumps(first_model)}"
        )

    return {
        "workflow_path": str(workflow_path),
        "comfyui_path": str(comfyui_path) if comfyui_path else None,
        "analysis": analysis,
        "manager": manager,
        "actions": actions,
        "patch_examples": patch_examples,
        "safe_default": "Write a patched copy with workflow_patch.py; do not overwrite the original.",
    }


def print_text(plan: dict[str, Any]) -> None:
    print(f"Workflow: {plan['workflow_path']}")
    print(f"ComfyUI: {plan.get('comfyui_path') or 'not found'}")
    print(f"Findings: {len(plan['analysis']['findings'])}")
    if not plan["actions"]:
        print("No repair actions suggested.")
        return
    print("Suggested actions:")
    for action in plan["actions"]:
        print(f"- {action['type']}")
        for key in ("node_id", "input", "placeholder", "missing", "node_class"):
            if action.get(key) is not None:
                print(f"  {key}: {action[key]}")
        if action.get("candidates"):
            print("  candidates:")
            for candidate in action["candidates"]:
                print(
                    f"  - {candidate['relative_path']} "
                    f"({candidate['category']}, {candidate['family']}, {candidate['size']}"
                    f"{', suspicious' if candidate.get('suspicious') else ''})"
                )
        if action.get("suggestion"):
            suggestion = action["suggestion"]
            print(f"  package: {suggestion.get('package')}")
            print(f"  install: {suggestion.get('install_hint')}")
        if action.get("note"):
            print(f"  note: {action['note']}")
    if plan["patch_examples"]:
        print("Patch example:")
        for command in plan["patch_examples"]:
            print(f"- {command}")
    print(f"Safe default: {plan['safe_default']}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workflow", help="Workflow JSON to inspect")
    parser.add_argument("--comfyui-path", help="Path to ComfyUI root")
    add_base_url_args(parser)
    parser.add_argument("--timeout", type=float, default=2.0)
    parser.add_argument("--candidate-limit", type=int, default=5)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    workflow_path = Path(args.workflow).expanduser().resolve()
    if not workflow_path.exists():
        print(f"Workflow not found: {workflow_path}")
        return 2
    try:
        base_url = resolved_base_url(args)
    except BaseUrlError as exc:
        print(str(exc))
        return 2
    comfyui_path = find_comfyui_path(args.comfyui_path)
    plan = build_plan(workflow_path, comfyui_path, base_url, args.timeout, args.candidate_limit)
    if args.json:
        print(json.dumps(plan, indent=2, ensure_ascii=False))
    else:
        print_text(plan)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
