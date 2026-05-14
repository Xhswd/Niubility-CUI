#!/usr/bin/env python3
"""Fill common placeholders and generation parameters in API-format ComfyUI workflows."""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path
from typing import Any


PLACEHOLDER_KEYS = {
    "ckpt_name": "model",
    "lora_name": "lora",
    "vae_name": "vae",
    "control_net_name": "controlnet",
}


def load_workflow(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        workflow = json.load(handle)
    if isinstance(workflow, dict) and "prompt" in workflow and isinstance(workflow["prompt"], dict):
        workflow = workflow["prompt"]
    if not isinstance(workflow, dict) or "nodes" in workflow:
        raise ValueError("Expected API-format ComfyUI workflow JSON.")
    return workflow


def replace_text_placeholders(value: str, replacements: dict[str, str | None]) -> str:
    result = value
    tokens = {
        "CONTROLNET_MODEL_PLACEHOLDER": replacements.get("controlnet"),
        "POSITIVE_PROMPT_PLACEHOLDER": replacements.get("positive"),
        "NEGATIVE_PROMPT_PLACEHOLDER": replacements.get("negative"),
        "INPUT_IMAGE_PLACEHOLDER": replacements.get("input_image"),
        "INPUT_MASK_PLACEHOLDER": replacements.get("mask_image"),
        "MASK_IMAGE_PLACEHOLDER": replacements.get("mask_image"),
        "MODEL_PLACEHOLDER": replacements.get("model"),
        "LORA_PLACEHOLDER": replacements.get("lora"),
        "VAE_PLACEHOLDER": replacements.get("vae"),
        "CONTROLNET_PLACEHOLDER": replacements.get("controlnet"),
        "POSITIVE_PLACEHOLDER": replacements.get("positive"),
        "NEGATIVE_PLACEHOLDER": replacements.get("negative"),
    }

    protected: dict[str, str] = {}
    for index, token in enumerate(sorted(tokens, key=len, reverse=True)):
        if tokens[token] is None and token in result:
            sentinel = f"__UNRESOLVED_PLACEHOLDER_{index}__"
            result = result.replace(token, sentinel)
            protected[sentinel] = token

    for token, replacement in sorted(tokens.items(), key=lambda item: len(item[0]), reverse=True):
        if replacement is not None:
            result = result.replace(token, replacement)
    for sentinel, token in protected.items():
        result = result.replace(sentinel, token)
    return result


def prepare(workflow: dict[str, Any], args: argparse.Namespace) -> dict[str, Any]:
    replacements = {
        "model": args.model,
        "lora": args.lora,
        "vae": args.vae,
        "controlnet": args.controlnet,
        "positive": args.positive,
        "negative": args.negative,
        "input_image": args.input_image,
        "mask_image": args.mask_image,
    }
    seed = args.seed if args.seed is not None else random.randint(0, 2**63 - 1)

    for node in workflow.values():
        if not isinstance(node, dict):
            continue
        inputs = node.get("inputs")
        if not isinstance(inputs, dict):
            continue
        class_type = node.get("class_type", "")

        for key, replacement_name in PLACEHOLDER_KEYS.items():
            if key in inputs and replacements.get(replacement_name):
                inputs[key] = replacements[replacement_name]

        for key, value in list(inputs.items()):
            if isinstance(value, str):
                inputs[key] = replace_text_placeholders(value, replacements)

        if class_type == "CLIPTextEncode" and args.positive and isinstance(inputs.get("text"), str):
            text = inputs["text"]
            lowered_text = text.strip().lower()
            if "negative" not in lowered_text:
                if "positive_prompt_placeholder" in lowered_text or lowered_text in {"", "positive prompt"}:
                    inputs["text"] = args.positive

        if class_type == "KSampler":
            if "seed" in inputs:
                inputs["seed"] = seed
            if args.steps is not None and "steps" in inputs:
                inputs["steps"] = args.steps
            if args.cfg is not None and "cfg" in inputs:
                inputs["cfg"] = args.cfg
            if args.sampler and "sampler_name" in inputs:
                inputs["sampler_name"] = args.sampler
            if args.scheduler and "scheduler" in inputs:
                inputs["scheduler"] = args.scheduler
            if args.denoise is not None and "denoise" in inputs:
                inputs["denoise"] = args.denoise

        if class_type == "EmptyLatentImage":
            if args.width is not None and "width" in inputs:
                inputs["width"] = args.width
            if args.height is not None and "height" in inputs:
                inputs["height"] = args.height
            if args.batch_size is not None and "batch_size" in inputs:
                inputs["batch_size"] = args.batch_size

        if class_type == "LoadImage" and args.input_image and "image" in inputs:
            inputs["image"] = args.input_image

    return workflow


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("template", help="API-format workflow template JSON")
    parser.add_argument("--output", required=True, help="Output workflow JSON")
    parser.add_argument("--model", help="Checkpoint/model filename")
    parser.add_argument("--lora", help="LoRA filename")
    parser.add_argument("--vae", help="VAE filename")
    parser.add_argument("--controlnet", help="ControlNet filename")
    parser.add_argument("--positive", help="Positive prompt")
    parser.add_argument("--negative", help="Negative prompt")
    parser.add_argument("--input-image", help="Uploaded ComfyUI input image filename")
    parser.add_argument("--mask-image", help="Uploaded ComfyUI mask image filename")
    parser.add_argument("--seed", type=int, help="Seed. Defaults to random.")
    parser.add_argument("--steps", type=int)
    parser.add_argument("--cfg", type=float)
    parser.add_argument("--sampler")
    parser.add_argument("--scheduler")
    parser.add_argument("--denoise", type=float)
    parser.add_argument("--width", type=int)
    parser.add_argument("--height", type=int)
    parser.add_argument("--batch-size", type=int)
    args = parser.parse_args()

    try:
        workflow = prepare(load_workflow(Path(args.template).expanduser().resolve()), args)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"Failed to prepare workflow: {exc}")
        return 2

    output = Path(args.output).expanduser().resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(workflow, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote prepared workflow: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
