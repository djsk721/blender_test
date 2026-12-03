"""OpenCode CLI session configuration and JSON event decoding."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


def isolated_session_environment(workspace: Path, model_ids: tuple[str, ...], skills: tuple[str, ...],
                         project_root: Path | None = None) -> dict[str, str]:
    env = os.environ.copy()
    sources = [Path(env.get('XDG_CONFIG_HOME') or Path.home() / '.config') / 'opencode' / 'opencode.json']
    if project_root is not None:
        sources.append(project_root / 'opencode.json')
    selected = {model.split('/', 1)[0] for model in model_ids}
    providers = {}
    for source in sources:
        if source.is_file():
            config = json.loads(source.read_text(encoding='utf-8'))
            for provider, settings in config.get('providers', {}).items():
                if provider in selected:
                    previous = providers.get(provider, {})
                    providers[provider] = _merge_provider_settings(previous, settings)
    for key in ('OPENCODE_CONFIG', 'OPENCODE_CONFIG_CONTENT', 'OPENCODE_CONFIG_DIR', 'OPENCODE_PERMISSION'):
        env.pop(key, None)
    # OpenCode resolves its session location from PWD before consulting the process cwd.
    env['PWD'] = str(workspace)
    env['XDG_CONFIG_HOME'] = str(workspace / 'settings')
    env['OPENCODE_DISABLE_CLAUDE_CODE'] = '1'
    config_dir = Path(env['XDG_CONFIG_HOME']) / 'opencode'
    config_dir.mkdir(parents=True)
    model_id = model_ids[0]
    config = {
        'model': model_id,
        'agents': {agent: {'model': model_id} for agent in ('title', 'compaction')},
        'compaction': {'auto': False},
        'share': 'disabled',
        'mcp': {'servers': {}},
        'permissions': [{'action': '*', 'resource': '*', 'effect': 'deny'}],
    }
    if providers:
        config['providers'] = providers
    if skills:
        for skill in skills:
            config['permissions'].append({'action': 'skill', 'resource': skill, 'effect': 'allow'})
        # OpenCode authorizes files inside its session location by workspace-relative resource.
        config['permissions'].append({'action': 'read', 'resource': '.opencode/skills/**',
                                      'effect': 'allow'})
    (config_dir / 'opencode.json').write_text(json.dumps(config), encoding='utf-8')
    return env


def _merge_provider_settings(base: dict, override: dict) -> dict:
    merged = dict(base)
    for key, value in override.items():
        previous = merged.get(key)
        merged[key] = _merge_provider_settings(previous, value) if isinstance(previous, dict) and isinstance(value, dict) else value
    return merged


def parse_opencode_json_events(stdout_text: str) -> dict[str, Any]:
    """Parse OpenCode `--format json` JSONL stream into session metadata & final assistant text."""
    session_id = ""
    text_chunks: list[str] = []
    tool_uses: list[dict[str, Any]] = []
    errors: list[str] = []
    compactions = 0
    tokens: dict[str, Any] = {}

    for raw_line in (stdout_text or "").splitlines():
        line = raw_line.strip()
        if not line or not line.startswith("{"):
            continue
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not session_id and ev.get("sessionID"):
            session_id = str(ev["sessionID"])
        etype = ev.get("type")
        part = ev.get("part") if isinstance(ev.get("part"), dict) else {}
        if etype == "text" and isinstance(part.get("text"), str):
            text_chunks.append(part["text"])
        elif etype == "tool_use":
            tool_uses.append(part)
        elif etype == "step_finish":
            if isinstance(ev.get("tokens"), dict):
                tokens = dict(ev["tokens"])
            elif isinstance(part.get("tokens"), dict):
                tokens = dict(part["tokens"])
        elif etype == "compaction":
            compactions += 1
        elif etype == "error":
            errors.append(json.dumps(ev))

    return {
        "session_id": session_id,
        "text": "\n".join(text_chunks).strip(),
        "tool_uses": tool_uses,
        "errors": errors,
        "compactions": compactions,
        "tokens": tokens,
    }
