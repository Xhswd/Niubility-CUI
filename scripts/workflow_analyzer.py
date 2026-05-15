#!/usr/bin/env python3
"""Analyze ComfyUI workflows for node, link, and model requirements."""

from __future__ import annotations

import argparse
import json
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from model_inventory import build_inventory, find_comfyui_path
from report_style import bullet, kv, section, title
from safe_base_url import BaseUrlError, add_base_url_args, resolved_base_url


MODEL_INPUT_MAP = {
    "ckpt_name": "checkpoints",
    "lora_name": "loras",
    "vae_name": "vae",
    "clip_name": "clip",
    "clip_name1": "clip",
    "clip_name2": "clip",
    "clip_name3": "clip",
    "text_encoder_name": "text_encoders",
    "control_net_name": "controlnet",
    "upscale_model_name": "upscale_models",
    "unet_name": "diffusion_models",
    "diffusion_model_name": "diffusion_models",
    "model_name": None,
}

FILELIKE_SUFFIXES = (
    ".safetensors",
    ".ckpt",
    ".pt",
    ".pth",
    ".bin",
    ".gguf",
    ".onnx",
)

KNOWN_MODEL_INPUT_KEYS = set(MODEL_INPUT_MAP)


def is_placeholder(value: str) -> bool:
    lowered = value.lower()
    return (
        "placeholder" in lowered
        or lowered.startswith("<")
        or lowered.endswith(">")
        or "{{" in value
        or "}}" in value
    )


def fetch_object_info(
    base_url: str, timeout: float
) -> tuple[set[str] | None, str | None]:
    url = base_url.rstrip("/") + "/object_info"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return None, f"http_error: HTTP {exc.code} from /object_info"
    except (urllib.error.URLError, TimeoutError) as exc:
        return None, f"connect_failed: {exc}"
    except json.JSONDecodeError as exc:
        return None, f"invalid_json: {exc}"
    except OSError as exc:
        return None, f"connect_failed: {exc}"
    if not isinstance(payload, dict):
        return None, "invalid_payload: /object_info did not return a JSON object"
    return set(payload.keys()), None


def load_workflow(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def normalize_nodes(workflow: Any) -> tuple[str, list[dict[str, Any]]]:
    if isinstance(workflow, dict) and "prompt" in workflow and isinstance(workflow["prompt"], dict):
        return normalize_nodes(workflow["prompt"])

    if isinstance(workflow, dict):
        api_items = [
            (node_id, node)
            for node_id, node in workflow.items()
            if isinstance(node, dict) and "class_type" in node
        ]
    else:
        api_items = []

    if api_items:
        nodes = []
        for node_id, node in api_items:
            nodes.append(
                {
                    "id": str(node_id),
                    "class_type": node.get("class_type"),
                    "inputs": node.get("inputs", {}),
                    "format": "api",
                }
            )
        return "api", nodes

    if isinstance(workflow, dict) and isinstance(workflow.get("nodes"), list):
        nodes = []
        for node in workflow["nodes"]:
            nodes.append(
                {
                    "id": str(node.get("id")),
                    "class_type": node.get("type"),
                    "inputs": {
                        "widgets_values": node.get("widgets_values", []),
                        "inputs": node.get("inputs", []),
                    },
                    "format": "ui",
                }
            )
        return "ui", nodes

    return "unknown", []


def collect_links(nodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    links = []
    node_ids = {node["id"] for node in nodes}
    for node in nodes:
        if node["format"] != "api":
            continue
        for input_name, value in node["inputs"].items():
            if (
                isinstance(value, list)
                and len(value) == 2
                and isinstance(value[0], (str, int))
                and isinstance(value[1], int)
            ):
                source_node = str(value[0])
                links.append(
                    {
                        "target_node": node["id"],
                        "input": input_name,
                        "source_node": source_node,
                        "source_output": value[1],
                        "source_exists": source_node in node_ids,
                    }
                )
    return links


def build_model_lookup(inventory: dict[str, Any]) -> dict[str, set[str]]:
    lookup: dict[str, set[str]] = {}
    for category, payload in inventory["categories"].items():
        names = set()
        for item in payload["files"]:
            names.add(item["name"])
            names.add(item["relative_path"])
        lookup[category] = names
    return lookup


def find_model_references(nodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    references = []
    for node in nodes:
        inputs = node["inputs"]
        if node["format"] == "api" and isinstance(inputs, dict):
            for key, value in inputs.items():
                if isinstance(value, str):
                    category = MODEL_INPUT_MAP.get(key)
                    if key in KNOWN_MODEL_INPUT_KEYS or value.lower().endswith(FILELIKE_SUFFIXES):
                        references.append(
                            {
                                "node_id": node["id"],
                                "node_class": node["class_type"],
                                "input": key,
                                "value": value,
                                "expected_category": category,
                                "is_placeholder": is_placeholder(value),
                            }
                        )
        elif node["format"] == "ui":
            for value in inputs.get("widgets_values", []):
                if isinstance(value, str) and value.lower().endswith(FILELIKE_SUFFIXES):
                    references.append(
                        {
                            "node_id": node["id"],
                            "node_class": node["class_type"],
                            "input": "widgets_values",
                            "value": value,
                            "expected_category": None,
                            "is_placeholder": is_placeholder(value),
                        }
                    )
    return references


def find_string_placeholders(nodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    placeholders = []
    for node in nodes:
        inputs = node["inputs"]
        if node["format"] == "api" and isinstance(inputs, dict):
            for key, value in inputs.items():
                if isinstance(value, str) and is_placeholder(value):
                    placeholders.append(
                        {
                            "node_id": node["id"],
                            "node_class": node["class_type"],
                            "input": key,
                            "value": value,
                        }
                    )
        elif node["format"] == "ui":
            for index, value in enumerate(inputs.get("widgets_values", [])):
                if isinstance(value, str) and is_placeholder(value):
                    placeholders.append(
                        {
                            "node_id": node["id"],
                            "node_class": node["class_type"],
                            "input": f"widgets_values[{index}]",
                            "value": value,
                        }
                    )
    return placeholders


def check_model_references(
    references: list[dict[str, Any]],
    inventory: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    if not inventory:
        return []
    lookup = build_model_lookup(inventory)
    results = []
    all_names = set().union(*lookup.values()) if lookup else set()
    for ref in references:
        expected = ref["expected_category"]
        value = ref["value"]
        if ref.get("is_placeholder"):
            exists = None
            searched = [expected] if expected else []
        elif expected and expected in lookup:
            exists = value in lookup[expected] or Path(value).name in lookup[expected]
            searched = [expected]
        else:
            exists = value in all_names or Path(value).name in all_names
            searched = list(lookup.keys())
        results.append({**ref, "exists": exists, "searched_categories": searched})
    return results


def analyze_workflow(
    workflow: Any,
    workflow_path: str,
    comfyui_path: Path | None,
    base_url: str | None,
    timeout: float,
) -> dict[str, Any]:
    workflow_format, nodes = normalize_nodes(workflow)
    node_classes = sorted({node["class_type"] for node in nodes if node.get("class_type")})

    available_nodes: set[str] | None = None
    api_error: str | None = None
    if base_url:
        available_nodes, api_error = fetch_object_info(base_url, timeout)
    missing_nodes = []
    if available_nodes is not None:
        missing_nodes = [node_class for node_class in node_classes if node_class not in available_nodes]

    inventory = build_inventory(comfyui_path, max_depth=5) if comfyui_path else None
    model_refs = find_model_references(nodes)
    checked_models = check_model_references(model_refs, inventory)
    string_placeholders = find_string_placeholders(nodes)
    broken_links = [link for link in collect_links(nodes) if not link["source_exists"]]

    findings = []
    if workflow_format == "unknown":
        findings.append(
            {
                "severity": "error",
                "type": "workflow_format",
                "message": "Workflow is not recognized as API-format or UI-format ComfyUI JSON.",
            }
        )
    if missing_nodes:
        findings.append(
            {
                "severity": "error",
                "type": "missing_nodes",
                "message": f"{len(missing_nodes)} node classes are missing from the running ComfyUI API.",
                "items": missing_nodes,
            }
        )
    unresolved_placeholders = []
    seen_placeholders = set()
    for item in checked_models:
        if item.get("is_placeholder"):
            key = (item["node_id"], item["input"], item["value"])
            seen_placeholders.add(key)
            unresolved_placeholders.append(item)
    for item in string_placeholders:
        key = (item["node_id"], item["input"], item["value"])
        if key not in seen_placeholders:
            unresolved_placeholders.append(item)
    if unresolved_placeholders:
        findings.append(
            {
                "severity": "warning",
                "type": "unresolved_placeholders",
                "message": f"{len(unresolved_placeholders)} workflow inputs still contain placeholders.",
                "items": unresolved_placeholders,
            }
        )
    missing_models = [
        item for item in checked_models if item.get("exists") is False and not item.get("is_placeholder")
    ]
    if missing_models:
        findings.append(
            {
                "severity": "error",
                "type": "missing_models",
                "message": f"{len(missing_models)} model references were not found locally.",
                "items": missing_models,
            }
        )
    if broken_links:
        findings.append(
            {
                "severity": "error",
                "type": "broken_links",
                "message": f"{len(broken_links)} node links point to missing source nodes.",
                "items": broken_links,
            }
        )
    if available_nodes is None and base_url:
        detail = api_error or "unknown error"
        findings.append(
            {
                "severity": "warning",
                "type": "api_unreachable",
                "message": (
                    "ComfyUI API was not reachable, so missing custom nodes could not be verified."
                    f" Detail: {detail}"
                ),
                "detail": detail,
            }
        )
    if inventory is None:
        findings.append(
            {
                "severity": "warning",
                "type": "no_model_inventory",
                "message": (
                    "ComfyUI path was not found, so model references could not be verified. "
                    "Pass --comfyui-path /path/to/ComfyUI or set COMFYUI_PATH."
                ),
            }
        )

    return {
        "workflow_path": str(workflow_path),
        "workflow_format": workflow_format,
        "node_count": len(nodes),
        "node_classes": node_classes,
        "missing_nodes": missing_nodes,
        "model_references": checked_models if checked_models else model_refs,
        "string_placeholders": string_placeholders,
        "broken_links": broken_links,
        "findings": findings,
    }


def analyze(
    workflow_path: Path,
    comfyui_path: Path | None,
    base_url: str | None,
    timeout: float,
) -> dict[str, Any]:
    workflow = load_workflow(workflow_path)
    return analyze_workflow(
        workflow=workflow,
        workflow_path=str(workflow_path),
        comfyui_path=comfyui_path,
        base_url=base_url,
        timeout=timeout,
    )


def print_text(report: dict[str, Any]) -> None:
    title("ComfyUI Workflow Analysis")
    kv("Workflow", report["workflow_path"])
    kv("Format", report["workflow_format"])
    kv("Nodes", report["node_count"])
    kv("Node classes", len(report["node_classes"]))

    if report["findings"]:
        section("Findings")
        for finding in report["findings"]:
            bullet(f"{finding['severity'].upper()} {finding['type']}: {finding['message']}")
            for item in finding.get("items", [])[:20]:
                if isinstance(item, str):
                    bullet(item, indent=2)
                else:
                    bullet(json.dumps(item, ensure_ascii=False), indent=2)
    else:
        section("Findings")
        bullet("No blocking issues found by static analysis.")

    if report["model_references"]:
        section("Model References")
        for ref in report["model_references"][:50]:
            if ref.get("is_placeholder"):
                status = "placeholder"
            elif "exists" not in ref:
                status = "unknown"
            else:
                status = "ok" if ref.get("exists") else "missing"
            bullet(f"{status}: node {ref['node_id']} {ref['input']} = {ref['value']}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workflow", help="Path to workflow JSON")
    parser.add_argument("--comfyui-path", help="Path to ComfyUI root")
    add_base_url_args(parser, help_text="ComfyUI API base URL.")
    parser.add_argument("--no-api", action="store_true", help="Do not query running ComfyUI API")
    parser.add_argument("--timeout", type=float, default=2.0, help="API timeout in seconds")
    parser.add_argument("--json", action="store_true", help="Print JSON")
    args = parser.parse_args()

    workflow_path = Path(args.workflow).expanduser().resolve()
    if not workflow_path.exists():
        print(f"Workflow not found: {workflow_path}")
        return 2

    try:
        base_url = None if args.no_api else resolved_base_url(args)
    except BaseUrlError as exc:
        print(str(exc))
        return 2

    comfyui_path = find_comfyui_path(args.comfyui_path)
    try:
        report = analyze(
            workflow_path=workflow_path,
            comfyui_path=comfyui_path,
            base_url=base_url,
            timeout=args.timeout,
        )
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Failed to analyze workflow: {exc}")
        return 2
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print_text(report)
    return 1 if any(item["severity"] == "error" for item in report["findings"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
