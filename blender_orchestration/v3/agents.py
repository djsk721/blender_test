"""Isolated, bounded, single-flight agent invocation.

The producer uses a fresh OpenCode session with no MCP servers and built-in tools denied.
GPT roles can use fresh, read-only Codex sessions with tool activity rejected. Two resource
fixes over the legacy OpenCode invocation:

* The global config routes the ``title`` and ``compaction`` agents to the local Qwen model,
  which Strata serves with a single slot. The isolated config reroutes both to the session's own
  model and disables auto-compaction, so a reviewer call can never queue a hidden Qwen request.
* Calls are serialized with a file lock so the harness never issues concurrent model requests.
"""

from __future__ import annotations

import fcntl
import json
import re
import shutil
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any

from ..multimodal_qa import _extract_json_object, parse_opencode_json_events
from ..rubric_evaluator import ISOLATED_NO_MCP_OPENCODE_CONFIG, build_isolated_opencode_env, detect_quota_error
from .provenance import is_agy_model

LOCK_PATH = Path(tempfile.gettempdir()) / "blender_harness_v3_model.lock"
_ANSI_OR_CTRL_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]|[\r]")


def response_failure(raw: dict[str, Any], model_id: str) -> str | None:
    """Fail closed even if OpenCode returns exit zero with a provider error event."""
    if raw.get('model_id') != model_id:
        return 'missing or mismatched model identity'
    failure = raw.get('errors') or raw.get('quota_blocked') or raw.get('stderr')
    if (raw.get('returncode') != 0 or not raw.get('session_id') or raw.get('errors')
            or raw.get('quota_blocked') or raw.get('timed_out')):
        return f"rc={raw.get('returncode')}: {str(failure or 'missing session')[:1500]}"
    return None


def isolated_config_overrides(model_id: str) -> dict[str, Any]:
    return {
        "agents": {"title": {"model": model_id}, "compaction": {"model": model_id}},
        "compaction": {"auto": False},
        "mcp": {"servers": {}},
    }


def strata_health(base_url: str = "http://127.0.0.1:8080", timeout: float = 5.0) -> dict[str, Any]:
    try:
        with urllib.request.urlopen(f"{base_url}/v1/models", timeout=timeout) as resp:
            data = json.load(resp)
        model = (data.get("data") or [{}])[0]
        return {"ok": (model.get("status") or {}).get("value") == "loaded", "model": model.get("id")}
    except Exception as exc:  # network errors are reported, not raised
        return {"ok": False, "error": str(exc)[:200]}


def _agy_leaf_model(model_id: str) -> str:
    base = str(model_id).partition("#")[0].strip()
    if "/" in base:
        return base.split("/", 1)[1].strip()
    return base


def list_agy_models(timeout_sec: int = 30) -> set[str]:
    """Return available leaf model IDs reported by `agy models`."""
    res = subprocess.run(["agy", "models"], capture_output=True, text=True, check=True, timeout=timeout_sec)
    models: set[str] = set()
    for raw_line in (res.stdout or "").splitlines():
        clean = _ANSI_OR_CTRL_RE.sub("", raw_line).strip()
        if not clean or clean.startswith("Fetching "):
            continue
        token = clean.split()[0]
        if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]+", token):
            models.add(token)
    return models


def verify_agy_models(model_ids: set[str], *, list_fn: Any = None) -> None:
    """Verify every `agy/` or `gemini/` model ID is currently exposed by `agy models`."""
    agy_ids = sorted(m for m in model_ids if is_agy_model(m))
    if not agy_ids:
        return
    available = (list_fn or list_agy_models)()
    missing = [m for m in agy_ids if _agy_leaf_model(m) not in available]
    if missing:
        raise ValueError("Gemini (agy) model IDs unavailable: " + ", ".join(missing))


def detect_gemini_quota_error(errors: list[str] | None, stderr: str = "") -> dict[str, Any] | None:
    """Detect OpenCode or Gemini/agy quota and rate-limit failures."""
    if quota := detect_quota_error(errors):
        return quota
    needles = ("resource_exhausted", "quota", "rate_limit", "rate limit", "too many requests", "429")
    for item in [*(errors or []), stderr]:
        text = str(item or "").strip()
        if text and any(n in text.lower() for n in needles):
            return {
                "quota_exceeded": True,
                "resets_in_seconds": None,
                "resets_at": None,
                "raw_excerpt": text[:500],
            }
    return None


def _rewrite_prompt_for_agy_attachments(prompt: str, staged_pairs: list[tuple[str, str]]) -> str:
    """Stage exact relative paths and replace tool-ban phrasing that blocks `read_file`."""
    body = str(prompt or "")
    replacement = (
        "Use ONLY your `read_file` tool to inspect every staged attachment image below; "
        "do not call any other tools, shell commands, or MCP servers."
    )
    body = body.replace("Do not call tools.", replacement)
    body = body.replace("Do NOT call any tools, bash, or MCP servers.", replacement)
    listing = "\n".join(f"- `{rel_path}` (original attachment: `{orig_name}`)" for rel_path, orig_name in staged_pairs)
    preamble = (
        "STAGED ATTACHMENTS IN CURRENT WORKSPACE (in exact order referenced below):\n"
        f"{listing}\n\n"
        "MANDATORY INSPECTION STEP:\n"
        "1. Call `read_file` (in parallel) on ALL staged image files listed above before answering.\n"
        "2. Inspect ONLY those staged attachments. Do NOT run shell commands, do NOT edit files, "
        "and do NOT invoke any other tools or write Python code.\n"
        "3. Return ONLY the single valid JSON object requested below.\n\n"
    )
    return preamble + body


_SHORT_QUOTA_RESET_RE = re.compile(
    r"resets\s+in\s+(?:(\d+)\s*h)?\s*(?:(\d+)\s*m)?\s*(?:(\d+)\s*s)?",
    re.IGNORECASE,
)


def _parse_short_quota_reset_seconds(
    errors: list[str] | None,
    stderr: str = "",
    *,
    max_wait_sec: int = 240,
) -> int | None:
    """Return reset wait in seconds only for brief transient agy cooldowns."""
    for item in [*(errors or []), stderr]:
        text = str(item or "")
        match = _SHORT_QUOTA_RESET_RE.search(text)
        if not match or not any(match.groups()):
            continue
        total = int(match.group(1) or 0) * 3600 + int(match.group(2) or 0) * 60 + int(match.group(3) or 0)
        if 1 <= total <= max_wait_sec:
            return total
    return None


def invoke_agy_isolated(
    model_id: str,
    prompt: str,
    *,
    files: list[Path] | None = None,
    timeout_sec: int = 600,
    title: str = "Harness V3",
    lock_path: Path = LOCK_PATH,
) -> dict[str, Any]:
    """Run an isolated single-turn Gemini session via `agy --print` with staged attachments."""
    del title  # agy --print uses ephemeral standalone print execution
    attached: list[str] = []
    for fp in files or []:
        rp = Path(fp).resolve()
        if not rp.is_file():
            raise ValueError(f"Missing model attachment: {rp}")
        attached.append(str(rp))

    leaf_model = _agy_leaf_model(model_id)
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    result: dict[str, Any] = {}
    for attempt in range(2):
        t0 = time.monotonic()
        with open(lock_path, "a") as lock:
            deadline = t0 + timeout_sec
            while True:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        raise TimeoutError("Timed out waiting for the isolated model request lock")
                    time.sleep(0.15)
            waited = round(time.monotonic() - t0, 3)
            try:
                with tempfile.TemporaryDirectory(prefix="agy_v3_") as tmpdir:
                    attach_dir = Path(tmpdir) / "attachments"
                    attach_dir.mkdir(parents=True, exist_ok=True)
                    staged_pairs: list[tuple[str, str]] = []
                    for idx, src in enumerate(attached, 1):
                        src_p = Path(src)
                        dst_name = f"{idx:02d}_{src_p.name}"
                        shutil.copy2(src_p, attach_dir / dst_name)
                        staged_pairs.append((f"attachments/{dst_name}", src_p.name))
                    full_prompt = _rewrite_prompt_for_agy_attachments(prompt, staged_pairs)
                    cmd = [
                        "agy",
                        "--model",
                        leaf_model,
                        "--mode",
                        "plan",
                        "--output-format",
                        "json",
                        "--print-timeout",
                        f"{int(timeout_sec)}s",
                        "--print",
                        full_prompt,
                    ]
                    res = subprocess.run(
                        cmd,
                        cwd=tmpdir,
                        capture_output=True,
                        text=True,
                        timeout=timeout_sec + 15,
                        check=False,
                    )
                stdout, rc, timed_out, stderr = res.stdout or "", res.returncode, False, res.stderr or ""
            except subprocess.TimeoutExpired as exc:
                stdout = exc.stdout.decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
                stderr = exc.stderr.decode("utf-8", "replace") if isinstance(exc.stderr, bytes) else (exc.stderr or "")
                rc, timed_out = 124, True
            finally:
                fcntl.flock(lock, fcntl.LOCK_UN)

        payload: dict[str, Any] | None = None
        try:
            loaded = json.loads(stdout)
            if isinstance(loaded, dict):
                payload = loaded
        except json.JSONDecodeError:
            payload = _extract_json_object(stdout)

        session_id = str((payload or {}).get("conversation_id") or "")
        status = str((payload or {}).get("status") or "")
        text = str((payload or {}).get("response") or "")
        usage = (payload or {}).get("usage") if isinstance((payload or {}).get("usage"), dict) else {}
        tokens = {
            "input": int(usage.get("input_tokens") or 0),
            "output": int(usage.get("output_tokens") or 0),
            "reasoning": int(usage.get("thinking_tokens") or 0),
            "cache": {"read": int(usage.get("cache_read_tokens") or 0), "write": 0},
        }
        errors: list[str] = []
        if timed_out:
            errors.append(f"Timed out after {timeout_sec}s")
        if payload is None:
            errors.append("Invalid or empty agy JSON output")
        else:
            if payload.get("error"):
                errors.append(str(payload["error"]))
            if status and status != "SUCCESS":
                errors.append(f"agy status={status}")
            if not session_id:
                errors.append("agy response missing conversation_id")
        if rc != 0 and not errors:
            errors.append(f"agy exited with rc={rc}")

        quota_blocked = detect_gemini_quota_error(errors, stderr)
        result = {
            "returncode": rc,
            "duration_sec": round(time.monotonic() - t0, 3),
            "lock_wait_sec": waited,
            "session_id": session_id,
            "text": text,
            "tokens": tokens,
            "compactions": 0,
            "errors": errors,
            "quota_blocked": quota_blocked,
            "stderr": stderr[-400:],
            "timed_out": timed_out,
            "attached_files": attached,
            "model_id": model_id,
            "transport": "agy",
        }
        if attempt == 0 and quota_blocked:
            wait_sec = _parse_short_quota_reset_seconds(errors, stderr)
            if wait_sec is not None:
                time.sleep(wait_sec + 4)
                continue
        break

    return result


def is_codex_model(model_id: str) -> bool:
    return model_id.startswith('codex/')


def _parse_codex_review_events(stdout: str) -> dict[str, Any]:
    session_id = ''
    messages = []
    errors = []
    tokens = {}
    completed = False
    for line in stdout.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(event, dict):
            continue
        event_type = event.get('type')
        if event_type == 'thread.started':
            session_id = event.get('thread_id', '')
        elif event_type == 'turn.completed':
            completed = True
            tokens = event.get('usage', {})
        elif event_type in {'error', 'turn.failed'}:
            errors.append(line)
        elif event_type in {'item.started', 'item.updated', 'item.completed'}:
            item = event.get('item') or {}
            kind = item.get('type')
            if kind == 'agent_message' and event_type == 'item.completed' and item.get('text'):
                messages.append(item['text'])
            elif kind not in {'agent_message', 'reasoning'}:
                errors.append(f'Codex reviewer emitted an unexpected {kind} item')
    if not completed or not messages:
        errors.append('Codex reviewer did not complete a textual response')
    return {'session_id': session_id, 'text': '\n'.join(messages), 'errors': errors, 'tokens': tokens, 'compactions': 0}


def invoke_isolated(model_id: str, prompt: str, *, files: list[Path] | None = None, timeout_sec: int = 600,
                    title: str = "Harness V3", lock_path: Path = LOCK_PATH, strict_codex: bool = False,
                    codex_reasoning_effort: str | None = None) -> dict[str, Any]:
    if strict_codex and not is_codex_model(model_id):
        raise ValueError('The GPT-first transport requires a Codex model')
    if is_agy_model(model_id):
        return invoke_agy_isolated(
            model_id,
            prompt,
            files=files,
            timeout_sec=timeout_sec,
            title=title,
            lock_path=lock_path,
        )
    codex = is_codex_model(model_id)
    if codex:
        cmd = ['codex', 'exec', '--ignore-user-config', '--ephemeral', '--json', '--sandbox', 'read-only',
               '--skip-git-repo-check', '--model', model_id.removeprefix('codex/'), '-c', 'approval_policy="never"']
        if strict_codex:
            cmd.extend(['--disable', 'shell_tool', '--disable', 'apps', '--disable', 'browser_use',
                        '--disable', 'in_app_browser', '-c', 'mcp_servers={}'])
        if codex_reasoning_effort:
            cmd.extend(['-c', 'model_reasoning_effort=' + json.dumps(codex_reasoning_effort)])
    else:
        cmd = ["opencode", "run", "--standalone", "--archived", "--format", "json", "-m", model_id, "--title", title]
    attached: list[str] = []
    for fp in files or []:
        rp = Path(fp).resolve()
        if not rp.is_file():
            raise ValueError(f"Missing model attachment: {rp}")
        if not strict_codex:
            cmd.extend(['--image' if codex else '--file', str(rp)])
        attached.append(str(rp))
    if not codex:
        cmd.append(prompt)
    t0 = time.monotonic()
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with open(lock_path, "a") as lock:
        deadline = t0 + timeout_sec
        while True:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise TimeoutError('Timed out waiting for the isolated model request lock')
                time.sleep(0.15)
        waited = round(time.monotonic() - t0, 3)
        try:
            with tempfile.TemporaryDirectory(prefix="oc_v3_") as tmpdir:
                if codex:
                    if strict_codex:
                        for index, path in enumerate(attached, 1):
                            # Hide workspace, actor, and candidate identifiers embedded in source paths.
                            original = Path(path)
                            neutral_dir = Path(tmpdir) / 'images' / str(index)
                            neutral_dir.mkdir(parents=True)
                            staged = neutral_dir / original.name
                            shutil.copyfile(original, staged)
                            cmd.extend(['--image', str(staged.relative_to(tmpdir))])
                    res = subprocess.run(cmd, cwd=tmpdir, input=prompt, capture_output=True, text=True,
                                         timeout=timeout_sec, check=False)
                else:
                    env = build_isolated_opencode_env(tmpdir)
                    cfg_path = Path(env["XDG_CONFIG_HOME"]) / "opencode" / "opencode.json"
                    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
                    cfg.update(isolated_config_overrides(model_id))
                    cfg_path.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
                    (Path(tmpdir) / "opencode.json").write_text(json.dumps(ISOLATED_NO_MCP_OPENCODE_CONFIG), encoding="utf-8")
                    res = subprocess.run(cmd, cwd=tmpdir, env=env, capture_output=True, text=True,
                                         timeout=timeout_sec, check=False)
            stdout, rc, timed_out, stderr = res.stdout, res.returncode, False, res.stderr or ""
        except subprocess.TimeoutExpired as exc:
            stdout = exc.stdout.decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
            rc, timed_out, stderr = 124, True, ""
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)
    parsed = _parse_codex_review_events(stdout) if codex else parse_opencode_json_events(stdout)
    errors = list(parsed["errors"]) + ([f"Timed out after {timeout_sec}s"] if timed_out else [])
    return {
        "returncode": rc, "duration_sec": round(time.monotonic() - t0, 3), "lock_wait_sec": waited,
        "session_id": parsed["session_id"] or "", "text": parsed["text"], "tokens": parsed["tokens"],
        "compactions": parsed["compactions"], "errors": errors, "quota_blocked": detect_quota_error(errors),
        "stderr": stderr[-400:], "timed_out": timed_out, "attached_files": attached, "model_id": model_id,
    }
