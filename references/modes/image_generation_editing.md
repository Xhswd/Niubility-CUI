# Image Generation And Editing Mode

Use this mode for txt2img, img2img, inpainting, outpainting, ControlNet, upscaling, background replacement, product/e-commerce images, model photos, virtual try-on, style transfer, and image post-processing.

This mode is the new entry point. The preserved v1 assistant at `references/comfyui-assistant-v1/SKILL.md` is the detailed legacy flow for image/e-commerce generation and should be loaded only when the task reaches model/workflow/prompt generation details.

## Default Procedure

1. Route and clarify the task.
   - If the user's goal is clear, do not show a broad function menu.
   - Ask only for missing required inputs such as prompt, source image, mask image, or output style.
   - For a repeatable checkpoint plan, run:

   ```bash
   python3 scripts/interaction_plan.py "USER TASK"
   ```

2. Scan local capability.

   ```bash
   python3 scripts/scan_capabilities.py --comfyui-path COMFYUI_PATH
   python3 scripts/model_inventory.py --comfyui-path COMFYUI_PATH --files
   ```

   For a standard single-image job, use the end-to-end wrapper:

   ```bash
   python3 scripts/image_job.py "USER TASK OR PROMPT" \
     --comfyui-path COMFYUI_PATH \
     --output-dir OUTPUT_DIR
   ```

   Add `--run` only when the ComfyUI API is reachable and the user wants immediate generation.

3. Choose workflow family.
   - txt2img: no input image.
   - img2img: source image transformation.
   - inpainting: source image plus mask.
   - ControlNet: source image or structure control.
   - upscale: existing image to higher resolution.
   - e-commerce: product, model, background replacement, or try-on.

   List available templates and saved workflows when the choice is not obvious:

   ```bash
   python3 scripts/workflow_catalog.py --comfyui-path COMFYUI_PATH
   ```

   Prefer the compatibility recommender when local model/workflow choices matter:

   ```bash
   python3 scripts/compat_recommender.py "USER TASK" \
     --comfyui-path COMFYUI_PATH
   ```

   Show the recommended local model/workflow candidates to the user and ask which one to use. If missing requirements are reported, ask whether to report only, choose another local path, or approve a download/install flow.

4. Load v1 details when needed.
   - Use `references/comfyui-assistant-v1/SKILL.md` for model recommendation, LoRA handling, prompt generation, old workflow template selection, and e-commerce scene templates.
   - Use v1 scripts and templates from `references/comfyui-assistant-v1/` when they are still the most direct implementation path.

5. Prepare workflow from template.

   ```bash
   python3 scripts/workflow_prepare.py TEMPLATE \
     --output READY_WORKFLOW \
     --model MODEL_NAME \
     --positive POSITIVE_PROMPT \
     --negative NEGATIVE_PROMPT
   ```

   Add image, mask, ControlNet, seed, sampler, size, denoise, and LoRA arguments when the selected workflow supports them.

6. Validate before running.

   ```bash
   python3 scripts/workflow_analyzer.py READY_WORKFLOW --comfyui-path COMFYUI_PATH
   ```

   Then generate a user-facing preflight report and ask for confirmation:

   ```bash
   python3 scripts/preflight_report.py "USER TASK" \
     --workflow READY_WORKFLOW \
     --comfyui-path COMFYUI_PATH \
     --model MODEL_NAME \
     --positive POSITIVE_PROMPT \
     --negative NEGATIVE_PROMPT \
     --output-dir OUTPUT_DIR
   ```

7. Run only if ComfyUI API is reachable.

   ```bash
   python3 scripts/workflow_runner.py READY_WORKFLOW \
     --download-dir OUTPUT_DIR \
     --report RUN_REPORT
   ```

## TUI Choices

Use compact choices only for real decisions:

- workflow family: txt2img, img2img, inpainting, ControlNet, upscale, e-commerce
- local model candidate
- e-commerce scene
- run now vs prepare workflow only
- one output vs batch variants

Avoid asking for a technical category when the user already stated it, such as "white-background product image" or "replace the background".

## Output

For a prepared workflow:

- prepared workflow path
- model used
- prompt summary
- validation status

For a completed run:

- prompt_id
- output filenames or downloaded paths
- report path
- important parameters for reproduction

## Failure Handling

- If no compatible model is found, show local inventory first, then suggest download.
- If placeholders remain after preparation, stop and ask for the missing values.
- If API is unreachable, save the ready workflow and explain how to run it after starting ComfyUI.
- If a workflow uses UI-format JSON, ask for API-format export or convert only if conversion is explicitly supported by existing tooling.
