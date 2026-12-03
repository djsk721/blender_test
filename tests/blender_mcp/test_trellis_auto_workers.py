"""Exercise detached workers and live job progress without a GPU or Blender."""

import json
import os
from pathlib import Path
import subprocess
import sys
import time

from PIL import Image
import pytest


RUNTIME = Path(__file__).resolve().parents[2] / "experiments/trellis_prop"
sys.path.insert(0, str(RUNTIME))
import run_trellis_prop
from trellis_prop import worker
from trellis_prop.generator import GPU
from trellis_prop.jobs import JobStore, read_json, record_progress, try_lock, write_json
from trellis_prop.settings import AssetRequest, InputError, Settings


PRIMARY = "GPU-00000000-0000-0000-0000-000000000001"
SECOND = "GPU-00000000-0000-0000-0000-000000000002"


def make_store(project):
    Image.new("RGB", (64, 64), "orange").save(project / "test.png")
    return JobStore(Settings.load(project))


def mcp(project, name, arguments):
    request = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": arguments}}
    child = subprocess.run([sys.executable, str(RUNTIME / "run_trellis_prop.py"), "mcp", "--auto-workers", "gpu"],
                           cwd=project, input=json.dumps(request) + "\n", capture_output=True, text=True,
                           check=True, timeout=10)
    return json.loads(json.loads(child.stdout)["result"]["content"][0]["text"])


def wait_for(predicate):
    deadline = time.monotonic() + 12
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.1)
    raise AssertionError("Timed out waiting for test worker")


def test_detached_worker_is_shared_across_sessions_and_exits_after_drain(tmp_path):
    store = make_store(tmp_path)
    queued = mcp(tmp_path, "submit_asset", {"asset_name": "Fixture", "image_path": "test.png"})
    job_id = queued["job_id"]
    log = Path(queued["workers"]["gpu"]["log"])
    lock = log.with_suffix(".lock")

    def idle():
        with try_lock(lock) as fd:
            return fd is not None

    try:
        wait_for(lambda: store.status(job_id)["status"] == "WAITING_FOR_GPU")
        assert not idle()
        status = mcp(tmp_path, "get_asset_status", {"job_id": job_id})
        assert status["detail"]["code"] == "GPU_NOT_CONFIGURED"
        assert log.read_text().count("Starting managed gpu worker") == 1
    finally:
        directory = store.directory(job_id)
        # This fixture has no assigned GPU, so the worker only polls the queue.
        def stop_fixture():
            with try_lock(directory / "job.lock") as fd:
                if fd is None:
                    return False
                store.record(directory, read_json(directory / "job.json"), "FAILED")
                return True
        wait_for(stop_fixture)
        wait_for(idle)


def test_wait_returns_current_sampler_and_export_progress(tmp_path):
    store = make_store(tmp_path)
    queued = store.submit(request=AssetRequest("Fixture"), image_path="test.png")
    job_id = queued["job_id"]
    directory = store.directory(job_id)
    attempt = directory / "attempts/generation-01"
    attempt.mkdir(parents=True)
    job = read_json(directory / "job.json")
    job["active_attempt"] = str(attempt.relative_to(directory))
    store.record(directory, job, "GENERATING")
    record_progress(attempt, "image_to_3d", "Generating geometry and PBR textures")
    initial = store.status(job_id)
    log = attempt / "generation.log"
    log.write_bytes(b"unused output" * 2500 + b"\rSampling shape SLat:  25%|##      | 6/24 [00:04<00:06]\r")
    progress = store.wait(job_id, after=initial["revision"], timeout_sec=1)
    assert progress["changed"] and progress["progress"]["phase"] == "Sampling shape SLat"
    assert progress["progress"]["completed"] == 6 and progress["progress"]["total"] == 24
    record_progress(attempt, "exporting_draft", "Exporting the draft GLB")
    assert "phase" not in store.status(job_id)["progress"]
    with log.open("ab") as out:
        out.write(b"\rSampling attributes:  67%|######   | 4/6 [00:15<00:01]")
    assert store.status(job_id)["progress"]["message"] == "Sampling attributes (4/6, 67%)"


def test_queue_movement_wakes_waiter(tmp_path):
    store = make_store(tmp_path)
    first = store.submit(request=AssetRequest("Earlier"), image_path="test.png")
    directory = store.directory(first["job_id"])
    older = read_json(directory / "job.json")
    older["created_at"] = "2020-01-01T00:00:00+00:00"
    store.record(directory, older, "GENERATING")
    second = store.submit(request=AssetRequest("Next"), image_path="test.png")
    assert second["gpu_queue"]["ahead"] == 1
    store.record(directory, older, "RAW_READY")
    change = store.wait(second["job_id"], after=second["revision"], timeout_sec=1)
    assert change["changed"] and change["gpu_queue"]["ahead"] == 0


def test_managed_worker_reloads_settings_at_phase_boundary_and_retains_queue(tmp_path, monkeypatch):
    config = tmp_path / ".opencode/trellis-prop.json"
    config.parent.mkdir()
    write_json(config, {"trellis": {"gpu_uuid": PRIMARY}})
    store = make_store(tmp_path)
    job = store.submit(request=AssetRequest("Fixture"), image_path="test.png")
    directory = store.directory(job["job_id"])
    agent = worker.Worker(store)
    seen = []

    def tick(role):
        assert agent.settings.queue == store.root == directory.parent
        seen.append(agent.settings.trellis.gpu_uuid)
        if len(seen) == 1:
            write_json(config, {"queue_dir": "new-queue", "trellis": {"gpu_uuid": SECOND}})
            assert agent.settings.trellis.gpu_uuid == PRIMARY
        else:
            store.record(directory, read_json(directory / "job.json"), "COMPLETED")
        return True

    monkeypatch.setattr(agent, "tick", tick)
    with try_lock(tmp_path / "owner.lock") as fd:
        agent.drain("gpu", os.dup(fd), 0.01)
    assert seen == [PRIMARY, SECOND]
    assert not (tmp_path / "new-queue").exists()


@pytest.mark.parametrize(("first_free", "selected"), [(24000, PRIMARY), (6000, SECOND)])
def test_generation_selects_and_locks_first_eligible_gpu(tmp_path, monkeypatch, first_free, selected):
    config = tmp_path / ".opencode/trellis-prop.json"
    config.parent.mkdir()
    write_json(config, {"trellis": {"gpu_uuid": PRIMARY, "fallback_gpu_uuids": [SECOND]}})
    store = make_store(tmp_path)
    job = store.submit(request=AssetRequest("Fixture", quality="max"), image_path="test.png")
    monkeypatch.setattr(worker, "machine_lock", lambda uuid: tmp_path / uuid)
    seen = []

    def probe(uuid):
        seen.append(uuid)
        available = first_free if uuid == PRIMARY else 24000
        return GPU(uuid, "test", 24576, 24576 - available, available, 45)

    def generate(settings, request, image, attempt, device, locks):
        assert device.uuid == selected and request["resolution"] == "1536_cascade" and len(locks) == 2
        with try_lock(tmp_path / selected) as lock:
            assert lock is None
        state = store.status(job["job_id"])
        assert state["detail"]["selected_uuid"] == selected
        (attempt / "draft.glb").write_bytes(b"fixture")
        return {"model": "fixture"}

    monkeypatch.setattr(worker, "probe_gpu", probe)
    monkeypatch.setattr(worker, "generate_glb", generate)
    monkeypatch.setattr(worker, "inspect_glb", lambda path: None)
    assert worker.Worker(store).tick("gpu")
    status = store.status(job["job_id"])
    assert status["status"] == "RAW_READY"
    selection = read_json(Path(status["generation_report"]))["device_selection"]
    assert selection["selected_uuid"] == selected
    if selected == SECOND:
        assert seen == [PRIMARY, SECOND]
        assert selection["skipped"][0]["code"] == "GPU_MEMORY"
    else:
        assert seen == [PRIMARY] and selection["skipped"] == []


def test_busy_devices_report_all_candidates_and_manual_override_stays_pinned(tmp_path, monkeypatch):
    config = tmp_path / ".opencode/trellis-prop.json"
    config.parent.mkdir()
    write_json(config, {"trellis": {"gpu_uuid": PRIMARY, "fallback_gpu_uuids": [SECOND]}})
    store = make_store(tmp_path)
    job = store.submit(request=AssetRequest("Fixture"), image_path="test.png")
    monkeypatch.setattr(worker, "machine_lock", lambda uuid: tmp_path / uuid)
    monkeypatch.setattr(worker, "probe_gpu", lambda uuid: GPU(uuid, "small card", 8000, 1000, 7000, 45))
    with try_lock(tmp_path / PRIMARY):
        assert not worker.Worker(store).tick("gpu")
    waiting = store.status(job["job_id"])["detail"]
    assert [(item["gpu_uuid"], item["code"]) for item in waiting["candidates"]] == [
        (PRIMARY, "GPU_BUSY"), (SECOND, "GPU_UNAVAILABLE"),
    ]

    def single_device(self, role):
        assert self.settings.trellis.gpu_uuid == SECOND and self.settings.trellis.fallback_gpu_uuids == ()
        return False

    monkeypatch.setattr(worker.Worker, "tick", single_device)
    monkeypatch.setattr(run_trellis_prop.signal, "signal", lambda *args: None)
    assert run_trellis_prop.main(["--project", str(tmp_path), "worker", "gpu", "--gpu-uuid", SECOND, "--once"]) == 0
    write_json(config, {"trellis": {"gpu_uuid": PRIMARY, "fallback_gpu_uuids": [PRIMARY]}})
    with pytest.raises(InputError):
        Settings.load(tmp_path)
