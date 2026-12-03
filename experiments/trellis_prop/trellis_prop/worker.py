"""Claim jobs independently from the OpenCode and Strata processes."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import replace
from datetime import datetime
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from threading import Thread
import time
import traceback
from uuid import uuid4

from .generator import generate_glb, gpu_wait_reason, probe_gpu
from .jobs import (
    ATTEMPT_LIMIT, GPU_PENDING_STATES, STOP_WAITING, JobStore, inspect_glb, machine_lock, now, read_json,
    receipt, save_image, try_lock, verified_file, write_json,
)
from .settings import InputError, Settings, TrellisSettings


INTERRUPTED = {"MAKING_IMAGE": "image", "GENERATING": "generation", "PROCESSING": "blender", "REVIEWING": "review"}
STATES = {
    "gpu": GPU_PENDING_STATES,
    "control": {"QUEUED_IMAGE", "MAKING_IMAGE", "RAW_READY", "PROCESSING",
                "REVIEW_PENDING", "REVIEWING", "FINALIZING"},
}


def _elapsed(since: str) -> float:
    return round(max(0, (datetime.fromisoformat(now()) - datetime.fromisoformat(since)).total_seconds()), 3)


def ensure_workers(store: JobStore, roles: tuple[str, ...]) -> dict:
    """Keep one detached worker per requested role for this queue while jobs are active."""
    logs = store.root / ".workers"
    entry = Path(__file__).resolve().parents[1] / "run_trellis_prop.py"
    result = {}
    for role in roles:
        log_path = logs / f"{role}.log"
        result[role] = {"log": str(log_path)}
        try:
            logs.mkdir(mode=0o700, exist_ok=True)
            with try_lock(logs / f"{role}.lock") as fd:
                if fd is None:
                    continue
                if role == "control" and not (store.settings.project / ".opencode/mcp/blender/mcp_wrapper.py").is_file():
                    raise InputError("Install Blender MCP in the control project to start its worker")
                # The detached child inherits the already-locked description across exec.
                # Closing our copy after Popen leaves the lock held until the worker exits.
                command = [sys.executable, "-u", str(entry), "--project", str(store.settings.project),
                           "worker", role, "--managed-fd", str(fd), "--managed-queue", str(store.root)]
                with log_path.open("ab") as log:
                    child = subprocess.Popen(command, cwd=store.settings.project, stdin=subprocess.DEVNULL,
                                             stdout=log, stderr=subprocess.STDOUT, start_new_session=True, pass_fds=(fd,))
                Thread(target=child.wait, daemon=True).start()
        except (OSError, ValueError) as exc:
            # Keep the job ID and allow a later status call to retry startup.
            result[role]["error"] = str(exc)
    return result


@contextmanager
def select_gpu(config: TrellisSettings):
    skipped = []
    for uuid in (config.gpu_uuid, *config.fallback_gpu_uuids):
        if not uuid:
            continue
        with try_lock(machine_lock(uuid)) as fd:
            if fd is None:
                skipped.append({"gpu_uuid": uuid, "code": "GPU_BUSY", "message": "Another worker owns this GPU"})
                continue
            try:
                gpu = probe_gpu(uuid)
            except InputError as exc:
                skipped.append({"gpu_uuid": uuid, "code": "GPU_UNAVAILABLE", "message": str(exc)})
                continue
            reason = gpu_wait_reason(gpu, config.min_free_mib)
            if reason is None:
                yield gpu, fd, skipped
                return
            if reason["code"] == "GPU_MEMORY":
                reason["message"] = f"{gpu.free_mib} MiB free, {config.min_free_mib} MiB required"
            skipped.append({"gpu_uuid": uuid, **reason})
    yield None, None, skipped


class Worker:
    def __init__(self, store: JobStore):
        self.store = store
        self.settings = store.settings

    def drain(self, role: str, fd: int, poll_sec: float) -> None:
        def active_jobs():
            return any(read_json(path / "job.json")["status"] not in STOP_WAITING for path in self.store.list())

        previous_error = None
        try:
            while active_jobs():
                # Keep the queue for which our lock was acquired, even when the
                # project's defaults change. A running phase keeps its settings.
                try:
                    self.settings = replace(Settings.load(self.settings.project), queue=self.store.root)
                    self.store.settings = self.settings
                except (OSError, ValueError) as exc:
                    if str(exc) != previous_error:
                        print(f"Waiting for valid worker settings: {exc}", file=sys.stderr, flush=True)
                    previous_error = str(exc)
                    time.sleep(poll_sec)
                    continue
                previous_error = None
                if not self.tick(role):
                    time.sleep(poll_sec)
        finally:
            os.close(fd)
        # A concurrent submit may have seen our lock between the final scan
        # and its release. Recheck after handing off ownership.
        if active_jobs():
            ensure_workers(self.store, (role,))

    def tick(self, role: str) -> bool:
        """Advance one runnable phase, or report false when there is no runnable work."""
        for directory in self.store.list():
            if read_json(directory / "job.json")["status"] not in STATES[role]:
                continue
            with try_lock(directory / "job.lock") as lock:
                if lock is None:
                    continue
                job = read_json(directory / "job.json")
                status = job["status"]
                if status not in STATES[role]:
                    continue
                if status in INTERRUPTED:
                    self.fail(directory, job, INTERRUPTED[status],
                              InputError("The previous worker was interrupted; resume this job to retry"),
                              code="WORKER_INTERRUPTED")
                    return True
                if role == "gpu":
                    return self._generate(directory, job, lock)
                if status == "RAW_READY":
                    if self._blender(directory, job):
                        return True
                    continue
                if status == "QUEUED_IMAGE":
                    self._image(directory, job, lock)
                elif status == "REVIEW_PENDING":
                    self._review(directory, job)
                else:
                    self._publish(directory, job)
                return True
        return False

    def _begin(self, directory: Path, job: dict, stage: str, status: str) -> Path:
        used = job["attempts"].get(stage, 0) + 1
        if used > ATTEMPT_LIMIT:
            raise InputError(f"Retry limit reached for {stage}")
        attempt = directory / "attempts" / f"{stage}-{used:02d}-{uuid4().hex[:8]}"
        attempt.mkdir(parents=True)
        job["attempts"][stage] = used
        job["active_attempt"] = str(attempt.relative_to(directory))
        self.store.record(directory, job, status)
        return attempt

    @staticmethod
    def _duration(job: dict, stage: str, start: float) -> None:
        previous = job["timings_sec"].get(stage, 0)
        job["timings_sec"][stage] = round(previous + time.monotonic() - start, 3)

    def fail(self, directory: Path, job: dict, stage: str, error: Exception, *, code: str = "STAGE_FAILED") -> None:
        if stage == "review" and (job.get("review") or {}).get("verdict") != "FAIL":
            job["review"] = {"verdict": "NOT_VERIFIED", "model": job["request"]["reviewer_model"]}
        self.store.record(directory, job, "FAILED", detail={
            "stage": stage, "code": code, "message": str(error)[:800], "attempt": job.get("active_attempt"),
        })

    def _wait_gpu(self, directory: Path, job: dict, reason: dict) -> bool:
        if job["status"] != "WAITING_FOR_GPU" or job.get("detail") != reason:
            self.store.record(directory, job, "WAITING_FOR_GPU", detail=reason)
        return False

    def _generate(self, directory: Path, job: dict, job_lock: int) -> bool:
        with select_gpu(self.settings.trellis) as (gpu, gpu_lock, skipped):
            if gpu is None:
                if not skipped:
                    return self._wait_gpu(directory, job, {
                        "code": "GPU_NOT_CONFIGURED", "message": "Set trellis.gpu_uuid on the GPU worker",
                    })
                reason = skipped[0]
                if len(skipped) > 1:
                    messages = [f"{item['gpu_uuid']} ({item['message']})" for item in skipped]
                    reason = reason | {"candidates": skipped, "message": "Waiting for GPU: " + ", ".join(messages)}
                return self._wait_gpu(directory, job, reason)
            selection = {"selected_uuid": gpu.uuid, "skipped": skipped}
            start = time.monotonic()
            attempt = self._begin(directory, job, "generation", "GENERATING")
            job["timings_sec"].setdefault("gpu_queue", _elapsed(job["generation_queued_at"]))
            try:
                image = verified_file(directory, job["source"]["normalized"])
                job["calls"]["trellis"] += 1
                self.store.record(directory, job, "GENERATING", detail={
                    "code": "GPU_SELECTED", "message": f"Generating on {gpu.name} ({gpu.uuid})", **selection,
                })
                info = generate_glb(self.settings, job["request"], image, attempt, gpu, (job_lock, gpu_lock))
                draft = attempt / "draft.glb"
                inspect_glb(draft)
                info["image_sha256"] = job["source"]["normalized"]["sha256"]
                info["device_selection"] = selection
                write_json(attempt / "generation.json", info)
                job["raw"] = {"artifact": receipt(draft, directory), "report": receipt(attempt / "generation.json", directory),
                              "model": info["model"], "model_revision": info.get("model_revision"),
                              "effective_resolution": info.get("effective_resolution")}
                self._duration(job, "trellis", start)
                self.store.record(directory, job, "RAW_READY")
            except Exception as exc:
                self._duration(job, "trellis", start)
                (attempt / "error.log").write_text(traceback.format_exc(), encoding="utf-8")
                self.fail(directory, job, "generation", exc)
        return True

    def _image(self, directory: Path, job: dict, job_lock: int) -> None:
        from .image_backend import generate_image

        backend = self.settings.image_backend
        if backend is None:
            self.store.record(directory, job, "NEEDS_IMAGE")
            return
        start = time.monotonic()
        attempt = self._begin(directory, job, "image", "MAKING_IMAGE")
        try:
            job["calls"]["image"] += 1
            self.store.record(directory, job, "MAKING_IMAGE")
            data = generate_image(backend, job["request"]["prompt"], attempt, job["request"]["seed"], job_lock)
            job["source"] = save_image(directory, data, kind="generated", name=backend.model)
            job["generation_queued_at"] = now()
            self._duration(job, "image", start)
            self.store.record(directory, job, "QUEUED")
        except Exception as exc:
            self._duration(job, "image", start)
            (attempt / "error.log").write_text(traceback.format_exc(), encoding="utf-8")
            self.fail(directory, job, "image", exc)

    def _blender(self, directory: Path, job: dict) -> bool:
        from .blender_client import BlenderBusy, finish_prop

        start = time.monotonic()
        attempt = self._begin(directory, job, "blender", "PROCESSING")
        try:
            draft = verified_file(directory, job["raw"]["artifact"])
            result = finish_prop(self.settings, draft, attempt, job["request"])
            for item in result["artifacts"].values():
                item["path"] = str(attempt.relative_to(directory) / item["path"])
            job["technical"] = result
            self._duration(job, "blender", start)
            if job["request"]["reviewer_model"]:
                self.store.record(directory, job, "REVIEW_PENDING")
            else:
                job["review"] = {"verdict": "SKIPPED"}
                self.store.record(directory, job, "FINALIZING")
        except BlenderBusy as exc:
            attempt.rmdir()
            job["active_attempt"] = None
            job["attempts"]["blender"] -= 1
            self.store.record(directory, job, "RAW_READY", detail={"code": "BLENDER_BUSY", "message": str(exc)})
            return False
        except Exception as exc:
            self._duration(job, "blender", start)
            job["technical"] = {"valid": False}
            (attempt / "error.log").write_text(traceback.format_exc(), encoding="utf-8")
            self.fail(directory, job, "blender", exc)
        return True

    def _review(self, directory: Path, job: dict) -> None:
        from .review import review_prop

        start = time.monotonic()
        attempt = self._begin(directory, job, "review", "REVIEWING")
        try:
            images = {"reference": verified_file(directory, job["source"]["normalized"])}
            for view in ("front", "three_quarter", "rear"):
                images[view] = verified_file(directory, job["technical"]["artifacts"][f"final_{view}"])
            job["calls"]["review"] += 1
            self.store.record(directory, job, "REVIEWING")
            job["review"] = review_prop(self.settings, job["request"], images, attempt)
            if job["review"]["verdict"] == "FAIL":
                raise InputError("The independent visual reviewer flagged a major visible defect")
            self._duration(job, "review", start)
            self.store.record(directory, job, "FINALIZING")
        except Exception as exc:
            self._duration(job, "review", start)
            (attempt / "error.log").write_text(traceback.format_exc(), encoding="utf-8")
            self.fail(directory, job, "review", exc)

    def _publish(self, directory: Path, job: dict) -> None:
        try:
            if not job["technical"]["valid"] or job["review"]["verdict"] not in {"PASS", "SKIPPED"}:
                raise InputError("Publication requires technical validation and the configured review")
            approved = job["review"]["verdict"] == "PASS"
            output = directory / ("final" if approved else "generated")
            sources = job["technical"]["artifacts"]
            stem = job["request"]["asset_name"]
            names = {key: f"{stem}.{key}" if key in {"blend", "glb"} else Path(item["path"]).name
                     for key, item in sources.items()}
            if not output.exists():
                with tempfile.TemporaryDirectory(dir=directory, prefix=".publish-") as temp:
                    staging = Path(temp)
                    for key, item in sources.items():
                        shutil.copyfile(verified_file(directory, item), staging / names[key])
                    staging.rename(output)
            job["published"] = {
                key: item | {"path": str(verified_file(output, item | {"path": names[key]}).relative_to(directory))}
                for key, item in sources.items()
            }
            job["export_approved"] = approved
            job["timings_sec"]["wall"] = _elapsed(job["created_at"])
            self.store.record(directory, job, "COMPLETED")
        except Exception as exc:
            job["attempts"]["publish"] = job["attempts"].get("publish", 0) + 1
            self.fail(directory, job, "publish", exc)
