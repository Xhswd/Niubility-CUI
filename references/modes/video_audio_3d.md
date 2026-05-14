# Video, Audio, And 3D Modes

Use this reference for non-image ComfyUI workflows. These modes are capability-first because local support depends heavily on installed models, API nodes, and custom nodes.

## Video

Tasks:

- text-to-video
- image-to-video
- first/last-frame video
- video extension
- frame extraction
- video save/export

Procedure:

1. Run `scripts/scan_capabilities.py`.
2. Check for relevant node classes and model folders.
3. Ask for missing high-impact inputs: prompt, source image/video, duration, aspect ratio, motion intent.
4. Prefer installed workflow templates or known local workflows before inventing a graph.

## Audio

Tasks:

- text-to-music
- audio processing
- volume/EQ
- attach audio to video

Procedure:

1. Scan capabilities.
2. Confirm whether the task is generation or processing.
3. Verify audio-related nodes and model folders.

## 3D

Tasks:

- load/preview 3D assets
- image-to-3D
- export GLB/OBJ/STL
- use 3D render as image/video conditioning

Procedure:

1. Scan capabilities.
2. Confirm input asset or generation goal.
3. Verify 3D node availability and export target.

