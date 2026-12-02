#!/usr/bin/env python3
"""Generate a character asset with OpenCode and Blender MCP."""
import argparse
from contextlib import nullcontext
import fcntl
from functools import partial
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from blender_orchestration.base_mesh_ops import APPROVED_FACE_GUIDE
from blender_orchestration.reference_manifest import load_reference_manifest
from blender_orchestration.sequential_benchmark import BlenderSessionResetter
from blender_orchestration.v3.agents import invoke_isolated, is_codex_model, verify_agy_models
from blender_orchestration.v3.executor import BlenderExecutor
from blender_orchestration.v3.geometry import STRATEGIES
from blender_orchestration.v3.opencode_gpt import invoke_opencode, verify_opencode_models
from blender_orchestration.v3.pipeline import STAGES, Production
from blender_orchestration.v3.provenance import (DEFAULT_GPT_MODEL_ID, DEFAULT_REVIEWER_MODEL_ID, GPT_FIRST_PROFILE, OPENCODE_PROFILE,
                                                  QWEN_PROFILE, is_agy_model, is_opencode_gpt_model,
                                                  validate_model_roles)
from blender_orchestration.v3.regional_review import REGIONS
from run_autonomous_harness import verify_registered_models


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prompt', required=True, help='Exact UTF-8 production goal')
    parser.add_argument('--run-dir', type=Path, required=True)
    parser.add_argument('--reference-manifest', type=Path, help='Approved reference images for reference-guided production')
    parser.add_argument('--design-spec', type=Path,
                        help='Frozen original character design. Images in the manifest are quality benchmarks.')
    parser.add_argument('--asset-name', default='Character')
    parser.add_argument('--geometry-strategy', choices=STRATEGIES, default='FROM_SCRATCH')
    parser.add_argument('--base-mesh-manifest', type=Path)
    parser.add_argument('--base-mesh-name', help='Exact Blender object name from the approved library')
    parser.add_argument('--animation-mode', choices=['static', 'rigged', 'animated'],
                        help='Asset motion requirements (default: static for OpenCode, animated for benchmarks)')
    parser.add_argument('--production-profile', choices=[OPENCODE_PROFILE, QWEN_PROFILE, GPT_FIRST_PROFILE], default=OPENCODE_PROFILE)
    parser.add_argument('--producer-model-id', '--model', required=True, help='OpenCode provider/model ID')
    parser.add_argument('--producer-variant', help='Provider-defined native OpenCode producer variant')
    parser.add_argument('--reviewer-model-id', '--reviewer-model', help='Optional independent OpenCode vision model')
    parser.add_argument('--blender-port', type=int, default=9878)
    parser.add_argument('--project-root', type=Path, help='OpenCode project containing the installed Blender MCP and skills')
    parser.add_argument('--max-stage-corrections', type=int, choices=range(7), default=3)
    parser.add_argument('--silhouette-repair-region', choices=REGIONS,
                        help='Restrict segmented silhouette repairs to one region for a controlled comparison')
    parser.add_argument('--anchor-proportion-repair', action='store_true',
                        help='Hold lower landmarks fixed during a BASE_MESH proportions-only silhouette repair')
    parser.add_argument('--silhouette-guide', type=Path, help='Approved reference panels and image landmarks for integrated repair')
    parser.add_argument('--silhouette-attachments', type=Path,
                        help='Join surfaces, focus, and optional movement and intersection limits for integrated repair')
    parser.add_argument('--silhouette-hypothesis', help='One structural hypothesis to test across the whole silhouette')
    parser.add_argument('--preserve-silhouette-mesh', action='append', default=[], metavar='NAME',
                        help='Preserve a named mesh during integrated repair. Repeat for each fitted layer.')
    parser.add_argument('--stage-timeout', type=int, default=240)
    parser.add_argument('--samples', type=int, choices=range(1, 33), default=8, metavar='1..32')
    default_dev = os.environ.get('BLENDER_RENDER_DEVICE', 'GPU').strip().upper()
    if default_dev not in {'GPU', 'AUTO', 'CPU'}:
        default_dev = 'GPU'
    parser.add_argument('--render-device', choices=['GPU', 'AUTO', 'CPU'], default=default_dev,
                        help='Cycles render device policy (default: %(default)s)')
    source = parser.add_mutually_exclusive_group()
    source.add_argument('--resume-checkpoint', type=Path)
    parser.add_argument('--extend-failed-stage', choices=STAGES[1:-1],
                        help='Allow one further correction from a verified failed GPT-first stage')
    parser.add_argument('--stage-repair-analysis', type=Path,
                        help='Measured findings for the next native GPT recovery correction')
    parser.add_argument('--stage-repair-checkpoint',
                        help='Use a different independently reviewed checkpoint for the measured correction')
    parser.add_argument('--face-repair-mesh', action='append', default=[], metavar='NAME',
                        help='Limit a measured face repair to a named face or hair mesh')
    parser.add_argument('--use-approved-face-guide', action='store_true',
                        help='Expose the pinned generic anatomical head in a scoped native GPT face repair')
    source.add_argument('--silhouette-seed-run', type=Path,
                        help='Start a fresh review round from the best failed silhouette of a completed matching run')
    parser.add_argument('--silhouette-diagnostic-checkpoint', metavar='ID',
                        help='Use this archived diagnostic proposal from --silhouette-seed-run for the next correction')
    parser.add_argument('--allow-reviewer-change', action='store_true',
                        help='Allow --silhouette-seed-run from a run with a different reviewer model ID (preserves producer, goal, references, and geometry checks)')
    parser.add_argument('--interrupted-silhouette-seed', action='store_true',
                        help='Use a verified failed review from a deliberately interrupted GPT-first run')
    parser.add_argument('--allow-gpt-producer-change', action='store_true',
                        help='Track an explicit GPT producer change on a failed GPT diagnostic seed')
    args = parser.parse_args(argv)
    installed_root = ROOT.parent.parent if ROOT.name == 'orchestration' and ROOT.parent.name == '.opencode' else ROOT
    project = (args.project_root or installed_root).resolve()
    if args.silhouette_diagnostic_checkpoint and not args.silhouette_seed_run:
        parser.error('--silhouette-diagnostic-checkpoint requires --silhouette-seed-run')
    if not re.fullmatch(r'[A-Za-z0-9_-]+', args.asset_name) or not 1024 <= args.blender_port <= 65535:
        parser.error('Invalid asset name or Blender port')
    if not 10 <= args.stage_timeout <= 900:
        parser.error('Stage timeout must be 10–900 seconds')
    for required in ('config.json', 'mcp_wrapper.py'):
        if not (project / '.opencode' / 'mcp' / 'blender' / required).is_file():
            parser.error(f'Blender MCP is missing from {project}. Install it with scripts/install.sh --with-production.')
    try:
        import PIL.Image
    except ImportError:
        parser.error('Pillow must be installed for Blender render and reference validation')
    gpt_first = args.production_profile == GPT_FIRST_PROFILE
    opencode = args.production_profile == OPENCODE_PROFILE
    animation_mode = args.animation_mode or ('static' if opencode else 'animated')
    if args.extend_failed_stage and not ((gpt_first or (opencode and args.reviewer_model_id)) and args.resume_checkpoint):
        parser.error('--extend-failed-stage requires a reviewer and --resume-checkpoint')
    if args.interrupted_silhouette_seed and not (gpt_first and args.silhouette_seed_run):
        parser.error('--interrupted-silhouette-seed requires --production-profile gpt-first and --silhouette-seed-run')
    if args.allow_gpt_producer_change and not (gpt_first and args.silhouette_seed_run):
        parser.error('--allow-gpt-producer-change requires --production-profile gpt-first and --silhouette-seed-run')
    if (gpt_first or opencode) and args.max_stage_corrections > 3:
        parser.error('This production profile supports at most three visual correction rounds per stage')
    producer = args.producer_model_id
    legacy_native = gpt_first and is_opencode_gpt_model(producer)
    native = opencode or legacy_native
    reviewer = args.reviewer_model_id
    if not opencode:
        reviewer = reviewer or (producer if legacy_native else DEFAULT_GPT_MODEL_ID if gpt_first else
                                os.environ.get('BLENDER_V3_REVIEWER_MODEL_ID', DEFAULT_REVIEWER_MODEL_ID))
        if legacy_native != bool(args.design_spec):
            parser.error('--design-spec requires native OpenCode in the legacy GPT-first profile')
        if not args.reference_manifest:
            parser.error('The benchmark profiles require --reference-manifest')
    if args.producer_variant and (not native or '#' in producer):
        parser.error('--producer-variant requires a native OpenCode model with no preset in its ID')
    if native and args.silhouette_seed_run:
        parser.error('Native OpenCode production starts from a fresh scene or a verified checkpoint in the same run')
    if args.stage_repair_analysis and not (native and args.extend_failed_stage):
        parser.error('--stage-repair-analysis requires a native OpenCode stage extension')
    if args.stage_repair_checkpoint and not args.stage_repair_analysis:
        parser.error('--stage-repair-checkpoint requires measured stage repair analysis')
    if args.use_approved_face_guide and not (native and args.extend_failed_stage == 'face'
            and args.stage_repair_analysis and args.geometry_strategy == 'BASE_MESH'
            and 'SM_BaseBody' in args.face_repair_mesh):
        parser.error('--use-approved-face-guide requires a scoped native GPT BASE_MESH face repair')
    benchmark_spec = args.design_spec.read_text(encoding='utf-8') if args.design_spec else ''
    if args.design_spec and not benchmark_spec.strip():
        parser.error('--design-spec must contain a written asset design')
    repair_analysis = args.stage_repair_analysis.read_text(encoding='utf-8') if args.stage_repair_analysis else ''
    try:
        roles = validate_model_roles(producer, reviewer, profile=args.production_profile)
        if native:
            verify_opencode_models(tuple(dict.fromkeys(model for model in (producer, reviewer) if model)), project)
        else:
            all_models = {producer, reviewer}
            agy_models = {m for m in all_models if is_agy_model(m)}
            codex_models = {m for m in all_models if is_codex_model(m)}
            if codex_models and not shutil.which('codex'):
                raise ValueError('Codex CLI is required for the selected GPT roles')
            verify_agy_models(agy_models)
            oc_models = all_models - agy_models - codex_models
            if oc_models:
                verify_registered_models(oc_models)
    except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as exc:
        parser.exit(2, f'Model preflight failed: {exc}\n')
    run = args.run_dir.resolve()
    runtime = run.with_name(run.name + '_mcp_runtime')
    run.parent.mkdir(parents=True, exist_ok=True)
    port_lock = Path(tempfile.gettempdir()) / f'blender_harness_v3_port_{args.blender_port}.lock'
    with run.with_name(run.name + '.lock').open('a') as lock, port_lock.open('a') as plock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        fcntl.flock(plock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', args.blender_port))
        manifest = load_reference_manifest(args.reference_manifest) if args.reference_manifest else None
        render_device = args.render_device.upper()
        sw_viewport = 'true' if render_device == 'CPU' else 'false'
        os.environ.update(BLENDER_RENDER_DEVICE=render_device, BLENDER_CPU_SOFTWARE_VIEWPORT=sw_viewport)
        os.environ['BLENDER_MCP_MANAGE_EXTERNAL'] = 'false'
        invoke = (partial(invoke_opencode, producer_variant=args.producer_variant, project_root=project) if native
                  else partial(invoke_isolated, strict_codex=gpt_first))
        production = Production(run=run, root=project, goal=args.prompt, manifest=manifest, roles=roles,
                                mode=animation_mode, invoke=invoke,
                                budget=args.max_stage_corrections,
                                timeout=args.stage_timeout, samples=args.samples, resume=args.resume_checkpoint,
                                asset=args.asset_name, port=args.blender_port, geometry_strategy=args.geometry_strategy,
                                base_mesh_manifest=args.base_mesh_manifest, base_mesh_name=args.base_mesh_name,
                                silhouette_repair_region=args.silhouette_repair_region,
                                anchor_proportion_repair=args.anchor_proportion_repair,
                                silhouette_guide=args.silhouette_guide, silhouette_hypothesis=args.silhouette_hypothesis,
                                preserve_silhouette_meshes=args.preserve_silhouette_mesh,
                                silhouette_attachments=args.silhouette_attachments,
                                extend_stage=args.extend_failed_stage, benchmark_spec=benchmark_spec,
                                repair_analysis=repair_analysis, repair_checkpoint=args.stage_repair_checkpoint,
                                face_repair_meshes=args.face_repair_mesh)
        if args.silhouette_seed_run:
            seed = args.silhouette_seed_run.resolve()
            with (seed.with_name(seed.name + '.lock').open() if args.interrupted_silhouette_seed else nullcontext()) as seed_lock:
                if seed_lock:
                    fcntl.flock(seed_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                production.import_silhouette_seed(
                    seed, allow_reviewer_change=args.allow_reviewer_change,
                    diagnostic_checkpoint=args.silhouette_diagnostic_checkpoint,
                    interrupted=args.interrupted_silhouette_seed,
                    allow_gpt_producer_change=args.allow_gpt_producer_change,
                )
        resetter = BlenderSessionResetter(project_root=project, runtime_dir=runtime, blender_port=args.blender_port)
        face_guide = (production.base_source | {'object_name': APPROVED_FACE_GUIDE}
                      if args.use_approved_face_guide else None)
        ex = BlenderExecutor(project_root=project, package_root=ROOT, scene_name='SCENE_' + args.asset_name, run_dir=run,
                             reference_mode='REFERENCE_GUIDED' if manifest else 'TEXT_ONLY',
                             mcp_env={'BLENDER_HOST': '127.0.0.1', 'BLENDER_PORT': str(args.blender_port),
                                      'BLENDER_MCP_RUNTIME_DIR': str(runtime), 'BLENDER_MCP_AUTO_RESTORE': 'false',
                                      'BLENDER_MCP_IDLE_TIMEOUT': '900',
                                      'BLENDER_RENDER_DEVICE': render_device,
                                      'BLENDER_CPU_SOFTWARE_VIEWPORT': sw_viewport}, ledger=production.provenance,
                             checkpoints=production.manager, rpc_timeout_sec=300, approved_face_guide=face_guide)
        try:
            return production.execute(ex)
        finally:
            if runtime.exists():
                resetter.reset_for_next_model(start_fresh_blender=False, preserve_backups=True)


if __name__ == '__main__':
    raise SystemExit(main())
