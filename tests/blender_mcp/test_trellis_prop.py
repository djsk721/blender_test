"""Static prop MCP, queue, and optional real Blender integration."""

from base64 import b64encode
from contextlib import nullcontext
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import json
import math
import os
from pathlib import Path
import socket
import struct
import subprocess
import sys
from threading import Thread
from types import SimpleNamespace

from PIL import Image, ImageDraw
import pytest


ROOT = Path(__file__).resolve().parents[2]
DISTRIBUTION = ROOT / "experiments" / "trellis_prop"
sys.path.insert(0, str(DISTRIBUTION))
from trellis_prop.benchmark import compare
from trellis_prop.generator import GPU, gpu_wait_reason
from trellis_prop import image_backend, worker
from trellis_prop.jobs import JobStore, inspect_glb, read_json, receipt, record_progress, try_lock, write_json
from trellis_prop.settings import AssetRequest, ImageSettings, InputError, Settings
from trellis_prop import trellis_runtime


GPU_ID = "GPU-00000000-0000-0000-0000-000000000001"


def png(color, size=96):
    image = Image.new("RGBA", (size, size))
    ImageDraw.Draw(image).ellipse((size // 8, size // 8, size * 7 // 8, size * 7 // 8), fill=color)
    handle = BytesIO()
    image.save(handle, "PNG")
    return handle.getvalue()


def torus_glb(path: Path, *, degenerate_face=False):
    """A textured static test fixture with a hole visible from the front."""
    attrs, normals, texcoords, indices = [], [], [], []
    segments, rings = 24, 12
    for i in range(segments + 1):
        u = math.tau * i / segments
        for j in range(rings + 1):
            v = math.tau * j / rings
            radius = 0.45 + 0.11 * math.cos(v)
            attrs.extend((radius * math.cos(u), radius * math.sin(u), 0.11 * math.sin(v)))
            normals.extend((math.cos(v) * math.cos(u), math.cos(v) * math.sin(u), math.sin(v)))
            texcoords.extend((i / segments, j / rings))
            if i < segments and j < rings:
                a = i * (rings + 1) + j
                b = a + rings + 1
                indices.extend((a, b, b + 1, a, b + 1, a + 1))
    if degenerate_face:
        start = len(attrs) // 3
        for x in (0.0, 0.125, 0.25):
            attrs.extend((x, 0.0, 0.0))
            normals.extend((0.0, 0.0, 1.0))
            texcoords.extend((x, 0.0))
        indices.extend((start, start + 1, start + 2))
    data, views = bytearray(), []

    def add(body):
        index = len(views)
        views.append({"buffer": 0, "byteOffset": len(data), "byteLength": len(body)})
        data.extend(body)
        data.extend(b"\x00" * (-len(data) % 4))
        return index

    position_view = add(struct.pack(f"<{len(attrs)}f", *attrs))
    normal_view = add(struct.pack(f"<{len(normals)}f", *normals))
    texture_view = add(struct.pack(f"<{len(texcoords)}f", *texcoords))
    index_view = add(struct.pack(f"<{len(indices)}H", *indices))
    color_view = add(png((190, 91, 35, 255), size=16))
    pbr_view = add(png((255, 128, 80, 255), size=16))
    count = len(attrs) // 3
    document = {
        "asset": {"version": "2.0"}, "buffers": [{"byteLength": len(data)}], "bufferViews": views,
        "accessors": [
            {"bufferView": position_view, "componentType": 5126, "count": count, "type": "VEC3",
             "min": [min(attrs[i::3]) for i in range(3)], "max": [max(attrs[i::3]) for i in range(3)]},
            {"bufferView": normal_view, "componentType": 5126, "count": count, "type": "VEC3"},
            {"bufferView": texture_view, "componentType": 5126, "count": count, "type": "VEC2"},
            {"bufferView": index_view, "componentType": 5123, "count": len(indices), "type": "SCALAR"},
        ],
        "images": [{"bufferView": i, "mimeType": "image/png"} for i in (color_view, pbr_view)],
        "textures": [{"source": 0}, {"source": 1}],
        "materials": [{"pbrMetallicRoughness": {
            "baseColorTexture": {"index": 0}, "metallicRoughnessTexture": {"index": 1},
        }}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "NORMAL": 1, "TEXCOORD_0": 2},
                                   "indices": 3, "material": 0}]}],
        "nodes": [{"mesh": 0, "name": "PrototypeLoop"}], "scenes": [{"nodes": [0]}], "scene": 0,
    }
    doc = json.dumps(document, separators=(",", ":")).encode()
    doc += b" " * (-len(doc) % 4)
    path.write_bytes(struct.pack("<4sIII4s", b"glTF", 2, 28 + len(doc) + len(data), len(doc), b"JSON")
                     + doc + struct.pack("<I4s", len(data), b"BIN\x00") + data)
    return path


def install(project, *flags):
    subprocess.run([sys.executable, str(DISTRIBUTION / "install.py"), str(project), *flags],
                   check=True, capture_output=True, text=True, timeout=60)
    return project / ".opencode" / "trellis-prop" / "run_trellis_prop.py"


def installed_tool(project, entry, name, args):
    initialize = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}}
    rpc_list = {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}
    call = {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": name, "arguments": args}}
    proc = subprocess.run([sys.executable, "-I", str(entry), "mcp"], cwd=project,
                          input="\n".join(map(json.dumps, (initialize, rpc_list, call))) + "\n",
                          check=True, text=True, capture_output=True, timeout=20)
    initialized, tools, called = [json.loads(line)["result"] for line in proc.stdout.splitlines()]
    assert initialized["protocolVersion"] == "2025-06-18"
    assert {tool["name"] for tool in tools["tools"]} == {
        "submit_asset", "get_asset_status", "wait_asset", "resume_asset", "refine_asset",
    }
    assert not called.get("isError"), called
    return json.loads(called["content"][0]["text"])


def stage_project(tmp_path):
    root = tmp_path / "workspace"
    (root / ".opencode").mkdir(parents=True)
    write_json(root / ".opencode" / "trellis-prop.json", {"trellis": {"gpu_uuid": GPU_ID}})
    (root / "ref.png").write_bytes(png((120, 80, 40, 255)))
    return JobStore(Settings.load(root))


def test_wait_asset_reports_changes_and_keeps_ping_responsive(tmp_path):
    store = stage_project(tmp_path)
    older = store.submit(request=AssetRequest("Earlier"), image_path="ref.png")
    earlier_dir = store.directory(older["job_id"])
    earlier = read_json(earlier_dir / "job.json")
    earlier["created_at"] = "2020-01-01T00:00:00+00:00"
    store.record(earlier_dir, earlier, "GENERATING")
    queued = store.submit(request=AssetRequest("Progress"), image_path="ref.png")
    job_id = queued["job_id"]
    entry = DISTRIBUTION / "run_trellis_prop.py"
    wait = {"name": "wait_asset", "arguments": {"job_id": job_id, "after": queued["revision"], "timeout_sec": 1}}
    requests = [
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": wait},
        {"jsonrpc": "2.0", "id": 2, "method": "ping"},
    ]
    result = subprocess.run([sys.executable, "-I", str(entry), "mcp"], cwd=store.settings.project,
                            input="\n".join(map(json.dumps, requests)) + "\n", check=True,
                            text=True, capture_output=True, timeout=10)
    ping, timed_out = [json.loads(line) for line in result.stdout.splitlines()]
    assert (ping["id"], timed_out["id"]) == (2, 1)
    idle = json.loads(timed_out["result"]["content"][0]["text"])
    assert idle["changed"] is False and idle["status"] == "QUEUED"
    assert idle["gpu_queue"] == {"ahead": 1, "head": {"status": "GENERATING", "detail": None}}
    store.record(earlier_dir, earlier, "RAW_READY")
    assert store.status(job_id)["gpu_queue"] == {"ahead": 0}

    directory = store.directory(job_id)
    job = read_json(directory / "job.json")
    attempt = directory / "attempts/generation-01"
    attempt.mkdir(parents=True)
    job["active_attempt"] = str(attempt.relative_to(directory))
    store.record(directory, job, "GENERATING")
    initial = store.status(job_id)
    record_progress(attempt, "loading_models", "Loading models")
    progress = installed_tool(store.settings.project, entry, "wait_asset", {
        "job_id": job_id, "after": initial["revision"], "timeout_sec": 1,
    })
    assert progress["changed"] is True and progress["progress"]["step"] == "loading_models"
    store.record(directory, job, "FAILED", detail={"message": "Fixture stopped"})
    failed = store.status(job_id)
    assert failed["revision"] != progress["revision"]
    assert failed["progress"]["message"] == "Fixture stopped"


def test_checkout_open_code_registration():
    servers = read_json(ROOT / "opencode.json")["mcp"]["servers"]
    trellis = servers["trellis_prop"]
    assert trellis["disabled"] is False
    assert (ROOT / ".opencode" / "skills" / "trellis-prop" / "SKILL.md").is_file()
    assert Settings.load(ROOT).blender.port != int(servers["blender"]["environment"]["BLENDER_PORT"])
    requests = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
    ]
    proc = subprocess.run(trellis["command"], cwd=ROOT / trellis["cwd"],
                          input="\n".join(map(json.dumps, requests)) + "\n", check=True,
                          text=True, capture_output=True, timeout=20)
    initialized, tools = [json.loads(line)["result"] for line in proc.stdout.splitlines()]
    assert initialized["serverInfo"]["name"] == "trellis-prop"
    assert {tool["name"] for tool in tools["tools"]} == {
        "submit_asset", "get_asset_status", "wait_asset", "resume_asset", "refine_asset",
    }


def test_project_text_quality_default_and_explicit_override(tmp_path):
    from trellis_prop.mcp import call_tool

    config = tmp_path / ".opencode" / "trellis-prop.json"
    config.parent.mkdir()
    write_json(config, {"text_quality": "max"})
    store = JobStore(Settings.load(tmp_path))
    request = {"asset_name": "Figure", "prompt": "A full-length elven figure"}
    result = call_tool(store, "submit_asset", request)
    assert (result["quality"], result["resolution"]) == ("max", "1536_cascade")
    explicit = call_tool(store, "submit_asset", request | {"quality": "preview"})
    assert explicit["resolution"] == "512"
    (tmp_path / "ref.png").write_bytes(png("white"))
    supplied = call_tool(store, "submit_asset", request | {"image_path": "ref.png"})
    assert supplied["resolution"] == "512"


def test_install_mcp_text_resume_and_isolation(tmp_path):
    project = tmp_path / "new project"
    project.mkdir()
    other = {"type": "local", "command": ["unrelated-mcp"], "disabled": True}
    write_json(project / "opencode.json", {"model": "strata/existing-model", "mcp": {"servers": {"other": other}}})
    entry = install(project)
    opencode_config = read_json(project / "opencode.json")
    assert opencode_config["model"] == "strata/existing-model"
    assert opencode_config["mcp"]["servers"]["other"] == other
    assert (project / ".opencode" / "skills" / "trellis-prop" / "SKILL.md").is_file()
    assert (project / ".opencode" / "skills" / "asset-optimization" / "SKILL.md").is_file()
    assert (entry.parent / "README.md").is_file()
    assert not (project / ".opencode" / "skills" / "character-artist").exists()
    assert not (entry.parent / "blender_orchestration" / "v3").exists()
    assert not Settings.load(project).queue.exists()
    result = installed_tool(project, entry, "submit_asset", {
        "asset_name": "Rust_Ring", "prompt": "An original rust-colored ring", "height_m": .35,
    })
    assert result["status"] == "NEEDS_IMAGE"
    (project / "ref.png").write_bytes(png((120, 80, 40, 255)))
    resumed = installed_tool(project, entry, "resume_asset", {"job_id": result["job_id"], "image_path": "ref.png"})
    assert resumed["job_id"] == result["job_id"] and resumed["status"] == "QUEUED"
    assert Path(resumed["report"]).parent.joinpath("reference.png").is_file()
    maximum = installed_tool(project, entry, "submit_asset", {
        "asset_name": "Master_Ring", "image_path": "ref.png", "quality": "max",
        "triangle_budget": 250_000, "sampler": {"shape": {"steps": 30, "guidance_rescale": 0.3}},
    })
    master = read_json(Path(maximum["report"]))["request"]
    assert maximum["resolution"] == "1536_cascade" and maximum["quality"] == "max"
    assert master["texture_size"] == 4096 and master["raw_triangle_budget"] == 1_000_000
    assert master["triangle_budget"] == 250_000 and master["max_num_tokens"] == 98_304
    assert master["sampler"] == {
        "structure": {"steps": 24}, "shape": {"steps": 30, "guidance_rescale": 0.3}, "texture": {"steps": 24},
    }
    worker_root = tmp_path / "remote worker"
    worker_entry = install(worker_root, "--gpu-only")
    assert not (worker_root / "opencode.json").exists()
    assert not {"blender_ops.py", "image_backend.py", "mcp.py", "review.py"} & {
        p.name for p in (worker_entry.parent / "trellis_prop").glob("*.py")
    }
    process = subprocess.run(
        [sys.executable, str(worker_entry), "worker", "gpu", "--gpu-uuid", GPU_ID, "--once"],
        cwd=worker_root, check=True, text=True, capture_output=True, timeout=20,
    )
    assert json.loads(process.stdout) == {"role": "gpu", "processed": False}
    install(project)
    assert read_json(project / "opencode.json") == opencode_config
    registration = opencode_config["mcp"]["servers"]["trellis_prop"]
    for old_suffix, new_suffix in [([], ["--auto-workers", "control", "gpu"]),
                                   (["--auto-workers", "control"], ["--auto-workers", "control"])]:
        registration["command"] = registration["command"][:4] + old_suffix
        write_json(project / "opencode.json", opencode_config)
        install(project)
        result = read_json(project / "opencode.json")["mcp"]["servers"]["trellis_prop"]
        assert result["command"] == registration["command"][:4] + new_suffix


def test_request_paths_and_glb_artifacts_are_validated(tmp_path):
    store = stage_project(tmp_path)
    (tmp_path / "outside.png").write_bytes(png("blue"))
    with pytest.raises(InputError, match="inside the project"):
        store.submit(request=AssetRequest("Test"), image_path="../outside.png")
    with pytest.raises(InputError, match="written prompt"):
        store.submit(request=AssetRequest("Test"))
    with pytest.raises(InputError, match="height_m"):
        AssetRequest("Test", height_m=float("inf"))
    with pytest.raises(InputError, match="sampler.texture.guidance_strength"):
        AssetRequest("Test", sampler={"texture": {"guidance_strength": float("nan")}})
    with pytest.raises(InputError, match="texture_size"):
        AssetRequest("Test", quality="max", texture_size=8192)
    original = torus_glb(tmp_path / "model.glb")
    assert len(inspect_glb(original)["images"]) == 2
    bytes_in = original.read_bytes()
    document_size = struct.unpack_from("<I", bytes_in, 12)[0]
    document = json.loads(bytes_in[20:20 + document_size])
    document["images"][0] = {"uri": "/tmp/outside.png"}
    payload = json.dumps(document).encode()
    payload += b" " * (-len(payload) % 4)
    rest = bytes_in[20 + document_size:]
    original.write_bytes(struct.pack("<4sIII4s", b"glTF", 2, 20 + len(payload) + len(rest), len(payload), b"JSON")
                         + payload + rest)
    with pytest.raises(InputError, match="external"):
        inspect_glb(original)


def test_text_backend_wait_and_refine_reuses_the_verified_glb(tmp_path, monkeypatch):
    store = stage_project(tmp_path)
    store.settings = replace(store.settings, image_backend=ImageSettings("http://localhost:1234/images/generations", "concept"))
    request = AssetRequest("Rust_Ring", "An original rust-colored ring", height_m=.35)
    received = []

    class Response(BytesIO):
        pass

    def open_request(req, **kwargs):
        received.append(json.loads(req.data))
        return Response(json.dumps({"data": [{"b64_json": b64encode(png("orange")).decode()}]}).encode())

    monkeypatch.setattr(image_backend, "build_opener", lambda *a: SimpleNamespace(open=open_request))
    gpu = GPU(GPU_ID, "test device", 24576, 20000, 4100, 65)
    assert gpu_wait_reason(gpu, 22528)["code"] == "GPU_MEMORY"
    monkeypatch.setattr(worker, "probe_gpu", lambda uuid: gpu)
    submit = store.submit(request=request)
    agent = worker.Worker(store)
    gpu_project = tmp_path / "gpu worker"
    (gpu_project / ".opencode").mkdir(parents=True)
    write_json(gpu_project / ".opencode" / "trellis-prop.json",
               {"queue_dir": str(store.root), "trellis": {"gpu_uuid": GPU_ID}})
    gpu_worker = worker.Worker(JobStore(Settings.load(gpu_project)))
    assert agent.tick("control") and len(received) == 1
    assert request.prompt in received[0]["prompt"]
    assert not gpu_worker.tick("gpu")
    waiting = store.status(submit["job_id"])
    assert waiting["status"] == "WAITING_FOR_GPU" and waiting["detail"]["code"] == "GPU_MEMORY"
    assert waiting["calls"] == {"image": 1, "trellis": 0, "review": 0}
    gpu = replace(gpu, used_mib=500, free_mib=24000)
    generated = []

    def generator(settings, spec, image, attempt, device, locks):
        assert settings.project == gpu_project and image.is_relative_to(store.root)
        assert spec["resolution"] == "512" and spec["seed"] == 42
        generated.append(torus_glb(attempt / "draft.glb"))
        return {"model": "fixture", "model_revision": "test"}

    monkeypatch.setattr(worker, "generate_glb", generator)
    with try_lock(store.directory(submit["job_id"]) / "job.lock"):
        assert not gpu_worker.tick("gpu")
    assert gpu_worker.tick("gpu")
    raw = store.status(submit["job_id"])
    assert raw["status"] == "RAW_READY" and len(generated) == 1
    refined = store.refine(submit["job_id"], height_m=.22, pivot="center", preview_resolution=768)
    assert refined["status"] == "RAW_READY" and refined["parent_job"] == submit["job_id"]
    assert refined["calls"]["trellis"] == 0
    assert read_json(Path(refined["report"]))["request"]["preview_resolution"] == 768
    assert Path(refined["draft_glb"]).read_bytes() == generated[0].read_bytes()
    generated[0].write_bytes(b"tampered")
    with pytest.raises(InputError, match="checksum changed"):
        store.refine(submit["job_id"], height_m=.20)


def test_512_checkpoint_selection(tmp_path):
    config = tmp_path / "pipeline.json"
    write_json(config, {"args": {"models": {
        "shape_slat_flow_model_512": "ckpts/shape_512", "shape_slat_flow_model_1024": "ckpts/shape_1024",
        "decoder": "microsoft/other-repo/ckpts/decoder",
    }}})
    assert trellis_runtime.model_files(config, ("shape_slat_flow_model_512", "decoder")) == [
        "pipeline.json", "ckpts/shape_512.json", "ckpts/shape_512.safetensors",
    ]
    names = ("decoder", "shape_slat_flow_model_512", "tex_slat_flow_model_512", "shape_slat_flow_model_1024")
    assert trellis_runtime.active_checkpoints(names, "1024") == ("decoder", "shape_slat_flow_model_1024")


@pytest.mark.parametrize("nested_encoder, quality", ((False, None), (True, "max")))
def test_vendor_gpu_entry_point_passes_image_and_exports_pbr(tmp_path, monkeypatch, nested_encoder, quality):
    image = tmp_path / "guide.png"
    image.write_bytes(png("orange"))
    captured = {}
    vertices, faces = object(), SimpleNamespace(shape=(576,))
    effective = 1408 if quality else 512
    mesh = SimpleNamespace(vertices=vertices, faces=faces, attrs=object(), coords=object(), layout=object(),
                           voxel_size=1/effective)
    layer_stack = [object()]
    backbone = (SimpleNamespace(base_model=SimpleNamespace(layer=layer_stack)) if nested_encoder
                else SimpleNamespace(layer=layer_stack))

    class VendorPipeline:
        model_names_to_load = ("decoder", "shape_512", "shape_1024", "tex_slat_flow_model_512")
        image_cond_model = SimpleNamespace(model=backbone)
        shape_slat_sampler_params = {"guidance_strength": 7.5}

        @classmethod
        def from_pretrained(cls, path):
            captured["weights"] = path, cls.model_names_to_load
            return cls()

        def cuda(self):
            assert self.low_vram is (quality is None)
            assert self.image_cond_model.model.layer is layer_stack

        def run(self, rendered, *, pipeline_type, num_samples, seed, **kwargs):
            assert rendered.filename == str(image)
            captured["run"] = pipeline_type, num_samples, seed, kwargs
            return [mesh]

    def to_glb(**kwargs):
        assert kwargs["vertices"] is vertices and kwargs["faces"] is faces
        assert kwargs["attr_volume"] is mesh.attrs
        captured["export"] = kwargs
        return SimpleNamespace(export=lambda path: torus_glb(Path(path)), faces=[None] * 576)

    cuda = SimpleNamespace(device_count=lambda: 1, synchronize=lambda: None, empty_cache=lambda: None,
                           max_memory_reserved=lambda: 2 * 1024**2)
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(cuda=cuda, __version__="fixture", version=SimpleNamespace(cuda="test"),
                                                            no_grad=nullcontext))
    monkeypatch.setitem(sys.modules, "o_voxel", SimpleNamespace(postprocess=SimpleNamespace(to_glb=to_glb)))
    monkeypatch.setitem(sys.modules, "trellis2.pipelines", SimpleNamespace(Trellis2ImageTo3DPipeline=VendorPipeline))
    monkeypatch.setattr(trellis_runtime, "load_weights", lambda _options, _names: (tmp_path, "snapshot"))
    options = tmp_path / "options.json"
    request = AssetRequest("Test", quality=quality, seed=63, low_vram=quality is None, remesh=bool(quality))
    write_json(options, {"image": str(image), "source_dir": None, "quality": quality, "resolution": request.resolution,
                         "seed": request.seed, "raw_triangle_budget": request.raw_triangle_budget or 150_000,
                         "texture_size": request.texture_size or 1024, "max_num_tokens": request.max_num_tokens or 49_152,
                         "sampler": request.sampler, "low_vram": request.low_vram, "remesh": request.remesh})
    trellis_runtime.run(options)
    names = ("decoder", "shape_512", "shape_1024") if quality else ("decoder", "shape_512", "tex_slat_flow_model_512")
    assert captured["weights"] == (str(tmp_path), names)
    assert captured["run"][:3] == (request.resolution, 1, 63)
    assert captured["run"][3] == {
        "max_num_tokens": 98_304 if quality else 49_152,
        **{k: {"steps": 24} if quality else {} for k in (
            "sparse_structure_sampler_params", "shape_slat_sampler_params", "tex_slat_sampler_params",
        )},
    }
    assert captured["export"]["decimation_target"] == (1_000_000 if quality else 150_000)
    assert captured["export"]["texture_size"] == (4096 if quality else 1024)
    assert captured["export"]["remesh"] is bool(quality)
    assert inspect_glb(tmp_path / "draft.glb")["materials"]
    report = read_json(tmp_path / "generation.json")
    assert report["model_revision"] == "snapshot" and report["effective_resolution"] == effective
    assert report["sampler"]["shape"]["guidance_strength"] == 7.5


@pytest.mark.parametrize(("verdict", "expected"), [("PASS", "COMPLETED"), ("FAIL", "FAILED"), ("invalid", "FAILED")])
def test_optional_review_is_independent_and_gates_publication(tmp_path, monkeypatch, verdict, expected):
    store = stage_project(tmp_path)
    request = AssetRequest("Reviewed_Prop", reviewer_model="fixture/reviewer")
    job_id = store.submit(request=request, image_path="ref.png")["job_id"]
    directory = store.directory(job_id)
    candidate = directory / "fixture"
    candidate.mkdir()
    artifacts = {}
    for key in ("blend", "glb", "final_front", "final_three_quarter", "final_rear"):
        path = candidate / f"{key}.png" if key.startswith("final") else candidate / f"candidate.{key}"
        path.write_bytes(png("orange") if key.startswith("final") else b"already-verified-test-artifact")
        artifacts[key] = receipt(path, directory)
    job = read_json(directory / "job.json")
    job["technical"] = {"valid": True, "artifacts": artifacts}
    store.record(directory, job, "REVIEW_PENDING")

    def invoke(cmd, *, cwd, env, **kwargs):
        assert cmd[:2] == ["opencode", "run"]
        assert "--archived" in cmd and "--session" not in cmd and "--continue" not in cmd
        assert cmd[cmd.index("-m") + 1] == request.reviewer_model
        assert sum(item == "--file" for item in cmd) == 4
        assert all((cwd / f"{view}.png").is_file() for view in ("reference", "front", "three_quarter", "rear"))
        config = read_json(Path(env["XDG_CONFIG_HOME"]) / "opencode" / "opencode.json")
        assert config["mcp"]["servers"] == {} and config["permissions"][0]["effect"] == "deny"
        feedback = json.dumps({"verdict": verdict, "views": dict(front="Readable", three_quarter="Readable", rear="Readable")})
        stdout = json.dumps({"type": "text", "sessionID": "independent-test-session", "part": {"text": feedback}})
        return subprocess.CompletedProcess(cmd, 0, stdout, "")

    monkeypatch.setattr("trellis_prop.review.subprocess.run", invoke)
    agent = worker.Worker(store)
    assert agent.tick("control")
    if expected == "COMPLETED":
        assert agent.tick("control")
    result = store.status(job_id)
    assert result["status"] == expected and result["calls"]["review"] == 1
    if expected == "COMPLETED":
        assert Path(result["artifacts"]["glb"]).parent.name == "final"
    else:
        assert "artifacts" not in result and result["visual_review"] in {"NOT_VERIFIED", "FAIL"}
        assert not (directory / "final").exists()


@pytest.mark.skipif(os.environ.get("TRELLIS_LIVE_BLENDER") != "1", reason="requires local Blender MCP")
@pytest.mark.parametrize("source_kind, checkout", (("image", False), ("text", False), ("image", True)))
def test_textured_prop_via_real_blender_mcp(tmp_path, monkeypatch, source_kind, checkout):
    project = tmp_path / "installed"
    entry = install(project)
    if checkout:
        entry = DISTRIBUTION / "run_trellis_prop.py"
    cfg = project / ".opencode" / "trellis-prop.json"
    config = read_json(cfg)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    config["blender"] = {"port": port, "resolution": 128, "samples": 1, "timeout_sec": 120}
    config["trellis"]["gpu_uuid"] = GPU_ID
    write_json(cfg, config)
    (project / "ref.png").write_bytes(png((110, 60, 10, 255)))
    specification = {"asset_name": "Copper_Handle", "height_m": 0.35, "triangle_budget": 550}

    def control():
        process = subprocess.run([sys.executable, "-I", str(entry), "worker", "control", "--once"], cwd=project,
                                 check=True, text=True, capture_output=True, timeout=180)
        assert json.loads(process.stdout)["processed"] is True, [
            read_json(path)["detail"] for path in project.glob("output/trellis-props/*/job.json")
        ]

    if source_kind == "image":
        accepted = installed_tool(project, entry, "submit_asset", specification | {"image_path": "ref.png"})
    else:
        received = []

        class ImageServer(BaseHTTPRequestHandler):
            def do_POST(self):
                incoming = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                received.append(incoming)
                content = json.dumps({"data": [{"b64_json": b64encode(png("orange")).decode()}]}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                self.wfile.write(content)

            def log_message(self, *args):
                pass

        with ThreadingHTTPServer(("127.0.0.1", 0), ImageServer) as server:
            url = f"http://127.0.0.1:{server.server_port}/v1/images/generations"
            config["image_backend"] = {"endpoint": url, "model": "local-image-fixture"}
            write_json(cfg, config)
            serving = Thread(target=server.serve_forever, daemon=True)
            serving.start()
            try:
                accepted = installed_tool(project, entry, "submit_asset",
                                          specification | {"prompt": "An original copper handle with an open loop"})
                assert accepted["status"] == "QUEUED_IMAGE"
                control()
            finally:
                server.shutdown()
                serving.join()
        assert len(received) == 1 and "An original copper handle" in received[0]["prompt"]
    store = JobStore(Settings.load(project))
    monkeypatch.setattr(worker, "probe_gpu", lambda uuid: GPU(GPU_ID, "fixture", 24576, 1000, 23576, 50))

    def generate(settings, spec, image, attempt, gpu, locks):
        torus_glb(attempt / "draft.glb", degenerate_face=checkout)
        return {"model": "fixture", "model_revision": "test"}

    monkeypatch.setattr(worker, "generate_glb", generate)
    assert worker.Worker(store).tick("gpu")
    for _ in range(2):
        control()
    complete = installed_tool(project, entry, "get_asset_status", {"job_id": accepted["job_id"]})
    assert complete["status"] == "COMPLETED", complete
    assert complete["visual_review"] == "SKIPPED"
    assert complete["calls"] == {"image": int(source_kind == "text"), "trellis": 1, "review": 0}
    assert Path(complete["artifacts"]["blend"]).is_file()
    assert inspect_glb(Path(complete["artifacts"]["glb"]))["textures"]
    report = read_json(Path(complete["artifacts"]["blender_report"]))
    assert sum(report["removed_degenerate_faces"]["draft"].values()) == int(checkout)
    assert report["before"]["triangles"] > report["after"]["triangles"] <= 550
    assert all(report["export"]["reimport_checks"]["checks"].values())
    assert report["blend_reopen"]["valid"]
    geometry = report["export"]["reimport_checks"]["reimported"]
    assert geometry["bounds"]["size"][2] == pytest.approx(.35, abs=.0002)
    assert geometry["bounds"]["min"][2] == pytest.approx(0., abs=.0002)
    with Image.open(complete["artifacts"]["final_front"]) as rendered:
        alpha = rendered.getchannel("A")
        assert alpha.getpixel((rendered.width // 2, rendered.height // 2)) == 0
        assert alpha.getbbox()
    job = read_json(Path(complete["report"]))
    constraints = {k: job["request"][k] for k in ("prompt", "height_m", "pivot", "triangle_budget", "reviewer_model")}
    baseline = tmp_path / "baseline.json"
    write_json(baseline, {"technical_passed": True, "constraints": constraints, "wall_sec": 60.0, "opencode_calls": 5,
                          "reference_sha256": job["source"]["normalized"]["sha256"]})
    comparison = compare(Path(complete["report"]), baseline, 2)
    assert comparison["blender_only"]["opencode_calls"] == 5 and comparison["trellis"]["worker_model_calls"]["trellis"] == 1
