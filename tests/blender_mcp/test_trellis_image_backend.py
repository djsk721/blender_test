"""Regression checks for sharing the local diffusion device with other workers."""

from dataclasses import replace
import json
from pathlib import Path
import subprocess
import sys

import pytest


sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "experiments" / "trellis_prop"))
from trellis_prop import image_backend
from trellis_prop.generator import GPU
from trellis_prop.jobs import try_lock
from trellis_prop.settings import ImageSettings, InputError


def test_comfy_fallback_releases_gpu_and_preserves_image_parameters(tmp_path, monkeypatch):
    source = tmp_path / "comfy"
    checkpoints = source / "models" / "checkpoints"
    checkpoints.mkdir(parents=True)
    (source / "nodes.py").touch()
    (checkpoints / "model.safetensors").touch()
    attempt = tmp_path / "attempt"
    attempt.mkdir()
    uuid = "GPU-00000000-0000-0000-0000-000000000001"
    backend = ImageSettings(provider="comfy_sdxl", python=sys.executable, source_dir=str(source),
                            model="model.safetensors", gpu_uuid=uuid)
    backend.validate()
    with pytest.raises(InputError):
        replace(backend, model="../model.safetensors").validate()
    devices = []
    lock_path = tmp_path / "gpu.lock"
    monkeypatch.setattr(image_backend, "machine_lock", lambda _: lock_path)
    monkeypatch.setattr(image_backend, "probe_gpu", lambda _: GPU(uuid, "test", 24576, 20480, 4096, 50))

    def run(command, **kwargs):
        request = json.loads(kwargs["input"])
        devices.append(request.pop("device"))
        assert request["size"] == "1024x1024" and request["seed"] == 777
        assert request["prompt"] == "A crown"
        with try_lock(lock_path) as fd:
            if devices[-1] == "cuda":
                assert fd is None
                return subprocess.CompletedProcess(command, 75)
            assert fd is not None
        (attempt / "concept.png").write_bytes(b"test-payload")
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(image_backend.subprocess, "run", run)
    assert image_backend.generate_image(backend, "A crown", attempt, 777) == b"test-payload"
    assert devices == ["cuda", "cpu"]
