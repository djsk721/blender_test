"""Run the job's fixed TRELLIS.2 entry point on an explicitly selected GPU."""

from __future__ import annotations

import csv
from dataclasses import dataclass, asdict
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

from .jobs import read_json, write_json
from .settings import InputError, Settings


MIN_TOTAL_VRAM_MIB = 22889  # 24 GB in MiB, including 24 GB boards that reserve some memory.


@dataclass(frozen=True)
class GPU:
    uuid: str
    name: str
    total_mib: int
    used_mib: int
    free_mib: int
    temperature_c: int


def probe_gpu(uuid: str) -> GPU:
    try:
        result = subprocess.run(
            ["nvidia-smi", "--id", uuid, "--query-gpu=uuid,name,memory.total,memory.used,memory.free,temperature.gpu",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, check=True, timeout=5,
        )
        device, name, *numbers = [v.strip() for v in next(csv.reader(result.stdout.splitlines()))]
        if device != uuid or len(numbers) != 4:
            raise ValueError("Unexpected device")
        return GPU(device, name, *map(int, numbers))
    except (OSError, subprocess.SubprocessError, StopIteration, ValueError) as exc:
        raise InputError("NVIDIA driver or selected GPU could not be verified") from exc


def gpu_wait_reason(gpu: GPU, minimum: int) -> dict | None:
    measured = {"gpu": asdict(gpu), "min_free_mib": minimum}
    if gpu.total_mib < MIN_TOTAL_VRAM_MIB or gpu.temperature_c >= 88:
        return {"code": "GPU_UNAVAILABLE", "message": "A healthy GPU with at least 24 GB is required", **measured}
    if gpu.free_mib < minimum:
        return {"code": "GPU_MEMORY", "message": "Waiting for sufficient free VRAM on the assigned GPU", **measured}
    return None


def generation_failure(log_path: Path, returncode: int) -> str:
    with log_path.open("rb") as stream:
        stream.seek(max(0, stream.seek(0, os.SEEK_END) - 16384))
        lines = stream.read().decode("utf-8", errors="replace").splitlines()
    for line in reversed(lines):
        if line.startswith(("torch.", "RuntimeError:", "ValueError:", "MemoryError:", "OSError:",
                            "ModuleNotFoundError:", "ImportError:", "huggingface_hub.")):
            return f"TRELLIS.2 failed: {line[:580]} (see generation.log)"
    if returncode < 0:
        return f"TRELLIS.2 stopped on signal {-returncode}; see host and generation logs"
    return f"TRELLIS.2 exited with code {returncode}; see generation.log"


def generate_glb(settings: Settings, request: dict, image: Path, attempt: Path, gpu: GPU, locks: tuple[int, ...]) -> dict:
    config = settings.trellis
    source = (settings.project / Path(config.source_dir).expanduser()).resolve() if config.source_dir else None
    if source is not None and not (source / "trellis2" / "pipelines").is_dir():
        raise InputError("trellis.source_dir must point to the official TRELLIS.2 checkout")
    python = sys.executable
    if config.python:
        configured = Path(config.python).expanduser()
        if configured.is_absolute() or "/" in config.python:
            python = str((settings.project / configured).absolute())
        else:
            python = shutil.which(config.python) or config.python
    weights = (settings.project / Path(config.weights_dir).expanduser()).resolve() if config.weights_dir else None
    if weights is not None and not (weights / "pipeline.json").is_file():
        raise InputError("trellis.weights_dir must contain a TRELLIS.2 pipeline.json")
    options = {
        "image": str(image), "quality": request.get("quality"), "resolution": request["resolution"], "seed": request["seed"],
        "source_dir": str(source) if source else None, "weights_dir": str(weights) if weights else None,
        "model_revision": config.model_revision,
        "raw_triangle_budget": request.get("raw_triangle_budget") or config.raw_triangle_budget,
        "texture_size": request.get("texture_size") or config.texture_size,
        "max_num_tokens": request.get("max_num_tokens") or 49_152,
        "sampler": request.get("sampler") or {},
        "remesh": bool(request.get("remesh")),
        "low_vram": config.low_vram if request.get("low_vram") is None else request["low_vram"],
    }
    path = attempt / "generation_spec.json"
    write_json(path, options)
    env = os.environ.copy()
    env["CUDA_VISIBLE_DEVICES"] = gpu.uuid
    env.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")
    worker = Path(__file__).with_name("trellis_runtime.py")
    deadline = time.monotonic() + config.timeout_sec
    peak_used = gpu.used_mib
    log_path = attempt / "generation.log"
    with log_path.open("w", encoding="utf-8") as log:
        with subprocess.Popen([python, "-u", str(worker), str(path)], cwd=source or settings.project, env=env,
                              stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, pass_fds=locks) as child:
            try:
                while child.poll() is None:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise InputError("TRELLIS.2 generation timed out; see generation.log")
                    try:
                        child.wait(timeout=min(remaining, 1.0))
                    except subprocess.TimeoutExpired:
                        try:
                            peak_used = max(peak_used, probe_gpu(gpu.uuid).used_mib)
                        except InputError:
                            # A transient monitoring failure does not replace the worker's result.
                            pass
            finally:
                if child.poll() is None:
                    child.terminate()
                    try:
                        child.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        child.kill()
                        child.wait()
            if child.returncode:
                raise InputError(generation_failure(log_path, child.returncode))
    result = read_json(attempt / "generation.json")
    result["gpu"] = asdict(gpu) | {"peak_device_used_mib_sampled": peak_used}
    return result
