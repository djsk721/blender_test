"""GPU entry point, executed by the configured TRELLIS.2 Python environment."""

from __future__ import annotations

import json
from pathlib import Path, PurePosixPath
import resource
import subprocess
import sys
import time

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from trellis_prop.jobs import record_progress
from trellis_prop.settings import SAMPLER_STAGES


MODEL = "microsoft/TRELLIS.2-4B"


def active_checkpoints(names: tuple[str, ...], resolution: str) -> tuple[str, ...]:
    if resolution == "512":
        return tuple(name for name in names if not name.endswith("_1024"))
    if resolution == "1024":
        return tuple(name for name in names if not name.endswith("_512"))
    return tuple(name for name in names if name != "tex_slat_flow_model_512")


def model_files(weights_config: Path, names: tuple[str, ...]) -> list[str]:
    weights = json.loads(weights_config.read_text(encoding="utf-8"))["args"]["models"]
    files = ["pipeline.json"]
    for name in names:
        entry = PurePosixPath(weights[name])
        if entry.parts[0] == "ckpts" and ".." not in entry.parts:
            files.extend(f"{entry}{extension}" for extension in (".json", ".safetensors"))
    return files


def load_weights(options: dict, names: tuple[str, ...]) -> tuple[Path, str | None]:
    if options["weights_dir"]:
        snapshot = Path(options["weights_dir"])
        missing = [name for name in model_files(snapshot / "pipeline.json", names) if not (snapshot / name).is_file()]
        if missing:
            raise ValueError(f"Local model snapshot is missing checkpoint files: {', '.join(missing)}")
        return snapshot, snapshot.name if snapshot.parent.name == "snapshots" else None
    from huggingface_hub import hf_hub_download, snapshot_download

    config = Path(hf_hub_download(MODEL, "pipeline.json", revision=options["model_revision"]))
    revision = config.parent.name  # Keep the snapshot path, including symlinks to blobs.
    snapshot = snapshot_download(MODEL, revision=revision, allow_patterns=model_files(config, names))
    return Path(snapshot), revision


def source_revision(directory: Path) -> str | None:
    try:
        result = subprocess.run(["git", "-C", str(directory), "rev-parse", "HEAD"],
                                capture_output=True, text=True, timeout=5, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def adapt_dinov3_layers(extractor) -> None:
    """Expose the layer stack expected by the TRELLIS.2 image extractor."""
    model = getattr(extractor, "model", None)
    if hasattr(model, "layer"):
        return
    layers = getattr(getattr(model, "base_model", None), "layer", None)
    if layers is not None:
        # Keep the encoder's existing PyTorch module registration.
        object.__setattr__(model, "layer", layers)


def run(options_path: Path) -> None:
    options = json.loads(options_path.read_text(encoding="utf-8"))
    record_progress(options_path.parent, "runtime_startup", "Starting the PyTorch and TRELLIS.2 runtime")
    if options["source_dir"]:
        sys.path.insert(0, options["source_dir"])
    import torch
    import o_voxel
    from PIL import Image
    from trellis2.pipelines import Trellis2ImageTo3DPipeline

    if torch.cuda.device_count() != 1:
        raise RuntimeError("The worker must have exactly one visible CUDA device")
    active = active_checkpoints(Trellis2ImageTo3DPipeline.model_names_to_load, options["resolution"])

    class JobPipeline(Trellis2ImageTo3DPipeline):
        model_names_to_load = active

    start = time.monotonic()
    record_progress(options_path.parent, "checkpoints", "Preparing TRELLIS.2 checkpoints")
    weights, revision = load_weights(options, active)
    record_progress(options_path.parent, "loading_models", "Loading the TRELLIS.2 models and image encoder")
    pipeline = JobPipeline.from_pretrained(str(weights))
    adapt_dinov3_layers(pipeline.image_cond_model)
    pipeline.low_vram = options.get("low_vram", True)
    pipeline.cuda()
    ready = time.monotonic()
    sampler = options.get("sampler", {})
    sampler_args = {argument: sampler.get(stage, {}) for stage, argument in SAMPLER_STAGES.items()}
    effective_sampler = {stage: getattr(pipeline, argument, {}) | sampler_args[argument]
                         for stage, argument in SAMPLER_STAGES.items()}
    max_num_tokens = options.get("max_num_tokens", 49_152)
    remesh = options.get("remesh", False)
    record_progress(options_path.parent, "image_to_3d", "Generating geometry and PBR textures")
    with torch.no_grad(), Image.open(options["image"]) as source:
        mesh = pipeline.run(source, pipeline_type=options["resolution"], num_samples=1, seed=options["seed"],
                            max_num_tokens=max_num_tokens, **sampler_args)[0]
        effective_resolution = round(1 / mesh.voxel_size)
        source_triangles = mesh.faces.shape[0]
        if mesh.faces.shape[0] > 16777216:
            mesh.simplify(16777216)
        torch.cuda.synchronize()
        generated = time.monotonic()
        low_vram = pipeline.low_vram
        del pipeline
        torch.cuda.empty_cache()
        record_progress(options_path.parent, "exporting_draft", "Exporting the draft GLB")
        # The worker produces a reusable draft. The final triangle budget belongs to Blender.
        textured = o_voxel.postprocess.to_glb(
            vertices=mesh.vertices, faces=mesh.faces, attr_volume=mesh.attrs, coords=mesh.coords, attr_layout=mesh.layout,
            voxel_size=mesh.voxel_size, aabb=[[-0.5] * 3, [0.5] * 3], decimation_target=options["raw_triangle_budget"],
            texture_size=options["texture_size"], remesh=remesh,
            remesh_band=1, remesh_project=0, use_tqdm=True,
        )
        textured.export(str(options_path.parent / "draft.glb"))
        torch.cuda.synchronize()
    finished = time.monotonic()
    report = {
        "model": MODEL, "model_revision": revision, "torch": str(torch.__version__), "cuda": torch.version.cuda,
        "source_revision": source_revision(Path(options["source_dir"])) if options["source_dir"] else None,
        "quality": options.get("quality"), "resolution": options["resolution"],
        "effective_resolution": effective_resolution, "seed": options["seed"], "samples": 1, "low_vram": low_vram,
        "source_triangles": source_triangles, "draft_triangles": len(textured.faces),
        "max_num_tokens": max_num_tokens, "sampler": effective_sampler, "remesh": remesh,
        "raw_triangle_budget": options["raw_triangle_budget"], "texture_size": options["texture_size"],
        "seconds": {"model_load": round(ready - start, 3), "inference": round(generated - ready, 3),
                    "glb_export": round(finished - generated, 3)},
        "peak_torch_reserved_mib": round(torch.cuda.max_memory_reserved() / 1024**2, 2),
        "peak_process_rss_mib": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 2),
    }
    (options_path.parent / "generation.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    run(Path(sys.argv[1]))
