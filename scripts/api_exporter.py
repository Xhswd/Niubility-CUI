#!/usr/bin/env python3
"""Generate minimal Python or JavaScript clients for running a ComfyUI workflow."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from textwrap import dedent

from model_inventory import find_comfyui_path
from workflow_analyzer import analyze


PYTHON_CLIENT = r'''#!/usr/bin/env python3
import argparse
import json
import time
import urllib.parse
import urllib.request


def post_json(url, payload):
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request) as response:
        return json.loads(response.read().decode("utf-8"))


def get_json(url):
    with urllib.request.urlopen(url) as response:
        return json.loads(response.read().decode("utf-8"))


def load_workflow(path):
    with open(path, "r", encoding="utf-8") as handle:
        workflow = json.load(handle)
    if isinstance(workflow, dict) and isinstance(workflow.get("prompt"), dict):
        workflow = workflow["prompt"]
    return workflow


def main():
    parser = argparse.ArgumentParser(description="Run a ComfyUI API workflow.")
    parser.add_argument("workflow", help="Path to API-format ComfyUI workflow JSON")
    parser.add_argument("--base-url", default="http://127.0.0.1:8188")
    parser.add_argument("--client-id", default="comfyui-api-client")
    parser.add_argument("--timeout", type=float, default=600)
    parser.add_argument("--poll", type=float, default=1.0)
    args = parser.parse_args()

    workflow = load_workflow(args.workflow)

    submit = post_json(
        args.base_url.rstrip("/") + "/prompt",
        {"prompt": workflow, "client_id": args.client_id},
    )
    prompt_id = submit["prompt_id"]
    print(f"submitted prompt_id={prompt_id}")

    deadline = time.time() + args.timeout
    while time.time() < deadline:
        history = get_json(args.base_url.rstrip("/") + "/history/" + urllib.parse.quote(prompt_id))
        if prompt_id in history:
            outputs = history[prompt_id].get("outputs", {})
            print(json.dumps(outputs, indent=2, ensure_ascii=False))
            return 0
        time.sleep(args.poll)

    raise TimeoutError(f"Timed out waiting for {prompt_id}")


if __name__ == "__main__":
    raise SystemExit(main())
'''


JAVASCRIPT_CLIENT = r'''#!/usr/bin/env node
import fs from "node:fs/promises";

async function postJson(url, payload) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!response.ok) throw new Error(`${response.status} ${await response.text()}`);
  return response.json();
}

async function getJson(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`${response.status} ${await response.text()}`);
  return response.json();
}

async function loadWorkflow(path) {
  const workflow = JSON.parse(await fs.readFile(path, "utf8"));
  if (workflow && typeof workflow === "object" && workflow.prompt && typeof workflow.prompt === "object") {
    return workflow.prompt;
  }
  return workflow;
}

async function main() {
  const workflowPath = process.argv[2];
  const baseUrl = process.argv[3] || "http://127.0.0.1:8188";
  if (!workflowPath) {
    console.error("Usage: node run_workflow.mjs workflow_api.json [base_url]");
    process.exit(2);
  }

  const workflow = await loadWorkflow(workflowPath);
  const submit = await postJson(`${baseUrl.replace(/\/$/, "")}/prompt`, {
    prompt: workflow,
    client_id: "comfyui-api-client",
  });
  const promptId = submit.prompt_id;
  console.log(`submitted prompt_id=${promptId}`);

  const deadline = Date.now() + 600_000;
  while (Date.now() < deadline) {
    const history = await getJson(`${baseUrl.replace(/\/$/, "")}/history/${encodeURIComponent(promptId)}`);
    if (history[promptId]) {
      console.log(JSON.stringify(history[promptId].outputs || {}, null, 2));
      return;
    }
    await new Promise((resolve) => setTimeout(resolve, 1000));
  }
  throw new Error(`Timed out waiting for ${promptId}`);
}

main().catch((error) => {
  console.error(error);
  process.exit(1);
});
'''


def validate_workflow(path: Path) -> None:
    with path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, dict):
        raise ValueError("Workflow JSON must be an object.")
    if "nodes" in payload:
        raise ValueError("This looks like UI-format JSON. Export ComfyUI workflow in API format first.")


def write_file(path: Path, content: str) -> None:
    path.write_text(dedent(content).lstrip(), encoding="utf-8")
    path.chmod(0o755)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workflow", help="API-format workflow JSON to validate before exporting clients")
    parser.add_argument("--language", choices=["python", "javascript", "both"], default="both")
    parser.add_argument("--output-dir", default="comfyui_api_export")
    parser.add_argument("--comfyui-path", help="Path to ComfyUI root for model validation")
    parser.add_argument("--base-url", default="http://127.0.0.1:8188")
    parser.add_argument("--no-api", action="store_true", help="Do not query running ComfyUI for node validation")
    parser.add_argument("--allow-issues", action="store_true", help="Generate clients even if analysis reports blockers")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    workflow_path = Path(args.workflow).expanduser().resolve()
    if not workflow_path.exists():
        print(f"Workflow not found: {workflow_path}")
        return 2
    try:
        validate_workflow(workflow_path)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"Workflow validation failed: {exc}")
        return 2

    comfyui_path = find_comfyui_path(args.comfyui_path)
    analysis = analyze(
        workflow_path=workflow_path,
        comfyui_path=comfyui_path,
        base_url=None if args.no_api else args.base_url,
        timeout=2.0,
    )
    blockers = [
        item
        for item in analysis["findings"]
        if item["severity"] == "error" or item["type"] == "unresolved_placeholders"
    ]
    if blockers and not args.allow_issues:
        report = {
            "status": "blocked",
            "workflow": str(workflow_path),
            "blockers": blockers,
            "hint": "Fix blockers first, or rerun with --allow-issues to generate clients anyway.",
        }
        if args.json:
            print(json.dumps(report, indent=2, ensure_ascii=False))
        else:
            print("API export blocked:")
            for item in blockers:
                print(f"- {item['type']}: {item['message']}")
            print(report["hint"])
        return 1

    output_dir = Path(args.output_dir).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    written = []
    if args.language in {"python", "both"}:
        target = output_dir / "run_workflow.py"
        write_file(target, PYTHON_CLIENT)
        written.append(str(target))
    if args.language in {"javascript", "both"}:
        target = output_dir / "run_workflow.mjs"
        write_file(target, JAVASCRIPT_CLIENT)
        written.append(str(target))

    manifest = {
        "workflow": str(workflow_path),
        "base_url_default": args.base_url,
        "analysis_findings": analysis["findings"],
        "files": written,
    }
    (output_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    report = {
        "status": "generated",
        "workflow": str(workflow_path),
        "output_dir": str(output_dir),
        "files": written + [str(output_dir / "manifest.json")],
        "analysis_findings": analysis["findings"],
    }
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print("Generated ComfyUI API client files:")
        for path in report["files"]:
            print(f"- {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
