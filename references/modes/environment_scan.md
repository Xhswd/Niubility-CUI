# Environment And Capability Scan Mode

Use this mode when the user asks what their ComfyUI can do, before choosing local workflows, or when a task depends on installed models, custom nodes, templates, GPU, or server state.

## Default Procedure

1. Locate ComfyUI.
   - Prefer an explicit path from the user.
   - Otherwise use `COMFYUI_PATH`, current directory, `~/ComfyUI`, `~/Hogen/code/ComfyUI`, `/workspace/ComfyUI`, and `/opt/ComfyUI`.
2. Run:

   ```bash
   python3 scripts/scan_capabilities.py --comfyui-path COMFYUI_PATH
   ```

3. If the user needs model details, run:

   ```bash
   python3 scripts/model_inventory.py --comfyui-path COMFYUI_PATH --files
   ```

4. If custom nodes matter, run:

   ```bash
   python3 scripts/node_inventory.py --comfyui-path COMFYUI_PATH
   ```

## Output

Report:

- ComfyUI path.
- Whether the API is reachable.
- GPU/device summary when available.
- Custom node count and whether ComfyUI Manager is installed.
- Model categories and notable missing categories for the user's task.
- Saved workflow count.
- Next recommended action.

## Decision Rules

- If API is unreachable but directory scan works, continue with static analysis and say API verification is incomplete.
- If ComfyUI is installed but not running and the user wants execution, ask before starting the server.
- If ComfyUI is not found, offer install or ask for the path.
- Do not recommend downloads until local compatible models have been checked.

