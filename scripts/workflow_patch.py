#!/usr/bin/env python3
"""Patch API-format ComfyUI workflows into a new file without editing the original."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


TOKEN_MAP = {
    "controlnet": ("CONTROLNET_MODEL_PLACEHOLDER", "CONTROLNET_PLACEHOLDER"),
    "positive": ("POSITIVE_PROMPT_PLACEHOLDER", "POSITIVE_PLACEHOLDER"),
    "negative": ("NEGATIVE_PROMPT_PLACEHOLDER", "NEGATIVE_PLACEHOLDER"),
    "input_image": ("INPUT_IMAGE_PLACEHOLDER",),
    "mask_image": ("INPUT_MASK_PLACEHOLDER", "MASK_IMAGE_PLACEHOLDER"),
    "model": ("MODEL_PLACEHOLDER",),
    "lora": ("LORA_PLACEHOLDER",),
    "vae": ("VAE_PLACEHOLDER",),
}

MODEL_INPUTS = {
    "ckpt_name": "model",
    "lora_name": "lora",
    "vae_name": "vae",
    "control_net_name": "controlnet",
}


def load_workflow(path: Path) -> tuple[dict[str, Any], bool]:
    with path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    wrapped = False
    workflow = payload
    if isinstance(payload, dict) and "prompt" in payload and isinstance(payload["prompt"], dict):
        workflow = payload["prompt"]
        wrapped = True
    if not isinstance(workflow, dict) or "nodes" in workflow:
        raise ValueError("Expected API-format ComfyUI workflow JSON.")
    return payload, wrapped


def iter_nodes(payload: dict[str, Any], wrapped: bool) -> dict[str, Any]:
    return payload["prompt"] if wrapped else payload


def replace_in_string(value: str, replacements: dict[str, str | None]) -> str:
    result = value

    token_pairs = []
    for replacement_key, tokens in TOKEN_MAP.items():
        replacement = replacements.get(replacement_key)
        for token in tokens:
            token_pairs.append((token, replacement))

    protected: dict[str, str] = {}
    for index, (token, replacement) in enumerate(sorted(token_pairs, key=lambda item: len(item[0]), reverse=True)):
        if replacement is None and token in result:
            sentinel = f"__UNRESOLVED_PLACEHOLDER_{index}__"
            result = result.replace(token, sentinel)
            protected[sentinel] = token

    for replacement_key, tokens in TOKEN_MAP.items():
        replacement = replacements.get(replacement_key)
        if replacement is None:
            continue
        for token in sorted(tokens, key=len, reverse=True):
            result = result.replace(token, replacement)
    for sentinel, token in protected.items():
        result = result.replace(sentinel, token)
    return result


def apply_set(nodes: dict[str, Any], assignment: str) -> None:
    if "=" not in assignment or "." not in assignment.split("=", 1)[0]:
        raise ValueError(f"Invalid assignment {assignment!r}; expected NODE_ID.input=value")
    left, value = assignment.split("=", 1)
    node_id, input_name = left.split(".", 1)
    if node_id not in nodes:
        raise ValueError(f"Node {node_id!r} not found")
    node = nodes[node_id]
    inputs = node.setdefault("inputs", {})
    if not isinstance(inputs, dict):
        raise ValueError(f"Node {node_id!r} inputs are not an object")
    inputs[input_name] = parse_scalar(value)


def parse_scalar(value: str) -> Any:
    lowered = value.lower()
    if lowered == "true":
        return True
    if lowered == "false":
        return False
    if lowered == "null":
        return None
    try:
        if "." in value:
            return float(value)
        return int(value)
    except ValueError:
        return value


def patch_workflow(payload: dict[str, Any], wrapped: bool, args: argparse.Namespace) -> list[str]:
    nodes = iter_nodes(payload, wrapped)
    replacements = {
        "model": args.model,
        "positive": args.positive,
        "negative": args.negative,
        "lora": args.lora,
        "vae": args.vae,
        "controlnet": args.controlnet,
        "input_image": args.input_image,
        "mask_image": args.mask_image,
    }
    changes: list[str] = []

    for node_id, node in nodes.items():
        if not isinstance(node, dict):
            continue
        inputs = node.get("inputs")
        if not isinstance(inputs, dict):
            continue

        for input_name, replacement_key in MODEL_INPUTS.items():
            replacement = replacements.get(replacement_key)
            if replacement and input_name in inputs and inputs[input_name] != replacement:
                inputs[input_name] = replacement
                changes.append(f"{node_id}.{input_name} -> {replacement}")

        if args.seed is not None and node.get("class_type") == "KSampler" and "seed" in inputs:
            inputs["seed"] = args.seed
            changes.append(f"{node_id}.seed -> {args.seed}")

        for input_name, value in list(inputs.items()):
            if isinstance(value, str):
                new_value = replace_in_string(value, replacements)
                if new_value != value:
                    inputs[input_name] = new_value
                    changes.append(f"{node_id}.{input_name}: replaced placeholders")

    for assignment in args.set or []:
        apply_set(nodes, assignment)
        changes.append(f"set {assignment.split('=', 1)[0]}")

    return changes


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workflow", help="API-format workflow JSON")
    parser.add_argument("--output", required=True, help="Path for patched workflow JSON")
    parser.add_argument("--model", help="Replacement checkpoint/model filename")
    parser.add_argument("--positive", help="Replacement positive prompt")
    parser.add_argument("--negative", help="Replacement negative prompt")
    parser.add_argument("--lora", help="Replacement LoRA filename")
    parser.add_argument("--vae", help="Replacement VAE filename")
    parser.add_argument("--controlnet", help="Replacement ControlNet filename")
    parser.add_argument("--input-image", help="Replacement ComfyUI input image filename")
    parser.add_argument("--mask-image", help="Replacement ComfyUI mask image filename")
    parser.add_argument("--seed", type=int, help="Replacement KSampler seed")
    parser.add_argument(
        "--set",
        action="append",
        help="Set a specific node input as NODE_ID.input=value. Can be repeated.",
    )
    args = parser.parse_args()

    try:
        payload, wrapped = load_workflow(Path(args.workflow).expanduser().resolve())
        changes = patch_workflow(payload, wrapped, args)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"Failed to patch workflow: {exc}")
        return 2

    output = Path(args.output).expanduser().resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"Wrote patched workflow: {output}")
    if changes:
        print("Changes:")
        for change in changes:
            print(f"- {change}")
    else:
        print("No changes were applied.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
