"""Dispatch a fixed prop processing pass to a private Blender MCP runtime."""

from __future__ import annotations

import json
import os
from pathlib import Path
import socket
import subprocess

from blender_orchestration import mcp_adapter

from .jobs import inspect_glb, machine_lock, read_json, receipt, record_progress, try_lock, write_json
from .settings import InputError, Settings


class BlenderBusy(RuntimeError):
    """The dedicated Blender session is in use."""


def validate_renders(render_dir: Path, previews: dict) -> dict:
    from PIL import Image, ImageChops

    renders = {}
    masks = {}
    for stage, records in previews.items():
        for item in records:
            path = Path(item["path"])
            if not path.resolve().is_relative_to(render_dir.resolve()) or not path.is_file():
                raise InputError("Blender returned an invalid preview path")
            with Image.open(path) as im:
                if im.format != "PNG" or im.size != tuple(item["resolution"]) or "A" not in im.getbands():
                    raise InputError("Expected a Blender RGBA preview with the requested resolution")
                alpha = im.getchannel("A")
                mask = alpha.point(lambda p: 255 if p >= 128 else 0)
                if mask.getbbox() is None or mask.getextrema() == (255, 255):
                    raise InputError("Blender rendered an empty or unframed preview")
                masks[(stage, item["view"])] = mask
            renders[f"{stage}_{item['view']}"] = receipt(path, render_dir)
    views = ("front", "three_quarter", "rear")
    if not all(("final", view) in masks for view in views):
        raise InputError("Missing final Blender views")
    silhouette = {}
    if previews.get("before"):
        for view in views:
            before, after = masks[("before", view)], masks[("final", view)]
            intersect = ImageChops.darker(before, after).histogram()[255]
            union = ImageChops.lighter(before, after).histogram()[255]
            silhouette[view] = round(intersect / union, 5)
    return {"renders": renders, "silhouette_iou": silhouette}


def finish_prop(settings: Settings, draft: Path, attempt: Path, request: dict) -> dict:
    inspect_glb(draft)
    port = settings.blender.port
    with try_lock(machine_lock(f"blender-{port}")) as locked:
        if locked is None:
            raise BlenderBusy("Another prop job is using the dedicated Blender port")
        with socket.socket() as probe:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                probe.bind(("127.0.0.1", port))
            except OSError as exc:
                raise BlenderBusy(f"Blender port {port} is occupied") from exc
        return _dispatch(settings, draft, attempt, request)


def _dispatch(settings: Settings, draft: Path, attempt: Path, request: dict) -> dict:
    wrapper = settings.project / ".opencode" / "mcp" / "blender" / "mcp_wrapper.py"
    if not wrapper.is_file():
        raise InputError("Install the Blender MCP wrapper in the control project")
    runtime = attempt / "mcp_runtime"
    env = {
        "BLENDER_HOST": "127.0.0.1", "BLENDER_PORT": str(settings.blender.port),
        "BLENDER_MCP_PROJECT_ROOT": str(settings.project), "BLENDER_MCP_CONFIG": str(wrapper.with_name("config.json")),
        "BLENDER_MCP_RUNTIME_DIR": str(runtime), "BLENDER_MCP_AUTO_RESTORE": "false",
        "BLENDER_MCP_MANAGE_EXTERNAL": "false", "BLENDER_RENDER_DEVICE": "CPU",
        "BLENDER_CPU_SOFTWARE_VIEWPORT": "true", "BLENDER_MCP_IDLE_TIMEOUT": "180",
    }
    transport = mcp_adapter.TimeoutStdioMCPTransport(
        wrapper_path=wrapper, cwd=settings.project, env_overrides=env, rpc_timeout_sec=settings.blender.timeout_sec,
    )
    adapter = mcp_adapter.MCPAdapter(transport, reference_mode="REFERENCE_GUIDED", allow_external_assets=False)
    import_roots = [str(Path(module).resolve().parents[1]) for module in (mcp_adapter.__file__, __file__)]
    render_settings = {
        "resolution": request.get("preview_resolution") or settings.blender.resolution,
        "samples": request.get("preview_samples") or settings.blender.samples,
    }
    code = (
        "import json, sys\n"
        f"for root in {import_roots!r}:\n"
        "    if root not in sys.path:\n"
        "        sys.path.insert(0, root)\n"
        "from trellis_prop.blender_ops import process_prop\n"
        f"result = process_prop({str(draft)!r}, {str(attempt)!r}, {request!r}, {render_settings!r})\n"
        "print('__ORCH_JSON__:' + json.dumps({'valid': result['valid']}))\n"
    )
    try:
        adapter.discover_capabilities()
        result = adapter.execute_blender_json(
            code, user_prompt="Import and validate the generated static prop", stage="prop_finish",
        )["parsed"]
        if result["valid"]:
            record_progress(attempt, "reopening_blend", "Reopening and validating the packed Blender file")
            report_path = attempt / "blender.json"
            report = read_json(report_path)
            reopen_code = (
                "import bpy, json\n"
                "from blender_orchestration import blender_toolkit as bt\n"
                "from trellis_prop.blender_ops import compare_inventory\n"
                f"bpy.ops.wm.open_mainfile(filepath={str(attempt / 'candidate.blend')!r}, use_scripts=False)\n"
                "objects = bt.glb_export_objects(bpy.context.scene)\n"
                f"result = compare_inventory({report['after']!r}, objects, {request!r})\n"
                "print('__ORCH_JSON__:' + json.dumps(result))\n"
            )
            reopened = adapter.execute_blender_json(
                reopen_code, user_prompt="Reopen the packed Blender checkpoint", stage="prop_reopen_blend",
            )["parsed"]
            report.update(blend_reopen=reopened, valid=reopened["valid"])
            write_json(report_path, report)
    finally:
        adapter.close()
        write_json(attempt / "mcp_calls.json", adapter.call_trace)
        state_path = runtime / "state.json"
        if state_path.is_file() and read_json(state_path).get("ownership") == "managed":
            with (attempt / "mcp_cleanup.log").open("w", encoding="utf-8") as log:
                try:
                    subprocess.run([str(wrapper.with_name("stop.sh")), "--force", "--discard-session"],
                                   cwd=settings.project, env=os.environ.copy() | env, stdout=log,
                                   stderr=subprocess.STDOUT, timeout=55, check=False)
                except (OSError, subprocess.TimeoutExpired):
                    log.write("\nPrivate Blender runtime cleanup deferred to its watchdog.\n")

    report = read_json(attempt / "blender.json")
    if not report["valid"]:
        failed = [key for key, value in report.get("checks", {}).items() if not value]
        failed += [f"roundtrip.{key}" for key, value in report.get("export", {}).get("reimport_checks", {})
                   .get("checks", {}).items() if not value]
        failed += [f"blend_reopen.{key}" for key, value in report.get("blend_reopen", {}).get("checks", {}).items()
                   if not value]
        raise InputError("Blender technical validation failed" + (": " + ", ".join(failed) if failed else ""))
    blend = attempt / "candidate.blend"
    with blend.open("rb") as stream:
        signature = stream.read(7)
        if signature != b"BLENDER" and signature[:4] != b"\x28\xb5\x2f\xfd" and signature[:2] != b"\x1f\x8b":
            raise InputError("Blender checkpoint has an invalid file header")
    inspect_glb(attempt / "candidate.glb")
    previews = validate_renders(attempt, report["previews"])
    return {"valid": True, "blender_version": report["blender_version"],
            "artifacts": {"blend": receipt(blend, attempt), "glb": receipt(attempt / "candidate.glb", attempt),
                          "blender_report": receipt(attempt / "blender.json", attempt), **previews["renders"]},
            "silhouette_iou": previews["silhouette_iou"], "triangle_count": report["after"]["triangles"]}
