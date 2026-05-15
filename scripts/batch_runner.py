#!/usr/bin/env python3
"""Run multiple image_job entries from a JSON batch plan."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from image_job import PROMPT_OPTIONAL_FAMILIES, choose_family, validate_output_name
from safe_base_url import BaseUrlError, validate_base_url


def load_plan(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        plan = json.load(handle)
    if not isinstance(plan, dict):
        raise ValueError("Batch plan must be a JSON object.")
    jobs = plan.get("jobs")
    if not isinstance(jobs, list) or not jobs:
        raise ValueError("Batch plan must contain a non-empty jobs array.")
    for index, job in enumerate(jobs):
        if not isinstance(job, dict):
            raise ValueError(f"jobs[{index}] must be an object.")
    return plan


def command_for_job(
    job: dict[str, Any],
    defaults: dict[str, Any],
    output_dir: Path,
    index: int,
    run: bool,
    no_wait: bool,
) -> list[str]:
    merged = {**defaults, **job}
    task = merged.get("task") or merged.get("prompt") or merged.get("positive")
    family = choose_family(str(task or ""), merged.get("family"))
    if not task and family not in PROMPT_OPTIONAL_FAMILIES:
        raise ValueError(f"Job {index} needs task, prompt, or positive.")
    name = validate_output_name(str(job.get("name") or f"job_{index:04d}"))
    command = [
        sys.executable,
        str(Path(__file__).resolve().parent / "image_job.py"),
    ]
    if task:
        command.append(str(task))
    command.extend(
        [
            "--output-dir",
            str(output_dir / name),
            "--name",
            name,
        ]
    )

    for key, flag in {
        "family": "--family",
        "template": "--template",
        "comfyui_path": "--comfyui-path",
        "base_url": "--base-url",
        "model": "--model",
        "positive": "--positive",
        "negative": "--negative",
        "input_image": "--input-image",
        "mask_image": "--mask-image",
        "controlnet": "--controlnet",
        "lora": "--lora",
        "vae": "--vae",
        "sampler": "--sampler",
        "scheduler": "--scheduler",
    }.items():
        value = merged.get(key)
        if value:
            command.extend([flag, str(value)])

    for key, flag in {
        "seed": "--seed",
        "steps": "--steps",
        "cfg": "--cfg",
        "denoise": "--denoise",
        "width": "--width",
        "height": "--height",
        "batch_size": "--batch-size",
    }.items():
        value = merged.get(key)
        if value is not None:
            command.extend([flag, str(value)])

    if run:
        command.append("--run")
    if no_wait:
        command.append("--no-wait")
    command.append("--json")
    return command


def run_command(command: list[str]) -> tuple[int, str]:
    completed = subprocess.run(command, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)
    return completed.returncode, completed.stdout


def parse_json_output(output: str) -> dict[str, Any]:
    try:
        return json.loads(output)
    except json.JSONDecodeError:
        pass

    decoder = json.JSONDecoder()
    for index, char in enumerate(output):
        if char != "{":
            continue
        try:
            parsed, _ = decoder.raw_decode(output[index:])
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict):
            return parsed
    return {"raw_output": output}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", help="JSON batch plan")
    parser.add_argument("--output-dir", default="batch_outputs")
    parser.add_argument("--run", action="store_true", help="Submit each prepared workflow to ComfyUI")
    parser.add_argument("--dry-run", action="store_true", help="Validate and print the job commands without preparing or running jobs")
    parser.add_argument("--smoke-test", action="store_true", help="Run or prepare only the first job as a one-item batch test")
    parser.add_argument("--no-wait", action="store_true", help="Submit and return immediately when --run is set")
    parser.add_argument("--stop-on-error", action="store_true")
    parser.add_argument("--json", action="store_true")
    parser.add_argument(
        "--allow-remote-api",
        action="store_true",
        help="Allow base_url values in the plan to point at non-loopback hosts.",
    )
    args = parser.parse_args()

    plan_path = Path(args.plan).expanduser().resolve()
    try:
        plan = load_plan(plan_path)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"Failed to load batch plan: {exc}")
        return 2

    output_dir = Path(args.output_dir).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    defaults = plan.get("defaults", {})
    if not isinstance(defaults, dict):
        print("Batch plan defaults must be an object.")
        return 2

    base_url_default = defaults.get("base_url")
    if base_url_default is not None:
        try:
            validate_base_url(base_url_default, allow_remote=args.allow_remote_api)
        except BaseUrlError as exc:
            print(f"Batch plan defaults.base_url rejected: {exc}")
            return 2
    for index, job in enumerate(plan["jobs"]):
        job_base_url = job.get("base_url") if isinstance(job, dict) else None
        if job_base_url is None:
            continue
        try:
            validate_base_url(job_base_url, allow_remote=args.allow_remote_api)
        except BaseUrlError as exc:
            print(f"Batch plan jobs[{index}].base_url rejected: {exc}")
            return 2

    selected_jobs = plan["jobs"][:1] if args.smoke_test else plan["jobs"]
    results = []
    exit_code = 0
    for index, job in enumerate(selected_jobs):
        try:
            command = command_for_job(job, defaults, output_dir, index, args.run, args.no_wait)
        except ValueError as exc:
            result = {"index": index, "status": "invalid", "error": str(exc)}
            results.append(result)
            exit_code = 1
            if args.stop_on_error:
                break
            continue

        if args.dry_run:
            code = 0
            parsed = {"planned_command": command}
        else:
            code, output = run_command(command)
            try:
                parsed = parse_json_output(output)
            except Exception:
                parsed = {"raw_output": output}
        result = {
            "index": index,
            "name": job.get("name") or f"job_{index:04d}",
            "returncode": code,
            "status": "planned" if args.dry_run else "ok" if code == 0 else "failed",
            "command": command,
            "result": parsed,
        }
        results.append(result)
        if code != 0:
            exit_code = 1
            if args.stop_on_error:
                break

    report = {
        "plan": str(plan_path),
        "output_dir": str(output_dir),
        "run": args.run,
        "dry_run": args.dry_run,
        "smoke_test": args.smoke_test,
        "total_jobs_in_plan": len(plan["jobs"]),
        "count": len(results),
        "failed": sum(1 for item in results if item["status"] not in {"ok", "planned"}),
        "results": results,
    }
    report_path = output_dir / "batch_report.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(f"Batch report: {report_path}")
        if args.dry_run:
            print(f"Dry run jobs: {report['count']} of {report['total_jobs_in_plan']}")
        elif args.smoke_test:
            print(f"Smoke test jobs: {report['count']} of {report['total_jobs_in_plan']}, failed: {report['failed']}")
        else:
            print(f"Jobs: {report['count']}, failed: {report['failed']}")
        for item in results:
            print(f"- {item['name']}: {item['status']}")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
