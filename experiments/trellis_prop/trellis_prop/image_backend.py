"""Generate a new reference from the request using the configured image provider."""

from __future__ import annotations

import base64
import binascii
from contextlib import ExitStack
import json
import os
from pathlib import Path
import subprocess
import time
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .generator import probe_gpu
from .jobs import MAX_IMAGE_BYTES, machine_lock, read_image, record_progress, try_lock
from .settings import ImageSettings, InputError


class NoRedirect(HTTPRedirectHandler):
    """Use only the configured endpoint, including when a bearer token is present."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def generate_image(settings: ImageSettings, prompt: str, attempt: Path | None = None,
                   seed: int = 42, job_lock: int | None = None) -> bytes:
    if settings.provider == "comfy_sdxl":
        if attempt is None:
            raise InputError("Local image generation needs a job attempt directory")
        return _local_sdxl(settings, prompt, attempt, seed, job_lock)
    brief = ("Create an original image of the requested character or object. "
             "Show the entire subject in a single view and follow the requested pose and background. "
             "Omit labels, watermarks, and multi-view panels.\n\n" + prompt)
    body = json.dumps({"model": settings.model, "prompt": brief, "n": 1, "size": settings.size}).encode()
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if settings.api_key_env:
        key = os.environ.get(settings.api_key_env)
        if not key:
            raise InputError(f"Set {settings.api_key_env} for the configured image backend")
        headers["Authorization"] = f"Bearer {key}"
    request = Request(settings.endpoint, data=body, headers=headers, method="POST")
    limit = 4 * ((MAX_IMAGE_BYTES + 2) // 3) + 65536
    try:
        with build_opener(NoRedirect).open(request, timeout=settings.timeout_sec) as response:
            payload = response.read(limit + 1)
    except HTTPError as exc:
        raise InputError(f"Image backend returned HTTP {exc.code}") from exc
    except (URLError, TimeoutError) as exc:
        raise InputError("Image backend did not respond successfully") from exc
    if len(payload) > limit:
        raise InputError("Image backend response is too large")
    try:
        images = json.loads(payload)["data"]
        if len(images) != 1:
            raise ValueError("Expected one image")
        return base64.b64decode(images[0]["b64_json"], validate=True)
    except (KeyError, IndexError, TypeError, ValueError, binascii.Error) as exc:
        raise InputError("Image backend must return one image in data[0].b64_json") from exc


def _local_sdxl(settings: ImageSettings, prompt: str, attempt: Path, seed: int, job_lock: int | None) -> bytes:
    source = Path(settings.source_dir)
    if not (source / "nodes.py").is_file() or not (source / "models" / "checkpoints" / settings.model).is_file():
        raise InputError("Check image_backend.source_dir and model: the ComfyUI checkout or SDXL checkpoint is missing")
    config = {"prompt": prompt, "source": str(source), "model": settings.model, "seed": seed,
              "attempt": str(attempt.resolve()), "size": settings.size}
    gpu_uuid = settings.gpu_uuid
    deadline = time.monotonic() + settings.timeout_sec
    output = attempt / "concept.png"
    try:
        with ExitStack() as gpu_slot, (attempt / "image.log").open("ab") as log:
            gpu_lock = gpu_slot.enter_context(try_lock(machine_lock(gpu_uuid))) if gpu_uuid else None
            device = "cpu"
            if gpu_lock is not None:
                try:
                    gpu = probe_gpu(gpu_uuid)
                    if gpu.free_mib >= 3500 and gpu.temperature_c < 88:
                        device = "cuda"
                except InputError:
                    pass  # A CPU-only control host can still create a concept.
            while True:
                if device == "cpu":
                    gpu_slot.close()
                    gpu_lock = None
                record_progress(attempt, "image_loading", f"Loading {settings.model} on {device.upper()}")
                env = {**os.environ, "CUDA_VISIBLE_DEVICES": gpu_uuid if device == "cuda" else "",
                       "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1", "PYTHONDONTWRITEBYTECODE": "1"}
                locks = tuple(fd for fd in (job_lock, gpu_lock) if fd is not None)
                result = subprocess.run(
                    [settings.python, "-u", "-m", "trellis_prop.comfy_image"],
                    input=json.dumps({**config, "device": device}).encode(),
                    cwd=Path(__file__).resolve().parents[1], env=env, stdout=log, stderr=log,
                    pass_fds=locks, timeout=max(0.01, deadline - time.monotonic()),
                )
                if result.returncode == 75 and device == "cuda":
                    device = "cpu"
                    continue
                if result.returncode:
                    raise InputError(f"Local image generation exited with {result.returncode}; see {log.name}")
                break
        return read_image(output)
    except subprocess.TimeoutExpired as exc:
        raise InputError(f"Image generation exceeded {settings.timeout_sec} seconds; see {attempt / 'image.log'}") from exc
    finally:
        output.unlink(missing_ok=True)
