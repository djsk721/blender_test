"""A lightweight stdio MCP endpoint for job submission and status."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import sys
from threading import Lock

from .jobs import JobStore, MAX_WAIT_SECONDS, STOP_WAITING
from .settings import (
    GENERATION_LIMITS, PIVOTS, PREVIEW_LIMITS, QUALITY_PRESETS, RESOLUTIONS, SAMPLER_LIMITS, SAMPLER_STAGES,
    AssetRequest, InputError,
)


PROTOCOLS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
IMAGE_PATH = {"type": "string", "description": "Existing image path within this OpenCode project"}
JOB = {"type": "string", "pattern": "^[0-9a-f]{32}$"}
SAMPLER_STAGE = {
    "type": "object",
    "properties": {
        name: {"type": kind, "minimum": minimum, "maximum": maximum}
        for name, (kind, minimum, maximum) in SAMPLER_LIMITS.items()
    },
    "additionalProperties": False,
}
FINISH = {
    "asset_name": {"type": "string", "pattern": "^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$"},
    "height_m": {"type": ["number", "null"], "minimum": 0.001, "maximum": 1000},
    "pivot": {"type": "string", "enum": list(PIVOTS), "default": "floor_center"},
    "triangle_budget": {"type": "integer", "minimum": 4, "maximum": 1000000,
                        "description": "Upper limit for the Blender delivery mesh"},
    **{name: {"type": "integer", "minimum": minimum, "maximum": maximum}
       for name, (minimum, maximum) in PREVIEW_LIMITS.items()},
    "reviewer_model": {"type": ["string", "null"], "description": "Optional OpenCode vision model in provider/model form"},
}


def _tool(name, description, fields, required):
    return {"name": name, "description": description, "inputSchema": {
        "type": "object", "properties": fields, "required": required, "additionalProperties": False,
    }}


TOOLS = {tool["name"]: tool for tool in (
    _tool("submit_asset", "Queue a static TRELLIS.2 asset from an image or a written design. Returns a job ID immediately.", {
        **FINISH, "image_path": IMAGE_PATH, "prompt": {"type": "string", "maxLength": 6000},
        "quality": {"type": "string", "enum": list(QUALITY_PRESETS),
                    "description": "preview for exploration, high for 1024 and 2K, max for 1536 and 4K. Explicit options override the preset."},
        "resolution": {"type": "string", "enum": list(RESOLUTIONS)},
        "seed": {"type": "integer", "minimum": 0, "maximum": 4294967295, "default": 42},
        **{name: {"type": "integer", "minimum": minimum, "maximum": maximum}
           for name, (minimum, maximum) in GENERATION_LIMITS.items()},
        "sampler": {"type": "object", "properties": {stage: SAMPLER_STAGE for stage in SAMPLER_STAGES},
                    "additionalProperties": False},
        "remesh": {"type": "boolean", "description": "Use O-Voxel remeshing before baking"},
        "low_vram": {"type": "boolean", "description": "Offload models between stages; defaults to the GPU worker setting"},
    }, ["asset_name"]),
    _tool("get_asset_status", "Read the status and artifact paths for an existing job.", {"job_id": JOB}, ["job_id"]),
    _tool("wait_asset", "Wait for the next progress update on an existing job. Returns on change, completion, or timeout.", {
        "job_id": JOB,
        "after": {"type": "string", "pattern": "^[0-9a-f]{64}$", "description": "Revision from the last job status"},
        "timeout_sec": {"type": "integer", "minimum": 1, "maximum": MAX_WAIT_SECONDS, "default": MAX_WAIT_SECONDS},
    }, ["job_id", "after"]),
    _tool("resume_asset", "Retry a failed phase or supply an image when a job is waiting for one.",
          {"job_id": JOB, "image_path": IMAGE_PATH}, ["job_id"]),
    _tool("refine_asset", "Queue Blender-only changes to the verified draft of an existing job.",
          {"job_id": JOB, **FINISH}, ["job_id"]),
)}


def call_tool(store: JobStore, name: str, args: dict, auto_workers: tuple[str, ...] = ()) -> dict:
    schema = TOOLS[name]["inputSchema"]
    if not isinstance(args, dict) or args.keys() - schema["properties"].keys() or set(schema["required"]) - args.keys():
        raise InputError("Tool arguments do not match the input schema")
    args = dict(args)
    if name == "submit_asset":
        image_path = args.pop("image_path", None)
        if image_path is None and "resolution" not in args and store.settings.text_quality:
            args.setdefault("quality", store.settings.text_quality)
        result = store.submit(request=AssetRequest(**args), image_path=image_path)
    elif name in {"get_asset_status", "wait_asset"}:
        result = store.status(args["job_id"])
    elif name == "resume_asset":
        result = store.resume(**args)
    else:
        job_id = args.pop("job_id")
        result = store.refine(job_id, **args)

    workers = {}
    if auto_workers and result["status"] not in STOP_WAITING:
        from .worker import ensure_workers
        workers = ensure_workers(store, auto_workers)
    if name == "wait_asset":
        result = store.wait(**args)
    if workers:
        result["workers"] = workers
    return result


def _error(code: int, message: str) -> dict:
    return {"error": {"code": code, "message": message}}


def reply(store: JobStore, request, auto_workers: tuple[str, ...] = ()) -> dict | None:
    if not isinstance(request, dict) or request.get("jsonrpc") != "2.0" or not isinstance(request.get("method"), str):
        return {"jsonrpc": "2.0", "id": None, **_error(-32600, "Invalid request")}
    if "id" not in request:
        return None
    base = {"jsonrpc": "2.0", "id": request["id"]}
    params = request.get("params", {})
    if not isinstance(params, dict):
        return base | _error(-32602, "Expected object parameters")
    method = request["method"]
    if method == "initialize":
        requested = params.get("protocolVersion")
        result = {
            "protocolVersion": requested if requested in PROTOCOLS else PROTOCOLS[0],
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "trellis-prop", "version": "1.1.0"},
            "instructions": ("Load the trellis-prop skill for explicit TRELLIS.2 static asset requests. After submitting, "
                             "use wait_asset with the returned job ID and revision to follow the job in this session."),
        }
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": list(TOOLS.values())}
    elif method == "tools/call":
        name = params.get("name")
        if not isinstance(name, str) or name not in TOOLS:
            return base | _error(-32602, "Unknown tool name")
        try:
            data = call_tool(store, name, params.get("arguments", {}), auto_workers)
            result = {"content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False)}]}
        except (OSError, ValueError) as exc:
            result = {"isError": True, "content": [{"type": "text", "text": str(exc)}]}
    else:
        return base | _error(-32601, "Unknown method")
    return base | {"result": result}


def serve(store: JobStore, auto_workers: tuple[str, ...] = ()) -> None:
    output = Lock()

    def emit(message):
        if message is not None:
            with output:
                print(json.dumps(message, ensure_ascii=False), flush=True)

    def dispatch(request):
        emit(reply(store, request, auto_workers))

    # Status watches can outlive a tool turn. Keep ping and ordinary tool calls available while they wait.
    with ThreadPoolExecutor(max_workers=4) as watches:
        for line in sys.stdin:
            try:
                request = json.loads(line)
            except (ValueError, UnicodeError):
                emit({"jsonrpc": "2.0", "id": None, **_error(-32700, "Invalid JSON")})
                continue
            params = request.get("params") if isinstance(request, dict) and request.get("method") == "tools/call" else None
            if isinstance(params, dict) and params.get("name") == "wait_asset":
                watches.submit(dispatch, request)
            else:
                dispatch(request)
