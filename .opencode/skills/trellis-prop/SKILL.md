---
name: trellis-prop
description: Generate a finished static 3D prop or unrigged character from a written design or supplied project image using TRELLIS.2. Follow progress, resume or refine the job, and deliver the GLB and Blender files.
---

# Generate a static 3D asset with TRELLIS.2

Use the current OpenCode conversation model for the request. With the project's auto-workers enabled, the `trellis_prop` MCP server starts the image, TRELLIS.2 and Blender work on submission. The workers finish the job even if the conversation closes.

1. Give the asset an ASCII name. For a prompt-only request, send the written design as `prompt` and omit `image_path`. The configured image backend creates a fresh input. If the user supplies a project image, pass that exact path. Use a single clear view of the subject for generation.
2. Set `quality="max"` for a finished high-detail asset, `quality="high"` for 1024 generation with a 2K bake, or `quality="preview"` for a fast 512 draft. Pass explicit overrides only for the user's budget or a targeted correction. The engine supports resolution, per-stage sampler controls, the cascade token ceiling, draft triangle budget, texture bake size, remeshing, and model offload. Keep offload enabled on the typical 24 GB worker.
3. Use the budgeting criteria in `blender-director` and `asset-optimization` when the target has delivery limits. Blender validates geometry, UVs, packed PBR textures and the GLB round trip using the finishing criteria in `materials` and `export-pipeline`. Load `qa-review` and supply a configured vision model ID when independent fidelity review is requested.
4. Call `submit_asset` once. Show the job ID immediately. Continue in the same conversation with `wait_asset(job_id, after=revision, timeout_sec=20)`, replacing `revision` with the value in each response. Send progress to the user as it happens, including the generated `source_image`, sampling phase and step counts, GLB bake and Blender checks. Queue changes and measured free/required VRAM are also observable. A wait timeout is a heartbeat. Continue polling through ordinary GPU contention. For an explicit submission-only request, return the job ID and status.
5. Use `resume_asset` after addressing a failure or to supply a project image for `NEEDS_IMAGE`. Use `refine_asset` to change scale, pivot, triangle budget, name, render settings, or reviewer while reusing a verified draft. A new generation request can change the shape sampler, seed, texture bake, or source image.
6. End on `COMPLETED`, `FAILED`, or a verified blocker requiring user action such as a missing image backend. For worker startup errors, report the affected role and its log path from `workers`. Use `get_asset_status` to reconnect to a previous job by ID. Report the GLB, BLEND, and preview paths from `artifacts`, the actual cascade resolution, and the validation status. Compare the draft and final views when checking decimation loss.

Use this workflow for static props and unrigged figures based on original or authorized designs. Requests for rigging, animation, or detailed character construction use the relevant Blender production workflow.

For a text-only request, the submission arguments are `{"asset_name":"MoonCourt","prompt":"<the user's full design>","quality":"max"}`. For an image request, add `"image_path":"references/image.png"` with the path the user supplied.
