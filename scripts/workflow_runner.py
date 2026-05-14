#!/usr/bin/env python3
"""Submit a ComfyUI API workflow, wait for completion, and collect output references."""

from __future__ import annotations

import argparse
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any


def get_json(url: str, timeout: float) -> Any:
    with urllib.request.urlopen(url, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def post_json(url: str, payload: dict[str, Any], timeout: float) -> Any:
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def load_api_workflow(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        workflow = json.load(handle)
    if isinstance(workflow, dict) and "prompt" in workflow and isinstance(workflow["prompt"], dict):
        workflow = workflow["prompt"]
    if not isinstance(workflow, dict):
        raise ValueError("Workflow JSON must be an object.")
    if "nodes" in workflow:
        raise ValueError("This looks like UI-format JSON. Export in API format before running.")
    return workflow


def view_url(base_url: str, item: dict[str, Any]) -> str | None:
    filename = item.get("filename")
    if not filename:
        return None
    query = urllib.parse.urlencode(
        {
            "filename": filename,
            "subfolder": item.get("subfolder", ""),
            "type": item.get("type", "output"),
        }
    )
    return f"{base_url.rstrip('/')}/view?{query}"


def collect_outputs(base_url: str, history_item: dict[str, Any]) -> list[dict[str, Any]]:
    collected: list[dict[str, Any]] = []
    outputs = history_item.get("outputs", {})
    if not isinstance(outputs, dict):
        return collected

    for node_id, node_output in outputs.items():
        if not isinstance(node_output, dict):
            continue
        for key, value in node_output.items():
            if not isinstance(value, list):
                continue
            for item in value:
                if not isinstance(item, dict):
                    continue
                record = {
                    "node_id": str(node_id),
                    "kind": key,
                    "filename": item.get("filename"),
                    "subfolder": item.get("subfolder", ""),
                    "type": item.get("type", "output"),
                }
                url = view_url(base_url, item)
                if url:
                    record["url"] = url
                collected.append(record)
    return collected


def history_error_messages(history_item: dict[str, Any]) -> list[dict[str, Any]]:
    status = history_item.get("status", {})
    messages = status.get("messages", []) if isinstance(status, dict) else []
    errors = []
    if not isinstance(messages, list):
        return errors
    for message in messages:
        if (
            isinstance(message, list)
            and len(message) == 2
            and message[0] == "execution_error"
            and isinstance(message[1], dict)
        ):
            errors.append(message[1])
    return errors


def download_outputs(outputs: list[dict[str, Any]], output_dir: Path, timeout: float) -> list[str]:
    output_dir.mkdir(parents=True, exist_ok=True)
    downloaded = []
    for item in outputs:
        url = item.get("url")
        filename = item.get("filename")
        if not url or not filename:
            continue
        target = output_dir / Path(filename).name
        with urllib.request.urlopen(url, timeout=timeout) as response:
            target.write_bytes(response.read())
        downloaded.append(str(target))
    return downloaded


def wait_for_history(
    base_url: str,
    prompt_id: str,
    timeout: float,
    request_timeout: float,
    poll: float,
) -> dict[str, Any]:
    deadline = time.time() + timeout
    history_url = f"{base_url.rstrip('/')}/history/{urllib.parse.quote(prompt_id)}"
    last_error = None
    while time.time() < deadline:
        try:
            history = get_json(history_url, timeout=request_timeout)
            if isinstance(history, dict) and prompt_id in history:
                return history[prompt_id]
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
            last_error = str(exc)
        time.sleep(poll)
    if last_error:
        raise TimeoutError(f"Timed out waiting for {prompt_id}; last poll error: {last_error}")
    raise TimeoutError(f"Timed out waiting for {prompt_id}")


def print_text(report: dict[str, Any]) -> None:
    print(f"Prompt ID: {report['prompt_id']}")
    print(f"Queue number: {report.get('number')}")
    print(f"Status: {report['status']}")
    if report.get("node_errors"):
        print("Node errors:")
        print(json.dumps(report["node_errors"], indent=2, ensure_ascii=False))
    if report.get("execution_errors"):
        print("Execution errors:")
        for error in report["execution_errors"]:
            node = error.get("node_id")
            message = error.get("exception_message") or error.get("exception_type")
            print(f"- node {node}: {message}")
    if report.get("outputs"):
        print("Outputs:")
        for item in report["outputs"]:
            print(f"- node {item['node_id']} {item['kind']}: {item.get('filename')}")
            if item.get("url"):
                print(f"  {item['url']}")
    if report.get("downloaded"):
        print("Downloaded:")
        for path in report["downloaded"]:
            print(f"- {path}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workflow", help="Path to API-format ComfyUI workflow JSON")
    parser.add_argument("--base-url", default="http://127.0.0.1:8188", help="ComfyUI API base URL")
    parser.add_argument("--client-id", default="comfyui-workflow-assistant")
    parser.add_argument("--timeout", type=float, default=600, help="Total wait timeout in seconds")
    parser.add_argument("--request-timeout", type=float, default=10, help="Single HTTP request timeout")
    parser.add_argument("--poll", type=float, default=1.0, help="Polling interval in seconds")
    parser.add_argument("--no-wait", action="store_true", help="Submit and return without polling history")
    parser.add_argument("--download-dir", help="Download output files into this directory")
    parser.add_argument("--report", help="Write a JSON run report to this path")
    parser.add_argument("--json", action="store_true", help="Print JSON report")
    args = parser.parse_args()

    workflow_path = Path(args.workflow).expanduser().resolve()
    if not workflow_path.exists():
        print(f"Workflow not found: {workflow_path}")
        return 2

    try:
        workflow = load_api_workflow(workflow_path)
        submit = post_json(
            f"{args.base_url.rstrip('/')}/prompt",
            {"prompt": workflow, "client_id": args.client_id},
            timeout=args.request_timeout,
        )
    except (ValueError, urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        print(f"Failed to submit workflow: {exc}")
        return 2

    prompt_id = submit.get("prompt_id")
    report: dict[str, Any] = {
        "workflow": str(workflow_path),
        "base_url": args.base_url,
        "prompt_id": prompt_id,
        "number": submit.get("number"),
        "node_errors": submit.get("node_errors", {}),
        "status": "submitted",
        "outputs": [],
    }

    if not prompt_id:
        report["status"] = "submit_failed"
        if args.json:
            print(json.dumps(report, indent=2, ensure_ascii=False))
        else:
            print_text(report)
        return 1

    if not args.no_wait:
        try:
            history_item = wait_for_history(
                args.base_url,
                prompt_id,
                timeout=args.timeout,
                request_timeout=args.request_timeout,
                poll=args.poll,
            )
            report["status"] = history_item.get("status", {}).get("status_str", "completed")
            report["history"] = history_item
            report["outputs"] = collect_outputs(args.base_url, history_item)
            report["execution_errors"] = history_error_messages(history_item)
            if args.download_dir:
                report["downloaded"] = download_outputs(
                    report["outputs"],
                    Path(args.download_dir).expanduser().resolve(),
                    timeout=args.request_timeout,
                )
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
            report["status"] = "wait_failed"
            report["error"] = str(exc)

    if args.report:
        report_path = Path(args.report).expanduser().resolve()
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(
            json.dumps(report, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print_text(report)
        if report.get("error"):
            print(f"Error: {report['error']}")
    failed_statuses = {"submit_failed", "wait_failed", "error", "interrupted"}
    return 0 if report["status"] not in failed_statuses and not report.get("execution_errors") else 1


if __name__ == "__main__":
    raise SystemExit(main())
