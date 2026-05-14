# Workflow Diagnosis Mode

Use this mode when the user provides a workflow JSON, an execution error, missing-node warning, missing-model warning, or asks what a workflow does.

## Default Procedure

1. Run `scripts/interaction_plan.py "USER REQUEST"` if it is unclear whether the user wants report-only or repairs.
2. Run `scripts/scan_capabilities.py` when the ComfyUI path or API state is unknown.
3. Run `scripts/workflow_analyzer.py WORKFLOW --comfyui-path COMFYUI_PATH`.
4. Run `scripts/node_inventory.py --comfyui-path COMFYUI_PATH --workflow WORKFLOW` if missing node classes may be involved.
5. Report findings in severity order:
   - invalid workflow format
   - missing nodes
   - missing models
   - unresolved placeholders
   - broken links
   - API unreachable or incomplete local scan
6. Give a repair plan. Ask before modifying the workflow file.
7. If a repaired workflow is generated, run `scripts/preflight_report.py` on the repaired copy before suggesting execution.

For an automated repair plan with local model candidates and missing-node install suggestions, run:

```bash
python3 scripts/workflow_repair_plan.py WORKFLOW --comfyui-path COMFYUI_PATH
```

For safe automatic repairs, write a new workflow file:

```bash
python3 scripts/workflow_patch.py WORKFLOW \
  --output FIXED_WORKFLOW \
  --model MODEL_NAME \
  --positive POSITIVE_PROMPT \
  --negative NEGATIVE_PROMPT
```

Use `--set NODE_ID.input=value` for targeted repairs after identifying the exact node/input from `workflow_analyzer.py`.

After writing the repaired copy:

```bash
python3 scripts/preflight_report.py "REPAIRED WORKFLOW CHECK" \
  --workflow FIXED_WORKFLOW \
  --comfyui-path COMFYUI_PATH
```

## Repair Guidance

- Missing model: identify expected model folder and suggest the smallest download or path fix.
- Missing node: prefer ComfyUI Manager when installed; otherwise give the likely custom-node search term and security caveat.
- For missing-node package suggestions, run `scripts/manager_helper.py --comfyui-path COMFYUI_PATH --workflow WORKFLOW`.
- Placeholder: ask for the required value or propose local candidates from `model_inventory.py`.
- Broken link: explain source and target node IDs; write a repaired copy only after approval.
- UI-format workflow: ask the user to export API format before running, but UI format can still be inspected.
- Never overwrite the original workflow unless the user explicitly asks for that exact file to be changed.
