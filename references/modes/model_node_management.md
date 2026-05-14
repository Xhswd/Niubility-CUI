# Model And Node Management Mode

Use this mode when the user asks about installed models, missing models, custom nodes, model folders, downloads, LoRAs, VAEs, ControlNet, or ComfyUI Manager.

## Default Procedure

1. Run `scripts/interaction_plan.py "USER REQUEST"` if the management scope is ambiguous.
2. Run `scripts/scan_capabilities.py`.
3. Run `scripts/model_inventory.py --files` when the user needs model names or model folder details.
4. Run `scripts/node_inventory.py` when custom nodes or missing nodes are relevant.
5. Run `scripts/manager_helper.py` when a workflow has missing node classes and you need package-level suggestions.
6. Recommend the smallest change:
   - move file to correct folder
   - update workflow model name
   - install one missing custom node
   - start ComfyUI to verify `/object_info`
7. Ask before downloading, installing, updating, moving, deleting, or overwriting anything.

## Model Folder Rules

Common folders:

- checkpoints
- diffusion_models or unet
- loras
- vae
- clip
- text_encoders
- clip_vision
- controlnet
- upscale_models
- embeddings

Always verify local folders before recommending downloads.

## Confirmation Rules

- For downloads, show source, destination folder, expected model category, and whether a mirror will be used.
- For custom nodes, show the package/repository name and warn that custom node code executes locally.
- For file moves, show source and destination before moving.
- For deletes, require explicit user wording; prefer quarantine/move over deletion.
