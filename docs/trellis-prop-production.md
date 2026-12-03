# TRELLIS.2 static assets in OpenCode

OpenCode submits an image or written design through `trellis_prop`. The GPU worker generates a textured mesh with the official TRELLIS.2 Python pipeline. The control worker uses Blender MCP to prepare, render, and validate the GLB and BLEND files.

## Install and configure

This checkout already registers the MCP and skill. To add the integration to another project, run the installer from this checkout.

```sh
python3 experiments/trellis_prop/install.py /path/to/project
```

The installer merges the Blender and TRELLIS registrations into the project's `opencode.json`, bundles the relevant skills and runtime, and preserves the selected model and other MCP registrations. Run it again to update the managed files. It also installs this guide under `.opencode/trellis-prop/README.md`.

The control project uses Linux, Python 3.10+ with Pillow, OpenCode, and Blender with the Blender MCP add-on. The GPU host uses the [official TRELLIS.2 checkout and dependencies](https://github.com/microsoft/TRELLIS.2#installation), a compatible NVIDIA GPU, and access to the Hugging Face checkpoints. Prepare Hugging Face access in the GPU worker's Python environment.

Set the local runtime paths and GPU in `.opencode/trellis-prop.json`. Obtain the UUID with `nvidia-smi --query-gpu=uuid,name,memory.free --format=csv`.

```json
{
  "trellis": {
    "source_dir": "/opt/TRELLIS.2",
    "python": "/opt/conda/envs/trellis2/bin/python",
    "gpu_uuid": "GPU-00000000-0000-0000-0000-000000000001"
  }
}
```

The default queue is `output/trellis-props/` and the default dedicated Blender port is 19876. Set `queue_dir` or `blender.port` to give an installation its own queue or port. `trellis.model_revision` pins a Hugging Face snapshot. Use `trellis.weights_dir` to select an existing local weights directory. Keep machine paths, endpoint credentials, and GPU assignments in local configuration.

Start each worker from the project root, then open that project in OpenCode. Use `experiments/trellis_prop/run_trellis_prop.py` as the entry point when working directly in this checkout.

```sh
python3 .opencode/trellis-prop/run_trellis_prop.py worker gpu
python3 .opencode/trellis-prop/run_trellis_prop.py worker control
```

Run the two worker commands in separate terminals. After an update, let active jobs finish and restart both workers. In OpenCode, disconnect and reconnect `trellis_prop` from `/mcps` to refresh its tool schema. `opencode mcp list` shows the connection state. [OpenCode MCP controls](https://opencode.ai/docs/mcp-servers/)

## Generate and choose quality

> Use the TRELLIS.2 skill to generate a static character from `references/my-character.png`. Use the max quality preset, preserve the clothing and silhouette, and follow the job until the GLB and BLEND are validated.

| Preset | Model resolution | Bake | Draft triangle target | Final triangle cap | Sampler steps per stage |
| --- | --- | --- | --- | --- | --- |
| `preview` | `512` | 1024 | 150,000 | 25,000 | Checkpoint defaults |
| `high` | `1024_cascade` | 2048 | 300,000 | 100,000 | 16 |
| `max` | `1536_cascade` | 4096 | 1,000,000 | 500,000 | 24 |

The OpenCode skill chooses `max` for a finished high-detail asset. A direct MCP call without `quality` retains the original 512 and 25,000-triangle defaults. Preview and legacy jobs inherit the worker's draft and bake settings. A model or asset can produce fewer triangles than the targets.

Pass explicit fields to override the preset for one job.

- `resolution` accepts `512`, `1024`, `1024_cascade`, and `1536_cascade`. `max_num_tokens` sets the cascade's token ceiling. The maximum preset uses 98,304. The upstream cascade can lower its grid resolution for a dense asset, and the generation report records the actual grid.
- `sampler` accepts separate `structure`, `shape`, and `texture` objects with `steps`, `guidance_strength`, `guidance_rescale`, and `rescale_t`. Any omitted guidance uses the checkpoint defaults.
- `raw_triangle_budget` and `texture_size` control the O-Voxel bake. `triangle_budget` controls the Blender delivery mesh. Use `remesh: true` to request the official remeshing step. The default preserves the original mesh path for details such as open clothing or thin parts.
- `low_vram` controls model offload and inherits the GPU worker's setting. Offload is enabled by default for a 24 GB worker. A GPU with additional headroom can use resident models. Each job uses one GPU.
- `preview_resolution` and `preview_samples` control Blender's CPU validation renders. The high preset uses 768 pixels and 16 samples. The maximum preset uses 1024 pixels and 24 samples.

With a transparent image, supply one clear view with the entire subject inside the frame. The input preparation trims the transparent margins before resizing. Review the rear and details with the corresponding reference views when available.

## Text inputs and worker placement

For text-only generation, configure an image endpoint in the control project's `.opencode/trellis-prop.json`. The control worker sends `model`, `prompt`, `n`, and `size` as JSON and expects one base64 image in `data[0].b64_json`.

```json
{
  "image_backend": {
    "endpoint": "https://image-server.example/v1/images/generations",
    "model": "your-image-model",
    "api_key_env": "TRELLIS_IMAGE_API_KEY",
    "size": "1024x1024",
    "timeout_sec": 120
  }
}
```

Set the named credential in the control worker's environment. Restart the control worker and reload the MCP after configuring the endpoint. Without an image backend, text jobs wait at `NEEDS_IMAGE` and can continue through `resume_asset` with a project image.

To keep Strata running while both local GPUs are occupied, install the GPU-only package on a separate host.

```sh
python3 experiments/trellis_prop/install.py --gpu-only /path/to/gpu-project
```

Set `queue_dir` in both installations to their mount paths for the same private shared directory. The filesystem needs POSIX locks and atomic renames. Use the same runtime version on both hosts. A single-host job can run as soon as its configured GPU is available. The queue reports `WAITING_FOR_GPU` when the GPU cannot be verified or falls below `trellis.min_free_mib`, which defaults to 22,528 MiB.

When more than one GPU is available, launch one GPU worker per UUID with `worker gpu --gpu-uuid GPU-…`. Each worker takes a separate job from the shared queue, and the GPU lock reserves each device for its assigned job.

## Verify, refine, and compare

OpenCode reports the job ID and follows changes using `wait_asset`. The saved job can be checked later with `status JOB_ID` or `get_asset_status`. Use `resume_asset` after correcting the failed stage. Use `refine_asset` to change scale, pivot, final mesh budget, render settings, or the optional reviewer while reusing the verified draft.

- The generation report records requested and effective resolution, resolved sampling parameters, texture bake settings, GPU memory, and stage timings.
- Blender checks geometry, scale, pivots, triangle budget, UVs, and embedded PBR textures. It reimports the GLB and reopens the packed BLEND. Its reports include front, three-quarter, and rear previews, with silhouette overlap when the draft was decimated.
- Completed technical outputs appear under `generated/`. Supply `reviewer_model` with a configured OpenCode vision model ID to require an independent review of the image and renders. A passing review publishes to `final/`.

Compare presets using the same source image, seed, and delivery settings. The generation reports give time, memory, and actual grid size. Inspect the corresponding render views for fidelity. For a measured Blender-only baseline, the existing `compare JOB_ID --baseline baseline.json` command accepts `technical_passed`, `reference_sha256`, `wall_sec`, `opencode_calls`, and `constraints` containing the prompt, height, pivot, triangle budget, and reviewer model.
