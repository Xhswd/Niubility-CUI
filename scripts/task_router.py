#!/usr/bin/env python3
"""Route a natural-language ComfyUI request to an assistant task mode."""

from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Route:
    mode: str
    keywords: tuple[str, ...]
    next_scripts: tuple[str, ...]
    ask_for: tuple[str, ...]
    references: tuple[str, ...] = ()


ROUTES = [
    Route(
        "environment_scan",
        ("能做什么", "环境", "扫描", "能力", "状态", "检测", "有什么模型", "what can", "capability", "scan", "status"),
        ("scan_capabilities.py",),
        ("specific goal if capability scan is not enough",),
        ("references/modes/environment_scan.md",),
    ),
    Route(
        "workflow_diagnosis",
        ("报错", "错误", "missing node", "缺失节点", "缺模型", "缺什么", "检查", "修复", "分析", "diagnose", "repair"),
        ("scan_capabilities.py", "workflow_analyzer.py", "workflow_repair_plan.py", "node_inventory.py"),
        ("workflow JSON path or error log",),
        ("references/modes/workflow_diagnosis.md",),
    ),
    Route(
        "api_export",
        ("api", "接口", "脚本调用", "python调用", "python api", "js调用", "调用", "导出", "生产", "服务", "部署", "export", "client"),
        ("workflow_analyzer.py", "api_exporter.py"),
        ("API-format workflow JSON path",),
        ("references/modes/api_export.md",),
    ),
    Route(
        "batch_production",
        ("批量", "batch", "sku", "多角度", "多场景", "多尺寸", "seed sweep", "prompt grid"),
        ("scan_capabilities.py", "batch_runner.py", "workflow_runner.py"),
        ("input list or variant plan", "base workflow JSON path"),
        ("references/modes/batch_production.md",),
    ),
    Route(
        "model_node_management",
        ("模型", "model", "lora", "vae", "controlnet", "节点", "custom node", "manager", "安装", "下载", "目录"),
        ("scan_capabilities.py", "model_inventory.py", "node_inventory.py", "manager_helper.py"),
        (),
        ("references/modes/model_node_management.md",),
    ),
    Route(
        "video_workflow",
        ("视频", "video", "图生视频", "文生视频", "首尾帧", "image to video", "text to video", "wan", "ltx", "hunyuan video"),
        ("scan_capabilities.py",),
        ("prompt or source image/video path",),
        ("references/modes/video_audio_3d.md",),
    ),
    Route(
        "audio_workflow",
        ("音频", "音乐", "audio", "music", "tts", "eq", "音量", "配乐"),
        ("scan_capabilities.py",),
        ("audio/video path or music prompt",),
        ("references/modes/video_audio_3d.md",),
    ),
    Route(
        "3d_workflow",
        ("3d", "三维", "模型预览", "mesh", "glb", "obj", "stl", "hunyuan3d"),
        ("scan_capabilities.py",),
        ("3D file path or generation goal",),
        ("references/modes/video_audio_3d.md",),
    ),
    Route(
        "image_generation_editing",
        ("图片", "图像", "生图", "文生图", "图生图", "换背景", "重绘", "扩图", "upscale", "inpaint", "controlnet", "商品图", "电商"),
        ("scan_capabilities.py", "model_inventory.py", "workflow_catalog.py", "image_job.py"),
        ("prompt or image path",),
        ("references/modes/image_generation_editing.md",),
    ),
]


DEFAULT_ROUTE = Route(
    "environment_scan",
    (),
    ("scan_capabilities.py",),
    ("specific goal if capability scan is not enough",),
    ("references/modes/environment_scan.md",),
)


def score_route(text: str, route: Route) -> int:
    lowered = text.lower()
    score = 0
    for keyword in route.keywords:
        lowered_keyword = keyword.lower()
        if re.fullmatch(r"[a-z0-9][a-z0-9 _.-]*[a-z0-9]", lowered_keyword):
            pattern = r"(?<![a-z0-9])" + re.escape(lowered_keyword) + r"(?![a-z0-9])"
            if re.search(pattern, lowered):
                score += 1
        elif lowered_keyword in lowered:
            score += 1
    return score


def route_task(text: str) -> dict[str, Any]:
    scored = [(score_route(text, route), route) for route in ROUTES]
    scored.sort(key=lambda item: item[0], reverse=True)
    best_score, best = scored[0]
    if best_score == 0:
        best = DEFAULT_ROUTE
    alternatives = [
        {"mode": route.mode, "score": score}
        for score, route in scored[1:4]
        if score > 0 and route.mode != best.mode
    ]
    return {
        "mode": best.mode,
        "confidence": "low" if best_score == 0 else "medium" if best_score == 1 else "high",
        "matched_score": best_score,
        "next_scripts": list(best.next_scripts),
        "ask_for": list(best.ask_for),
        "references": list(best.references),
        "alternatives": alternatives,
    }


def print_text(report: dict[str, Any]) -> None:
    print(f"Mode: {report['mode']} ({report['confidence']})")
    print("Next scripts:")
    for script in report["next_scripts"]:
        print(f"- {script}")
    if report["references"]:
        print("References:")
        for reference in report["references"]:
            print(f"- {reference}")
    if report["ask_for"]:
        print("Ask for:")
        for item in report["ask_for"]:
            print(f"- {item}")
    if report["alternatives"]:
        print("Alternatives:")
        for item in report["alternatives"]:
            print(f"- {item['mode']} (score {item['score']})")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("request", nargs="*", help="User request text")
    parser.add_argument("--json", action="store_true", help="Print JSON")
    args = parser.parse_args()

    text = " ".join(args.request).strip()
    if not text:
        print("Provide a request to route.")
        return 2
    report = route_task(text)
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print_text(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
