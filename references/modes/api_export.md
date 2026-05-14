# API Export Mode

Use this mode when the user wants to call a ComfyUI workflow from Python, JavaScript, a backend service, batch job, or another app.

## Default Procedure

1. Confirm the workflow is API-format JSON. If it is UI-format, ask the user to export API format from ComfyUI.
2. Run `scripts/workflow_analyzer.py WORKFLOW --comfyui-path COMFYUI_PATH` to catch missing models, placeholders, or broken links first.
3. Ask the user to confirm language and output directory.
4. Run `scripts/api_exporter.py WORKFLOW --language both --output-dir OUTPUT_DIR --comfyui-path COMFYUI_PATH` unless the user requested one language.
5. Explain generated files and endpoint assumptions.

`api_exporter.py` now blocks export when analysis finds missing models, missing nodes, broken links, or unresolved placeholders. Use `--allow-issues` only after the user explicitly accepts that the generated client may not run yet.

## Output Expectations

- State the default ComfyUI base URL.
- State that input upload support may need to be added for workflows with `LoadImage` nodes.
- Include the generated client path and how it waits for `/history/{prompt_id}`.
- If the workflow contains placeholders, stop before export or export with a clear warning.
- If ComfyUI API is unreachable, treat that as a warning for export, not an automatic blocker; the generated client still assumes the default base URL unless changed.
