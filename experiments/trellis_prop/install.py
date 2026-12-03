#!/usr/bin/env python3
"""Install the opt-in static prop pipeline into a separate OpenCode project."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from trellis_prop.jobs import sha256, write_json
from trellis_prop.settings import InputError


SOURCE = Path(__file__).resolve().parent
REPO = SOURCE.parents[1]
RUNTIME = Path(".opencode/trellis-prop")
SKILLS = Path(".opencode/skills")
VENDOR_SKILLS = ("blender-director", "materials", "asset-optimization", "export-pipeline", "qa-review")
RUNTIME_NAME = "run_trellis_prop.py"
MCP_ENTRY = {
    "type": "local",
    "command": ["python3", "-u", str(RUNTIME / RUNTIME_NAME), "mcp", "--auto-workers", "control", "gpu"],
    "cwd": ".",
    "disabled": False,
}


def bundle(gpu_only: bool) -> dict[Path, Path]:
    files = {RUNTIME / path.relative_to(SOURCE): path for path in (SOURCE / "trellis_prop").glob("*.py")}
    files[RUNTIME / RUNTIME_NAME] = SOURCE / RUNTIME_NAME
    files[RUNTIME / "README.md"] = REPO / "docs" / "trellis-prop-production.md"
    if gpu_only:
        return {target: source for target, source in files.items()
                if source.name not in {"blender_client.py", "blender_ops.py", "image_backend.py", "comfy_image.py",
                                       "mcp.py", "review.py"}}
    for name in ("mcp_adapter.py", "blender_toolkit.py", "opencode_cli.py"):
        relative = Path("blender_orchestration") / name
        files[RUNTIME / relative] = REPO / relative
    files[RUNTIME / "blender_orchestration" / "__init__.py"] = SOURCE / "runtime_init.py"
    upstream = REPO / SKILLS
    for name in (*VENDOR_SKILLS, "references"):
        for path in (upstream / name).rglob("*.md"):
            files[SKILLS / path.relative_to(upstream)] = path
    for name in ("LICENSE", "UPSTREAM.json"):
        files[SKILLS / name] = upstream / name
    trellis_skill = SKILLS / "trellis-prop" / "SKILL.md"
    files[trellis_skill] = REPO / trellis_skill
    return files


def object_file(path: Path) -> dict:
    settings = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    if not isinstance(settings, dict):
        raise InputError(f"Expected a JSON object in {path}")
    return settings


def copy_managed(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent, prefix=".install-", delete=False) as handle:
        pending = Path(handle.name)
        try:
            with source.open("rb") as contents:
                shutil.copyfileobj(contents, handle)
            handle.flush()
            os.fsync(handle.fileno())
            handle.close()
            pending.replace(target)
        finally:
            pending.unlink(missing_ok=True)


def install(project: Path, gpu_only: bool) -> None:
    if project.is_relative_to(REPO):
        raise InputError("Use the source checkout's OpenCode configuration, or install into a project outside it")
    manifest_path = project / RUNTIME / "manifest.json"
    config_path = project / ".opencode" / "trellis-prop.json"
    if manifest_path.is_symlink() or config_path.is_symlink():
        raise InputError("The TRELLIS manifest and project configuration must be regular files")
    registered = object_file(manifest_path).get("files", {})
    files = bundle(gpu_only)
    managed = dict(registered)
    for relative, source in files.items():
        target = project / relative
        if not target.resolve().is_relative_to(project) or target.is_symlink():
            raise InputError(f"Managed file must be inside the target project: {target}")
        if target.is_file():
            old_hash = sha256(target)
            if old_hash != sha256(source) and old_hash != registered.get(str(relative)):
                raise InputError(f"Existing project file conflicts with the installation: {target}")
        managed[str(relative)] = sha256(source)

    entry = MCP_ENTRY
    if not gpu_only:
        opencode_path = project / "opencode.json"
        if opencode_path.is_symlink():
            raise InputError("The target opencode.json must be project-local")
        existing_mcp = object_file(opencode_path).get("mcp", {})
        servers = existing_mcp.get("servers", {}) if isinstance(existing_mcp, dict) else None
        if not isinstance(servers, dict):
            raise InputError("The target opencode.json needs an object at mcp.servers")
        previous_entry = {**MCP_ENTRY, "command": MCP_ENTRY["command"][:4]}
        remote_entry = {**MCP_ENTRY, "command": MCP_ENTRY["command"][:-1]}
        current = servers.get("trellis_prop")
        if current == remote_entry:
            entry = remote_entry
        elif "trellis_prop" in servers and current not in (MCP_ENTRY, previous_entry):
            raise InputError("The target project already has a different trellis_prop MCP registration")

    project.mkdir(parents=True, exist_ok=True)
    if not gpu_only:
        subprocess.run([str(REPO / "scripts" / "install.sh"), str(project)], check=True)
    for relative, source in files.items():
        target = project / relative
        if target.is_file() and sha256(target) == managed[str(relative)]:
            continue
        copy_managed(source, target)
    if not config_path.exists():
        write_json(config_path, {
            "trellis": {"source_dir": None, "python": None, "gpu_uuid": None},
            "image_backend": None,
        })
    if not gpu_only:
        config = object_file(opencode_path)
        config["mcp"]["servers"]["trellis_prop"] = entry
        write_json(opencode_path, config)
    write_json(manifest_path, {"schema": 1, "files": managed})
    print(f"Installed TRELLIS prop {'GPU worker' if gpu_only else 'OpenCode project'} in {project}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--gpu-only", action="store_true", help="Install just the queue and GPU runtime")
    args = parser.parse_args()
    try:
        install(args.project.resolve(), args.gpu_only)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.exit(2, f"{exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
