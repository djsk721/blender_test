#!/usr/bin/env python3
"""Run independent silhouette reviews of archived V3 candidates without resuming production."""

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from blender_orchestration.reference_manifest import load_reference_manifest
from blender_orchestration.v3.agents import invoke_isolated
from blender_orchestration.v3.checkpoints import (
    CheckpointManager, sha256_file, validate_state_against_registry, write_json_atomic,
)
from blender_orchestration.v3.provenance import validate_model_roles
from blender_orchestration.v3.reviewer import IndependentReviewer, STAGE_THRESHOLDS, verify_render_evidence


SILHOUETTE_VIEWS = ['front', 'three_quarter', 'side', 'rear']


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def archived_candidate(run, checkpoint_id, reviewer_id):
    state_path = run / 'production_state.json'
    registry_path = run / 'checkpoints' / 'registry.json'
    state = read_json(state_path)
    if not registry_path.is_file():
        raise ValueError(f'{run.name}: missing archived checkpoint registry')
    registry = CheckpointManager(run)
    if problems := validate_state_against_registry(state, registry):
        raise ValueError(f'{run.name}: ' + '; '.join(problems))
    if state['best_reviewed'] != registry.best_reviewed:
        raise ValueError(f'{run.name}: state and registry disagree on best reviewed checkpoints')
    entry = registry.verify(checkpoint_id)
    identity = state['identity']
    geometry = {key: identity[key] for key in ('geometry_strategy', 'base_mesh') if key in identity}
    if (entry.stage != 'silhouette' or not entry.label.startswith('candidate_')
            or entry.extra != geometry or Path(entry.path).resolve().parent != run / 'checkpoints'):
        raise ValueError(f'{checkpoint_id}: invalid silhouette candidate identity')
    validate_model_roles(identity['models']['producer'], reviewer_id)
    goal_path = run / 'goal.txt'
    plan_path = run / 'handoffs' / 'plan.json'
    if sha256_file(goal_path) != identity['goal_sha256'] or sha256_file(plan_path) != state['plan_sha256']:
        raise ValueError(f'{run.name}: goal or plan digest mismatch')

    manifest_path = run / 'references' / 'reference_manifest.json'
    manifest = load_reference_manifest(manifest_path)
    delivery_path = run / 'references' / 'delivery.json'
    copies = read_json(delivery_path)
    if manifest.asset != identity['references']['asset']:
        raise ValueError(f'{run.name}: reference asset mismatch')
    for record, reference, copy in zip(identity['references']['references'], manifest.entries, copies, strict=True):
        if ({k: v for k, v in record.items() if k != 'path'}
                != {k: v for k, v in reference.to_dict().items() if k != 'path'}
                or sha256_file(Path(record['path'])) != reference.sha256
                or copy['source_sha256'] != reference.sha256 or Path(copy['source']).resolve() != reference.path.resolve()
                or copy['role'] != reference.role or copy['purpose'] != reference.purpose
                or sha256_file(Path(copy['review_copy'])) != copy['copy_sha256']):
            raise ValueError(f'{run.name}: reference identity or delivery digest mismatch')

    pending = state.get('pending_review') or {}
    is_pending = pending.get('checkpoint') == checkpoint_id
    candidate_dir = run / 'candidates' / 'silhouette' / entry.label.removeprefix('candidate_')
    if not is_pending and not entry.review_path:
        raise ValueError(f'{checkpoint_id}: no pending or completed archived review')
    prior_path = candidate_dir / 'review.json' if is_pending else Path(entry.review_path)
    prior = read_json(prior_path)
    if prior['phase'] != 'silhouette' or prior['reviewer_model_id'] != identity['models']['reviewer']:
        raise ValueError(f'{checkpoint_id}: prior review identity mismatch')
    if is_pending:
        if (pending['stage'] != 'silhouette' or f"{pending['index']:02d}" != candidate_dir.name
                or entry.review_path is not None or prior['verdict'] != 'NOT_VERIFIED'):
            raise ValueError(f'{checkpoint_id}: inconsistent pending review')
        renders = pending['renders']
    else:
        if (prior_path.resolve().parent != candidate_dir or entry.kind != 'reviewed'
                or entry.score != prior['score'] or entry.critical_defects != prior['critical_defects']):
            raise ValueError(f'{checkpoint_id}: archived review differs from checkpoint registry')
        # The historical result binds each raw PNG digest but omits the runtime framing metadata.
        renders = [render | {'resolution': [480, 600]} for render in prior['renders']]
    if [r['view'] for r in renders] != SILHOUETTE_VIEWS:
        raise ValueError(f'{checkpoint_id}: expected exactly four ordered silhouette views')
    for render, recorded in zip(renders, prior['renders'], strict=True):
        if (Path(render['path']).resolve().parent != candidate_dir / 'renders'
                or any(render[k] != recorded[k] for k in ('view', 'path', 'sha256'))
                or render['resolution'] != [480, 600] or render.get('mode', 'clay') != 'clay'):
            raise ValueError(f'{checkpoint_id}: archived silhouette render metadata mismatch')
    verify_render_evidence(renders, full_body=is_pending)
    for attachment in prior['evidence']:
        if sha256_file(Path(attachment['path'])) != attachment['sha256']:
            raise ValueError(f'{checkpoint_id}: prior evidence digest mismatch')

    input_paths = (state_path, registry_path, prior_path, manifest_path, delivery_path, run / 'provenance.jsonl')
    source = {
        'run': str(run), 'checkpoint': entry.to_dict(), 'old_reviewer_model_id': identity['models']['reviewer'],
        'producer_model_id': identity['models']['producer'], 'pending_in_source': is_pending,
        'archived_render_framing_available': is_pending, 'renders': renders, 'references': copies,
        'goal_sha256': identity['goal_sha256'], 'plan_sha256': state['plan_sha256'], 'geometry': geometry,
        'source_digests': {str(path): sha256_file(path) for path in input_paths},
    }
    return source, goal_path.read_text(encoding='utf-8'), read_json(plan_path), set(state['producer_sessions'])


def review_archives(candidates, output_dir, model_id, *, timeout):
    sources = [archived_candidate(run, checkpoint, model_id) for run, checkpoint in candidates]
    baseline = sources[0][0]
    for source, *_ in sources[1:]:
        if (any(source[k] != baseline[k] for k in ('producer_model_id', 'goal_sha256', 'plan_sha256', 'geometry'))
                or [(c['role'], c['copy_sha256']) for c in source['references']]
                != [(c['role'], c['copy_sha256']) for c in baseline['references']]):
            raise ValueError(f"Incomparable production inputs: {source['run']}")

    output_dir.mkdir(parents=True, exist_ok=False)
    comparison = {
        'scope': 'diagnostic cold review', 'phase': 'silhouette', 'reviewer_model_id': model_id,
        'threshold': STAGE_THRESHOLDS['silhouette'], 'production_state_modified': False,
        'sources': [source for source, *_ in sources], 'results': [],
    }
    summary_path = output_dir / 'comparison.json'
    write_json_atomic(summary_path, comparison)
    excluded_sessions = set().union(*(sessions for _, _, _, sessions in sources))

    for index, (source, goal, plan, _) in enumerate(sources, 1):
        directory = output_dir / f'{index:02d}'

        def invoke(model, prompt, **kwargs):
            write_json_atomic(directory / 'request.json', {'model_id': model, 'prompt': prompt, **kwargs})
            raw = invoke_isolated(model, prompt, **kwargs)
            write_json_atomic(directory / 'response.json', raw)
            return raw

        result = IndependentReviewer(model_id, invoke, timeout_sec=timeout).review(
            phase='silhouette', renders=source['renders'], reference_copies=source['references'],
            goal_excerpt=goal, plan_excerpt=json.dumps(plan), out_dir=directory,
            producer_session_ids=excluded_sessions, base_mesh=bool(source['geometry'].get('base_mesh')),
        )
        write_json_atomic(directory / 'review.json', result)
        scored = result['verdict'] != 'NOT_VERIFIED'
        comparison['results'].append({
            'run': source['run'], 'checkpoint': source['checkpoint']['checkpoint_id'],
            'review': str(directory / 'review.json'), 'verdict': result['verdict'],
            'score': result['score'] if scored else None, 'critical_defects': result.get('critical_defects'),
            'reason': result.get('reason'),
        })
        write_json_atomic(summary_path, comparison)
        print(json.dumps(comparison['results'][-1]), flush=True)
        if not scored:
            return 1
        excluded_sessions.add(result['reviewer_session_id'])
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--candidate', action='append', nargs=2, metavar=('RUN', 'CHECKPOINT'), required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--reviewer-model-id', required=True)
    parser.add_argument('--timeout', type=int, default=240)
    args = parser.parse_args()
    candidates = [(Path(path).resolve(), checkpoint) for path, checkpoint in args.candidate]
    out = args.output_dir.resolve()
    if any(out.is_relative_to(run) for run, _ in candidates):
        parser.error('Review output must be outside the archived candidate runs')
    if not 10 <= args.timeout <= 900:
        parser.error('Review timeout must be between 10 and 900 seconds')
    return review_archives(candidates, out, args.reviewer_model_id, timeout=args.timeout)


if __name__ == '__main__':
    raise SystemExit(main())
