#!/usr/bin/env python3
"""Inventory local ComfyUI model folders."""

from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path
from typing import Any


MODEL_FOLDERS = [
    "checkpoints",
    "diffusion_models",
    "unet",
    "loras",
    "vae",
    "clip",
    "text_encoders",
    "clip_vision",
    "controlnet",
    "controlnet_aux",
    "upscale_models",
    "embeddings",
    "hypernetworks",
    "gligen",
    "style_models",
    "audio_encoders",
    "photomaker",
    "ipadapter",
    "instantid",
]

MODEL_EXTENSIONS = {
    ".safetensors",
    ".ckpt",
    ".pt",
    ".pth",
    ".bin",
    ".gguf",
    ".onnx",
    ".engine",
}

SKIP_DIRS = {
    ".git",
    ".cache",
    "__pycache__",
    ".ipynb_checkpoints",
}


def find_comfyui_path(explicit: str | None) -> Path | None:
    if explicit:
        path = Path(explicit).expanduser().resolve()
        return path if (path / "main.py").exists() else None

    env_path = os.environ.get("COMFYUI_PATH")
    candidates = []
    if env_path:
        candidates.append(Path(env_path).expanduser())
    candidates.extend(
        [
            Path.cwd(),
            Path.home() / "ComfyUI",
            Path.home() / "Hogen" / "code" / "ComfyUI",
            Path("/workspace/ComfyUI"),
            Path("/opt/ComfyUI"),
        ]
    )

    for candidate in candidates:
        try:
            resolved = candidate.resolve()
        except OSError:
            continue
        if (resolved / "main.py").exists() and (resolved / "models").exists():
            return resolved
    return None


def human_size(size: int) -> str:
    value = float(size)
    for unit in ["B", "KB", "MB", "GB", "TB"]:
        if value < 1024 or unit == "TB":
            return f"{value:.1f} {unit}"
        value /= 1024


def infer_family(name: str) -> str:
    lowered = name.lower()
    families = [
        ("sdxl", [r"(^|[^a-z0-9])sdxl([^a-z0-9]|$)", r"xl[-_]?base", r"juggernautxl"]),
        ("sd15", [r"(^|[^a-z0-9])sd15([^a-z0-9]|$)", r"sd1\.5", r"v1[-_]?5", r"realisticvision", r"anything"]),
        ("sd3", [r"(^|[^a-z0-9])sd3(\.5)?([^a-z0-9]|$)", r"stable[-_]?diffusion[-_]?3"]),
        ("flux", [r"(^|[^a-z0-9])flux([^a-z0-9]|$)"]),
        ("qwen-image", [r"qwen[_-]?image"]),
        ("wan", [r"(^|[^a-z0-9])wan2?([^a-z0-9]|$)", r"(^|[^a-z0-9])wan[_-]"]),
        ("hunyuan", [r"(^|[^a-z0-9])hunyuan([^a-z0-9]|$)"]),
        ("ltx-video", [r"(^|[^a-z0-9])ltx([^a-z0-9]|$)"]),
        ("audio", [r"stable[_-]?audio", r"ace[_-]?step", r"(^|[^a-z0-9])audio([^a-z0-9]|$)"]),
    ]
    for family, patterns in families:
        if any(re.search(pattern, lowered) for pattern in patterns):
            return family
    return "unknown"


def is_suspicious_model_file(category: str, path: Path, size: int) -> bool:
    suffix = path.suffix.lower()
    large_model_categories = {
        "checkpoints",
        "diffusion_models",
        "unet",
        "vae",
        "clip",
        "text_encoders",
        "clip_vision",
        "controlnet",
        "upscale_models",
    }
    if category in large_model_categories and suffix in {".safetensors", ".ckpt", ".bin", ".pt", ".pth"}:
        return size < 1024 * 1024
    return False


def iter_model_files(root: Path, max_depth: int) -> list[Path]:
    files: list[Path] = []
    if not root.exists():
        return files

    base_depth = len(root.parts)
    for dirpath, dirnames, filenames in os.walk(root):
        current = Path(dirpath)
        depth = len(current.parts) - base_depth
        dirnames[:] = [name for name in dirnames if name not in SKIP_DIRS]
        if depth >= max_depth:
            dirnames[:] = []
        for filename in filenames:
            path = current / filename
            if path.suffix.lower() in MODEL_EXTENSIONS:
                files.append(path)
    return files


def build_inventory(comfyui_path: Path, max_depth: int) -> dict[str, Any]:
    models_root = comfyui_path / "models"
    categories: dict[str, Any] = {}
    total_files = 0
    total_size = 0

    for folder in MODEL_FOLDERS:
        root = models_root / folder
        entries = []
        category_size = 0
        for path in iter_model_files(root, max_depth=max_depth):
            try:
                size = path.stat().st_size
            except OSError:
                size = 0
            category_size += size
            rel = path.relative_to(root).as_posix()
            entries.append(
                {
                    "name": path.name,
                    "relative_path": rel,
                    "size_bytes": size,
                    "size": human_size(size),
                    "family": infer_family(path.name),
                    "suspicious": is_suspicious_model_file(folder, path, size),
                }
            )
        entries.sort(key=lambda item: item["relative_path"].lower())
        categories[folder] = {
            "path": str(root),
            "exists": root.exists(),
            "count": len(entries),
            "size_bytes": category_size,
            "size": human_size(category_size),
            "files": entries,
        }
        total_files += len(entries)
        total_size += category_size

    return {
        "comfyui_path": str(comfyui_path),
        "models_path": str(models_root),
        "total_count": total_files,
        "total_size_bytes": total_size,
        "total_size": human_size(total_size),
        "categories": categories,
    }


def print_text(report: dict[str, Any], include_files: bool) -> None:
    print(f"ComfyUI: {report['comfyui_path']}")
    print(f"Models: {report['models_path']}")
    print(f"Total: {report['total_count']} files, {report['total_size']}")
    print()

    for name, category in report["categories"].items():
        if not category["exists"] and category["count"] == 0:
            continue
        print(f"{name}: {category['count']} files, {category['size']}")
        if include_files:
            for item in category["files"]:
                suffix = ", suspicious" if item.get("suspicious") else ""
                print(f"  - {item['relative_path']} ({item['size']}, {item['family']}{suffix})")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--comfyui-path", help="Path to ComfyUI root")
    parser.add_argument("--max-depth", type=int, default=4, help="Max folder depth per model category")
    parser.add_argument("--json", action="store_true", help="Print JSON")
    parser.add_argument("--files", action="store_true", help="Print individual model files in text mode")
    args = parser.parse_args()

    comfyui_path = find_comfyui_path(args.comfyui_path)
    if not comfyui_path:
        print(
            "ComfyUI path not found.\n"
            "Looked in: $COMFYUI_PATH, ./ComfyUI, ~/ComfyUI, "
            "~/Hogen/code/ComfyUI, /workspace/ComfyUI, /opt/ComfyUI.\n"
            "Next steps: pass --comfyui-path /path/to/ComfyUI, or set "
            "COMFYUI_PATH=/path/to/ComfyUI before re-running.",
            flush=True,
        )
        return 2

    report = build_inventory(comfyui_path, max_depth=args.max_depth)
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print_text(report, include_files=args.files)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
