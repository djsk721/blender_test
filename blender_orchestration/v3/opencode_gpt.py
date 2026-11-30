"""Fresh native OpenCode sessions for GPT Blender production and blind review."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time

from ..multimodal_qa import parse_opencode_json_events
from ..rubric_evaluator import detect_quota_error
from .provenance import is_opencode_gpt_model
from .provenance import sha256_text


STAGE_SKILLS = {
    'plan': ('blender-director', 'character-archetypes', 'character-artist', 'stylized-style'),
    'silhouette': ('character-artist', 'stylized-style', 'hair-groom', 'cloth-sim'),
    'face': ('character-artist', 'sculpting'),
    'hair': ('hair-groom',),
    'costume': ('character-artist', 'cloth-sim'),
    'modeling_gate': ('retopology', 'qa-review'),
    'materials': ('retopology', 'uv-workflow', 'texture-workflow', 'materials', 'lookdev'),
    'rigging': ('rigging',),
    'animation': ('animation',),
    'final': ('lookdev', 'qa-review', 'asset-optimization', 'export-pipeline', 'godot-export'),
}
REQUIRED_SKILLS = tuple(dict.fromkeys(skill for skills in STAGE_SKILLS.values() for skill in skills))


def _session_environment(workspace: Path, model_id: str, skills: tuple[str, ...]) -> dict[str, str]:
    env = os.environ.copy()
    source = Path(env.get('XDG_CONFIG_HOME') or Path.home() / '.config') / 'opencode' / 'opencode.json'
    source_config = json.loads(source.read_text(encoding='utf-8')) if source.is_file() else {}
    provider = model_id.split('/', 1)[0]
    provider_config = source_config.get('providers', {}).get(provider)
    for key in ('OPENCODE_CONFIG', 'OPENCODE_CONFIG_CONTENT', 'OPENCODE_CONFIG_DIR', 'OPENCODE_PERMISSION'):
        env.pop(key, None)
    # OpenCode resolves its session location from PWD before consulting the process cwd.
    env['PWD'] = str(workspace)
    env['XDG_CONFIG_HOME'] = str(workspace / 'settings')
    env['OPENCODE_DISABLE_CLAUDE_CODE'] = '1'
    config_dir = Path(env['XDG_CONFIG_HOME']) / 'opencode'
    config_dir.mkdir(parents=True)
    config = {
        'model': model_id,
        'agents': {agent: {'model': model_id} for agent in ('title', 'compaction')},
        'compaction': {'auto': False},
        'share': 'disabled',
        'mcp': {'servers': {}},
        'permissions': [{'action': '*', 'resource': '*', 'effect': 'deny'}],
    }
    if provider_config is not None:
        config['providers'] = {provider: provider_config}
    if skills:
        for skill in skills:
            config['permissions'].append({'action': 'skill', 'resource': skill, 'effect': 'allow'})
        # OpenCode authorizes files inside its session location by workspace-relative resource.
        config['permissions'].append({'action': 'read', 'resource': '.opencode/skills/**',
                                      'effect': 'allow'})
    (config_dir / 'opencode.json').write_text(json.dumps(config), encoding='utf-8')
    return env


def _stage_skills(source: Path, target: Path, skills: tuple[str, ...]) -> None:
    shutil.copytree(source / 'references', target / 'references')
    for skill in skills:
        if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', skill) or not (source / skill / 'SKILL.md').is_file():
            raise ValueError(f'Missing native OpenCode skill: {skill}')
        shutil.copytree(source / skill, target / skill)


def native_skill_calls(tool_uses: list[dict]) -> list[str]:
    loaded = []
    for part in tool_uses:
        state = part.get('state') or {}
        if part.get('tool') == 'skill' and state.get('status') == 'completed':
            arguments = state.get('input') or {}
            skill = arguments.get('id') or arguments.get('name')
            if isinstance(skill, str):
                loaded.append(skill)
    return sorted(set(loaded))


def invoke_opencode_gpt(model_id: str, prompt: str, *, files: list[Path] | None = None, timeout_sec: int = 600,
                        title: str = 'Blender production', skill_root: Path | None = None,
                        skill_ids: tuple[str, ...] = (), producer_variant: str | None = None) -> dict:
    if not is_opencode_gpt_model(model_id):
        raise ValueError('An explicit OpenCode GPT model is required')
    if skill_ids and skill_root is None:
        raise ValueError('Producer skill root is missing')
    effective_model = model_id
    if skill_ids and producer_variant:
        if '#' in model_id or not re.fullmatch(r'[A-Za-z0-9._-]+', producer_variant):
            raise ValueError('Invalid OpenCode producer variant')
        effective_model = f'{model_id}#{producer_variant}'
    started = time.monotonic()
    attached = [Path(path).resolve(strict=True) for path in files or []]
    with tempfile.TemporaryDirectory(prefix='blender_opencode_gpt_') as directory:
        workspace = Path(directory)
        if skill_ids:
            _stage_skills(skill_root, workspace / '.opencode' / 'skills', skill_ids)
            prompt = ('First call the native skill tool for each of these workflow IDs: ' + ', '.join(skill_ids)
                      + '. Use their complete procedures and the relevant staged reference files. '
                      'The skills and their reference files are the only tools needed in this session. '
                      'The Blender MCP harness executes the resulting producer script.\n\n' + prompt)
        env = _session_environment(workspace, model_id, skill_ids)
        cmd = ['opencode', 'run', '--standalone', '--archived', '--format', 'json', '-m', effective_model, '--title', title]
        for index, path in enumerate(attached, start=1):
            staged = workspace / 'images' / f'{index:02d}' / path.name
            staged.parent.mkdir(parents=True)
            shutil.copyfile(path, staged)
            cmd.extend(['--file', str(staged)])
        if attached:
            filenames = json.dumps([path.name for path in attached], ensure_ascii=False)
            prompt += '\n\nAttachment filenames in image order: ' + filenames
        try:
            result = subprocess.run([*cmd, prompt], cwd=workspace, env=env, text=True, capture_output=True,
                                    timeout=timeout_sec, check=False)
            stdout, stderr, returncode = result.stdout, result.stderr, result.returncode
        except subprocess.TimeoutExpired as exc:
            stdout = exc.stdout.decode('utf-8', 'replace') if isinstance(exc.stdout, bytes) else (exc.stdout or '')
            stderr, returncode = '', 124
    events = parse_opencode_json_events(stdout)
    tool_uses = events.pop('tool_uses')
    loaded = native_skill_calls(tool_uses)
    skill_reads = set()
    skill_directory = (workspace / '.opencode' / 'skills').resolve()
    for part in tool_uses:
        state = part.get('state') or {}
        location = (state.get('input') or {}).get('path')
        if part.get('tool') == 'read' and state.get('status') == 'completed' and isinstance(location, str):
            path = (workspace / location).resolve()
            if path.is_relative_to(skill_directory):
                skill_reads.add(path.relative_to(skill_directory).as_posix())
    errors = events['errors']
    if returncode == 124:
        errors.append(f'Timed out after {timeout_sec}s')
    elif returncode == 0 and not errors and (missing := set(skill_ids) - set(loaded)):
        errors.append('Required native skill calls missing: ' + ', '.join(sorted(missing)))
    return events | {
        'returncode': returncode, 'duration_sec': round(time.monotonic() - started, 3),
        'quota_blocked': detect_quota_error(errors), 'stderr': stderr[-1000:], 'timed_out': returncode == 124,
        'attached_files': [str(path) for path in attached], 'model_id': model_id,
        'effective_model_id': effective_model,
        'effective_prompt_sha256': sha256_text(prompt),
        'native_skills_required': list(skill_ids), 'native_skills_loaded': loaded,
        'native_skill_reads': sorted(skill_reads),
    }
