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

Open the project in OpenCode and select your conversation model. The project MCP command ends in `mcp --auto-workers control gpu`. Submitting work starts the required local workers, including Blender finishing. The workers continue if the session disconnects and exit after the queue drains. After a configuration update, disconnect and reconnect `trellis_prop` in OpenCode's `/mcps` panel. [OpenCode MCP controls](https://opencode.ai/docs/mcp-servers/)

For a split deployment, set the control project's command to end in `mcp --auto-workers control`. Run `python3 .opencode/trellis-prop/run_trellis_prop.py worker gpu` on the GPU host with access to the shared queue. For older manually started workers, finish active jobs and close the workers before using the new local configuration.

## Generate and choose quality

> Use the TRELLIS.2 skill to generate a static character from `references/my-character.png`. Use the max quality preset, preserve the clothing and silhouette, and follow the job until the GLB and BLEND are validated.

| Preset | Model resolution | Bake | Draft triangle target | Final triangle cap | Sampler steps per stage |
| --- | --- | --- | --- | --- | --- |
| `preview` | `512` | 1024 | 150,000 | 25,000 | Checkpoint defaults |
| `high` | `1024_cascade` | 2048 | 300,000 | 100,000 | 16 |
| `max` | `1536_cascade` | 4096 | 1,000,000 | 500,000 | 24 |

The OpenCode skill chooses `max` for a finished high-detail asset. Set `text_quality` to apply a project default even when the conversation model omits the preset on a text-only submission. An explicit preset or resolution takes precedence. Direct image submissions without a preset default to 512 and 25,000 triangles. Preview and legacy jobs inherit the worker's draft and bake settings. A model or asset can produce fewer triangles than the targets.

Pass explicit fields to override the preset for one job.

- `resolution` accepts `512`, `1024`, `1024_cascade`, and `1536_cascade`. `max_num_tokens` sets the cascade's token ceiling. The maximum preset uses 98,304. The upstream cascade can lower its grid resolution for a dense asset, and the generation report records the actual grid.
- `sampler` accepts separate `structure`, `shape`, and `texture` objects with `steps`, `guidance_strength`, `guidance_rescale`, and `rescale_t`. Any omitted guidance uses the checkpoint defaults.
- `raw_triangle_budget` and `texture_size` control the O-Voxel bake. `triangle_budget` controls the Blender delivery mesh. Use `remesh: true` to request the official remeshing step. The default preserves the original mesh path for details such as open clothing or thin parts.
- `low_vram` controls model offload and inherits the GPU worker's setting. Offload is enabled by default for a 24 GB worker. A GPU with additional headroom can use resident models. Each job uses one GPU.
- `preview_resolution` and `preview_samples` control Blender's CPU validation renders. The high preset uses 768 pixels and 16 samples. The maximum preset uses 1024 pixels and 24 samples.

With a transparent image, supply one clear view with the entire subject inside the frame. The input preparation trims the transparent margins before resizing. Review the rear and details with the corresponding reference views when available.

## Text inputs and worker placement

The local `comfy_sdxl` image backend starts a single inference process from the installed ComfyUI checkout for each text submission. Put the SDXL checkpoint under the checkout's `models/checkpoints/` and set these fields in `.opencode/trellis-prop.json`.

```json
{
  "text_quality": "max",
  "image_backend": {
    "provider": "comfy_sdxl",
    "python": "/path/to/comfy-env/bin/python",
    "source_dir": "/path/to/ComfyUI",
    "model": "animagine-xl-3.1.safetensors",
    "gpu_uuid": "GPU-00000000-0000-0000-0000-000000000001",
    "size": "1024x1024",
    "timeout_sec": 3600
  }
}
```

The image stage uses the job seed, checks free VRAM, and takes the same GPU lock used by TRELLIS. It can sample on CPU when the GPU is unavailable. The image process exits and releases its memory before its output becomes the input to TRELLIS.2. Submitting an image path skips concept generation.

> Use the trellis-prop skill to create one original adult Western high-fantasy elf princess. Start from my text alone and generate a new full-body concept image with auburn hair, pointed ears, a silver crescent crown and a sapphire court gown. Use TRELLIS.2 max quality, show progress, and follow the job until Blender validates and saves the GLB and BLEND.

For an HTTP image backend, the control worker sends `model`, `prompt`, `n`, and `size` as JSON and expects one base64 image in `data[0].b64_json`.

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

Set the named credential in the control worker's environment. Without an image backend, text jobs wait at `NEEDS_IMAGE` and can continue through `resume_asset` with a project image.

To use a separate GPU host, install the GPU-only package there.

```sh
python3 experiments/trellis_prop/install.py --gpu-only /path/to/gpu-project
```

Set `queue_dir` in both installations to their mount paths for the same private shared directory. The filesystem needs POSIX locks and atomic renames. Use the same runtime version on both hosts. A single-host job can run as soon as its configured GPU is available. The queue reports `WAITING_FOR_GPU` when the GPU cannot be verified or falls below `trellis.min_free_mib`, which defaults to 22,528 MiB.

When more than one GPU is available, launch one GPU worker per UUID with `worker gpu --gpu-uuid GPU-…`. Each worker takes a separate job from the shared queue, and the GPU lock reserves each device for its assigned job.

## Verify, refine, and compare

OpenCode reports the job ID and follows changes using `wait_asset`. To reconnect, ask OpenCode to follow that job ID. The status includes diffusion steps, active TRELLIS stages, GPU wait reasons and Blender checks as each becomes available. A read-only terminal view is also available via `python3 experiments/trellis_prop/run_trellis_prop.py status JOB_ID --watch` in the source checkout. Use `resume_asset` after correcting the failed stage. Use `refine_asset` to change scale, pivot, final mesh budget, render settings, or the optional reviewer while reusing the verified draft.

- The generation report records requested and effective resolution, resolved sampling parameters, texture bake settings, GPU memory, and stage timings.
- Blender checks geometry, scale, pivots, triangle budget, UVs, and embedded PBR textures. It reimports the GLB and reopens the packed BLEND. Its reports include front, three-quarter, and rear previews, with silhouette overlap when the draft was decimated.
- Completed technical outputs appear under `generated/`. Supply `reviewer_model` with a configured OpenCode vision model ID to require an independent review of the image and renders. A passing review publishes to `final/`.

Compare presets using the same source image, seed, and delivery settings. The generation reports give time, memory, and actual grid size. Inspect the corresponding render views for fidelity. For a measured Blender-only baseline, the existing `compare JOB_ID --baseline baseline.json` command accepts `technical_passed`, `reference_sha256`, `wall_sec`, `opencode_calls`, and `constraints` containing the prompt, height, pivot, triangle budget, and reviewer model.

## Share two RTX 3090s with Strata Qwen

On this host, OpenCode uses `strata/sc117-qwen38-abliterated-iq3_s#none`. The Strata profile `sc117-iq3_s-trellis` loads the existing 3-bit Qwen checkpoint on both cards. It reserves 14,336 MiB per card when sizing the expert cache and reads prompts in chunks of 2,048 tokens. After loading and verifying Qwen, `nvidia-smi` reported 13,050 MiB free on GPU 0 and 13,147 MiB free on GPU 1. The original profile left 4,194 MiB and 4,289 MiB free. Free memory varies with other applications. The smaller expert cache can slow Qwen inference. TRELLIS quality settings are independent.

This project's `trellis` section sets `low_vram: true` and `min_free_mib: 12800`. Both max character tests started with 13,034 MiB free. The text-only test added up to 11,893 MiB of sampled board usage, and the reference test reached 12,060 MiB of peak PyTorch reserved memory. The 12.5 GiB admission threshold leaves room for CUDA overhead. The primary `gpu_uuid` is GPU 0, and the optional `fallback_gpu_uuids` list contains GPU 1. The worker checks the device lock and free memory in this order and keeps the requested resolution, sampling and texture settings. Dense scenes can require more VRAM during generation.

The profile is already installed on this host. On another Strata installation with the same model, copy the installed Qwen run configuration once. Adjust the source path for that installation.

```sh
python3 - <<'PY'
import json
from pathlib import Path

directory = Path.home() / ".local/share/strata/install"
source = directory / "strata-sc117-iq3_s-clean.json"
target = directory / "strata-sc117-iq3_s-trellis.json"
config = json.loads(source.read_text())
args = config["args"]
for flag, value in [("--vram-reserve-mib", "14336"), ("--prefill", "2048")]:
    if flag in args:
        args[args.index(flag) + 1] = value
    else:
        args.extend([flag, value])
with target.open("x") as output:
    json.dump(config, output, indent=2)
    output.write("\n")
PY
strata profile create sc117-iq3_s-trellis --from-config "$HOME/.local/share/strata/install/strata-sc117-iq3_s-trellis.json"
```

For a server already listening on the configured port, check `strata status` and let active requests finish. Stop that instance through its own terminal (Ctrl+C) or `strata runtime stop --profile NAME` for a managed instance. Start the shared profile once, then check the free memory and select Qwen in OpenCode.

```sh
strata runtime start --profile sc117-iq3_s-trellis --wait 1200
strata runtime status --profile sc117-iq3_s-trellis
nvidia-smi --query-gpu=index,uuid,memory.free --format=csv
opencode run --model 'strata/sc117-qwen38-abliterated-iq3_s#none' 'Use no tools. Reply QWEN_CONNECTED.'
```

The managed runtime continues serving when its launch terminal closes. To return to the original Qwen memory allocation on this host, let active work finish and run the following commands.

```sh
strata runtime stop --profile sc117-iq3_s-trellis
strata runtime start --profile sc117-iq3_s-clean --wait 1200
```
