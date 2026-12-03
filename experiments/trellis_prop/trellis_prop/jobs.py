"""Durable, filesystem-backed static prop jobs shared by the two workers."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import asdict, replace
from datetime import datetime, timezone
import fcntl
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import re
import shutil
import struct
import tempfile
import time
from uuid import uuid4

from .settings import PREVIEW_LIMITS, AssetRequest, InputError, Settings, integer


JOB_ID = re.compile(r"[0-9a-f]{32}")
MAX_IMAGE_BYTES = 16 * 1024**2
MAX_GLB_BYTES = 512 * 1024**2
ATTEMPT_LIMIT = 3
MAX_WAIT_SECONDS = 20
STOP_WAITING = frozenset({"NEEDS_IMAGE", "FAILED", "COMPLETED"})
GPU_PENDING_STATES = frozenset({"QUEUED", "WAITING_FOR_GPU", "GENERATING"})
ATTEMPT_PROGRESS = {"MAKING_IMAGE", "GENERATING", "PROCESSING"}
TQDM_LABELS = {
    "image_to_3d": {"Sampling sparse structure", "Sampling shape SLat", "Sampling texture SLat"},
    "exporting_draft": {"Extracting GLB", "Building BVH", "Cleaning mesh", "Parameterizing new mesh",
                        "Sampling attributes", "Finalizing mesh"},
}
TQDM_BAR = re.compile(r"([A-Za-z][A-Za-z ]{1,40}):\s*(\d{1,3})%\|[^|\r\n]*\|\s*(\d+)/(\d+)")
STATUS_MESSAGES = {
    "NEEDS_IMAGE": "Waiting for a reference image",
    "QUEUED_IMAGE": "Queued for image generation",
    "MAKING_IMAGE": "Generating the input image",
    "QUEUED": "Queued for the GPU worker",
    "WAITING_FOR_GPU": "Waiting for the assigned GPU",
    "GENERATING": "Starting TRELLIS.2",
    "RAW_READY": "Draft GLB ready for Blender",
    "PROCESSING": "Starting Blender validation",
    "REVIEW_PENDING": "Queued for independent review",
    "REVIEWING": "Reviewing the rendered asset",
    "FINALIZING": "Publishing verified outputs",
    "COMPLETED": "Finished exporting the Blender and GLB files",
    "FAILED": "Job failed",
}
RETRY_STATES = {
    "image": "QUEUED_IMAGE",
    "generation": "QUEUED",
    "blender": "RAW_READY",
    "review": "REVIEW_PENDING",
    "publish": "FINALIZING",
}


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value) -> None:
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, prefix=".tmp-", encoding="utf-8", delete=False) as out:
        tmp = Path(out.name)
        try:
            json.dump(value, out, ensure_ascii=False, indent=2, allow_nan=False)
            out.write("\n")
            out.flush()
            os.fsync(out.fileno())
            out.close()
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)


def record_progress(attempt: Path, step: str, message: str) -> None:
    write_json(attempt / "progress.json", {"step": step, "message": message, "updated_at": now()})


def attempt_progress(attempt: Path, fallback: dict) -> dict:
    try:
        progress = read_json(attempt / "progress.json")
    except FileNotFoundError:
        return fallback
    labels = TQDM_LABELS.get(progress.get("step"))
    if not labels:
        return progress
    try:
        with (attempt / "generation.log").open("rb") as stream:
            stream.seek(0, os.SEEK_END)
            stream.seek(max(0, stream.tell() - 16_384))
            tail = stream.read(16_384).decode("utf-8", errors="replace")
            updated = os.fstat(stream.fileno()).st_mtime
    except FileNotFoundError:
        return progress
    for match in reversed(list(TQDM_BAR.finditer(tail))):
        stage, percent, done, total = match.groups()
        if stage in labels:
            return progress | {"phase": stage, "completed": int(done), "total": int(total),
                               "percent": int(percent), "message": f"{stage} ({done}/{total}, {percent}%)",
                               "updated_at": datetime.fromtimestamp(updated, timezone.utc).isoformat(timespec="milliseconds")}
    return progress


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for data in iter(lambda: stream.read(1024**2), b""):
            digest.update(data)
    return digest.hexdigest()


def receipt(path: Path, directory: Path) -> dict:
    return {"path": str(path.relative_to(directory)), "sha256": sha256(path), "bytes": path.stat().st_size}


def verified_file(directory: Path, item: dict) -> Path:
    path = (directory / item["path"]).resolve()
    if not path.is_relative_to(directory.resolve()) or not path.is_file():
        raise InputError("Artifact is missing or outside its job directory")
    if path.stat().st_size != item["bytes"] or sha256(path) != item["sha256"]:
        raise InputError(f"Artifact checksum changed: {path.name}")
    return path


@contextmanager
def try_lock(path: Path):
    """The descriptor may be inherited by a job subprocess to fence worker crashes."""
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield None
        else:
            yield fd
    finally:
        os.close(fd)


def machine_lock(name: str) -> Path:
    root = Path(tempfile.gettempdir()) / f"trellis-prop-{os.getuid()}"
    root.mkdir(mode=0o700, exist_ok=True)
    if root.is_symlink() or root.stat().st_uid != os.getuid() or root.stat().st_mode & 0o077:
        raise InputError("Local worker lock directory must belong to the current user and have mode 0700")
    return root / f"{name}.lock"


def read_image(path: Path) -> bytes:
    with path.open("rb") as stream:
        return stream.read(MAX_IMAGE_BYTES + 1)


def save_image(directory: Path, data: bytes, *, kind: str, name: str | None = None) -> dict:
    from PIL import Image, ImageOps, UnidentifiedImageError

    if not 0 < len(data) <= MAX_IMAGE_BYTES:
        raise InputError("Source image must be between 1 byte and 16 MiB")
    try:
        with Image.open(BytesIO(data)) as opened:
            if opened.format not in {"PNG", "JPEG", "WEBP"} or getattr(opened, "n_frames", 1) != 1:
                raise InputError("Supply a single-frame PNG, JPEG or WebP")
            if min(opened.size) < 8 or opened.width * opened.height > 32_000_000:
                raise InputError("Source image dimensions are outside the supported limits")
            image = ImageOps.exif_transpose(opened)
            image = image.convert("RGBA" if "A" in image.getbands() or "transparency" in image.info else "RGB")
            if image.mode == "RGBA":
                alpha = image.getchannel("A")
                if alpha.getextrema()[1] <= 204:
                    raise InputError("The image needs an opaque foreground")
                image = image.crop(alpha.getbbox())
            image.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
            if image.mode == "RGBA" and image.getchannel("A").getextrema()[1] <= 204:
                raise InputError("The image needs an opaque foreground")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise InputError("Source image could not be decoded") from exc
    # Prepare both files out of sight, then update the job's state to reference them.
    with tempfile.TemporaryDirectory(dir=directory, prefix=".image-") as staging:
        staging = Path(staging)
        original = staging / "source.image"
        original.write_bytes(data)
        normalized = staging / "reference.png"
        image.save(normalized, "PNG")
        source = {"kind": kind, "name": name, "original": receipt(original, staging),
                  "normalized": receipt(normalized, staging), "size": list(image.size)}
        original.replace(directory / original.name)
        normalized.replace(directory / normalized.name)
    return source


def inspect_glb(path: Path) -> dict:
    """Check that a static GLB has self-contained mesh and texture data."""
    length = path.stat().st_size
    try:
        with path.open("rb") as stream:
            magic, version, declared = struct.unpack("<4sII", stream.read(12))
            json_size, json_type = struct.unpack("<I4s", stream.read(8))
            if (magic != b"glTF" or version != 2 or declared != length or length > MAX_GLB_BYTES
                    or json_type != b"JSON" or not 0 < json_size <= min(length - 28, 16 * 1024**2)
                    or json_size % 4):
                raise InputError("Invalid GLB 2.0 header")
            asset = json.loads(stream.read(json_size))
            bin_size, bin_type = struct.unpack("<I4s", stream.read(8))
            if bin_type != b"BIN\x00" or bin_size <= 0 or stream.tell() + bin_size != length or bin_size % 4:
                raise InputError("Invalid GLB binary payload")
    except (struct.error, UnicodeError, json.JSONDecodeError) as exc:
        raise InputError("Could not read the GLB container") from exc
    if not isinstance(asset, dict) or not isinstance(asset.get("asset"), dict) or asset["asset"].get("version") != "2.0":
        raise InputError("Missing glTF 2.0 asset metadata")
    if asset.get("skins") or asset.get("animations") or not asset.get("meshes"):
        raise InputError("Expected a static GLB with at least one mesh")
    for kind in ("buffers", "images"):
        if not isinstance(asset.get(kind), list) or not asset[kind]:
            raise InputError(f"GLB must contain embedded {kind}")
        for entry in asset[kind]:
            if not isinstance(entry, dict) or "uri" in entry and not str(entry["uri"]).startswith("data:"):
                raise InputError(f"GLB contains external or malformed {kind}")
    if len(asset["buffers"]) != 1 or "uri" in asset["buffers"][0] or not isinstance(asset["buffers"][0].get("byteLength"), int):
        raise InputError("Expected a single embedded GLB binary buffer")
    if not 0 < asset["buffers"][0]["byteLength"] <= bin_size:
        raise InputError("GLB buffer size exceeds the payload")
    if not asset.get("materials") or not asset.get("textures"):
        raise InputError("GLB must contain the generated material and texture")
    return asset


class JobStore:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.root = settings.queue

    def directory(self, job_id: str) -> Path:
        if not isinstance(job_id, str) or not JOB_ID.fullmatch(job_id):
            raise InputError("Invalid job ID")
        directory = self.root / job_id
        if directory.is_symlink() or not (directory / "job.json").is_file():
            raise InputError(f"Unknown job: {job_id}")
        return directory

    def list(self):
        if not self.root.is_dir():
            return []
        directories = (p for p in self.root.iterdir() if JOB_ID.fullmatch(p.name) and not p.is_symlink()
                       and (p / "job.json").is_file())
        return sorted(directories, key=lambda p: read_json(p / "job.json")["created_at"])

    def _create(self, request: AssetRequest, status: str, prepare=None) -> dict:
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        job_id = uuid4().hex
        with tempfile.TemporaryDirectory(dir=self.root, prefix=".job-") as staging:
            staging = Path(staging)
            job = {"schema": 1, "job_id": job_id, "created_at": now(), "request": asdict(request),
                   "attempts": {}, "timings_sec": {}, "calls": {"image": 0, "trellis": 0, "review": 0}}
            if prepare:
                job.update(prepare(staging))
            self.record(staging, job, status)
            staging.rename(self.root / job_id)
        return self.status(job_id)

    def submit(self, *, request: AssetRequest, image_path: str | None = None) -> dict:
        if image_path is not None:
            path = self.settings.reference_path(image_path)
            data = read_image(path)
            return self._create(request, "QUEUED", lambda directory: {
                "source": save_image(directory, data, kind="reference", name=path.name),
                "generation_queued_at": now(),
            })
        if not request.prompt.strip():
            raise InputError("Provide an image_path or a written prompt")
        return self._create(request, "QUEUED_IMAGE" if self.settings.image_backend else "NEEDS_IMAGE")

    @staticmethod
    def record(directory: Path, job: dict, status: str, *, detail: dict | None = None) -> None:
        job.update(status=status, updated_at=now(), detail=detail)
        write_json(directory / "job.json", job)

    def _gpu_queue(self, job_id: str) -> dict:
        queue = {"ahead": 0}
        for directory in self.list():
            if directory.name == job_id:
                break
            earlier = read_json(directory / "job.json")
            if earlier["status"] not in GPU_PENDING_STATES:
                continue
            if not queue["ahead"]:
                queue["head"] = {"status": earlier["status"], "detail": earlier.get("detail")}
            queue["ahead"] += 1
        return queue

    def status(self, job_id: str, *, include_queue: bool = True) -> dict:
        directory = self.directory(job_id)
        job = read_json(directory / "job.json")
        result = {key: job[key] for key in ("job_id", "status", "detail", "timings_sec", "calls")}
        request = job["request"]
        result.update(asset_name=request["asset_name"], report=str(directory / "job.json"),
                      quality=request.get("quality"), resolution=request["resolution"],
                      triangle_budget=request["triangle_budget"])
        status = job["status"]
        progress = {"step": status.lower(), "message": (job["detail"] or {}).get("message")
                    or STATUS_MESSAGES.get(status, status), "updated_at": job["updated_at"]}
        attempt = job.get("active_attempt")
        if attempt and status in ATTEMPT_PROGRESS:
            progress = attempt_progress(directory / attempt, progress)
        result["progress"] = progress
        if status == "QUEUED" and include_queue:
            result["gpu_queue"] = self._gpu_queue(job_id)
        revision = [status, job["updated_at"], attempt, progress, result.get("gpu_queue")]
        result["revision"] = hashlib.sha256(json.dumps(revision, sort_keys=True).encode()).hexdigest()
        if job.get("parent_job"):
            result["parent_job"] = job["parent_job"]
        if job.get("source"):
            result["source_image"] = str(directory / job["source"]["normalized"]["path"])
        if job.get("raw"):
            result["draft_glb"] = str(directory / job["raw"]["artifact"]["path"])
            result["generation_report"] = str(directory / job["raw"]["report"]["path"])
            result["effective_resolution"] = job["raw"].get("effective_resolution")
        if job.get("published"):
            result["artifacts"] = {key: str(directory / item["path"]) for key, item in job["published"].items()}
        if job.get("technical"):
            result["technical"] = job["technical"]["valid"]
        if job.get("review"):
            result["visual_review"] = job["review"]["verdict"]
        return result

    def wait(self, job_id: str, *, after: str, timeout_sec: int = MAX_WAIT_SECONDS) -> dict:
        if not isinstance(after, str) or not re.fullmatch(r"[0-9a-f]{64}", after):
            raise InputError("after must be the revision from the last job status")
        deadline = time.monotonic() + integer(timeout_sec, "timeout_sec", 1, MAX_WAIT_SECONDS)
        while True:
            result = self.status(job_id)
            changed = result["revision"] != after
            remaining = deadline - time.monotonic()
            if changed or result["status"] in STOP_WAITING or remaining <= 0:
                return result | {"changed": changed}
            time.sleep(min(remaining, 0.5))

    def resume(self, job_id: str, *, image_path: str | None = None) -> dict:
        directory = self.directory(job_id)
        with try_lock(directory / "job.lock") as locked:
            if locked is None:
                return self.status(job_id)
            job = read_json(directory / "job.json")
            target = job["status"]
            if target == "FAILED":
                stage = job["detail"]["stage"]
                if job["attempts"][stage] >= ATTEMPT_LIMIT:
                    raise InputError(f"Retry limit reached for {stage}; submit a new or refined job")
                target = RETRY_STATES[stage]
            if image_path is not None:
                if target not in {"NEEDS_IMAGE", "QUEUED_IMAGE"}:
                    raise InputError("Submit a new job to change an image that has entered generation")
                path = self.settings.reference_path(image_path)
                job["source"] = save_image(directory, read_image(path), kind="reference", name=path.name)
                job["generation_queued_at"] = now()
                target = "QUEUED"
            elif target == "NEEDS_IMAGE" and self.settings.image_backend:
                target = "QUEUED_IMAGE"
            if target == "QUEUED_IMAGE" and not self.settings.image_backend:
                target = "NEEDS_IMAGE"
            if target in RETRY_STATES.values() or target == "NEEDS_IMAGE":
                self.record(directory, job, target)
        return self.status(job_id)

    def refine(self, job_id: str, **updates) -> dict:
        allowed = {"asset_name", "height_m", "pivot", "triangle_budget", "reviewer_model", *PREVIEW_LIMITS}
        if not updates or updates.keys() - allowed:
            raise InputError("Refine only the asset name, scale, pivot, triangle budget, preview settings or reviewer model")
        parent = self.directory(job_id)
        with try_lock(parent / "job.lock") as locked:
            if locked is None:
                raise InputError("The source job is busy; retry after its current stage")
            original = read_json(parent / "job.json")
            if not original.get("raw"):
                raise InputError("Refinement requires a verified draft GLB")
            request = replace(AssetRequest(**original["request"]), **updates)
            raw, source = original["raw"], original["source"]

            def prepare(directory: Path):
                for item in (raw["artifact"], raw["report"], source["normalized"], source["original"]):
                    path = verified_file(parent, item)
                    dest = directory / item["path"]
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(path, dest)
                return {"source": source, "raw": raw, "parent_job": job_id}

            return self._create(request, "RAW_READY", prepare)
