---
name: trellis-prop
description: Create a static 3D prop or unrigged character figure from a project image or written design when the user requests TRELLIS.2. Check, resume, or refine a TRELLIS job and report the resulting GLB and Blender files.
---

# Generate a static 3D asset with TRELLIS.2

Use the current OpenCode conversation model for the request. The `trellis_prop` MCP server queues geometry and PBR generation on a separate worker. The control worker finishes and validates the asset using Blender MCP.

1. Give the asset an ASCII name. Pass a supplied project image as `image_path` and the written design as `prompt`. A text-only job uses the configured image backend or waits for an image. Use one clear object view for generation. Use separate rear or detail views to assess features missing from that view.
2. Set `quality="max"` for a finished high-detail asset, `quality="high"` for 1024 generation with a 2K bake, or `quality="preview"` for a fast 512 draft. Pass explicit overrides only for the user's budget or a targeted correction. The engine supports resolution, per-stage sampler controls, the cascade token ceiling, draft triangle budget, texture bake size, remeshing, and model offload. Keep offload enabled on the typical 24 GB worker.
3. Use the budgeting criteria in `blender-director` and `asset-optimization` when the target has delivery limits. Blender validates geometry, UVs, packed PBR textures and the GLB round trip using the finishing criteria in `materials` and `export-pipeline`. Load `qa-review` and supply a configured vision model ID when independent fidelity review is requested.
4. Call `tools.trellis_prop.submit_asset` once. Show the job ID and status. Follow an active job using `wait_asset` with its latest `revision` as `after`. Report changed progress or queue position. For submission-only requests, return the job ID and status. If successive polls show a queue at rest with no worker intake, report the specific blocker or pending status.
5. Use `resume_asset` after addressing a failure or to supply a project image for `NEEDS_IMAGE`. Use `refine_asset` to change scale, pivot, triangle budget, name, render settings, or reviewer while reusing a verified draft. A new generation request can change the shape sampler, seed, texture bake, or source image.
6. End on `COMPLETED`, `FAILED`, or a verified blocker requiring user action. Report the GLB, BLEND, and preview paths from `artifacts`, the actual cascade resolution, and the validation status. Compare the draft and final views when checking decimation loss.

Use this workflow for static props and unrigged figures based on original or authorized designs. Requests for rigging, animation, or detailed character construction use the relevant Blender production workflow.
