import json
from pathlib import Path
import subprocess

import pytest

from blender_orchestration.v3.checkpoints import CheckpointManager
from blender_orchestration.v3.correction import CorrectionController
from blender_orchestration.v3.opencode_gpt import REQUIRED_SKILLS, invoke_opencode_gpt
from blender_orchestration.v3.provenance import GPT_FIRST_PROFILE, RoleViolationError, validate_model_roles
from blender_orchestration.v3.reviewer import aggregate_blind_reviews, build_review_prompt


ROOT = Path(__file__).resolve().parents[2]
MODEL = 'openai/gpt-6.2-astra'


def test_open_code_requires_the_same_gpt_for_both_roles():
    assert validate_model_roles(MODEL, MODEL, profile=GPT_FIRST_PROFILE).reviewer == MODEL
    for other in ('openai/gpt-6.2-sol', 'strata/qwen', 'codex/gpt-6.2-astra'):
        with pytest.raises(RoleViolationError, match='same registered GPT model'):
            validate_model_roles(MODEL, other, profile=GPT_FIRST_PROFILE)


def test_native_skill_dispatch_and_reviewer_permissions(monkeypatch, tmp_path):
    caller_config = tmp_path / 'caller' / 'opencode'
    caller_config.mkdir(parents=True)
    (caller_config / 'opencode.json').write_text(json.dumps({
        'providers': {'openai': {'models': {}}, 'strata': {'models': {}}},
        'mcp': {'servers': {'custom': {}}}, 'instructions': ['producer.py'],
    }))
    monkeypatch.setenv('XDG_CONFIG_HOME', str(caller_config.parent))
    image = tmp_path / 'sensitive-run-directory' / 'front.png'
    image.parent.mkdir()
    image.write_bytes(b'attachment test token')
    sessions = []

    def run(command, *, cwd, env, **kwargs):
        config = json.loads((Path(env['XDG_CONFIG_HOME']) / 'opencode' / 'opencode.json').read_text())
        assert Path(env['PWD']) == cwd
        assert command[command.index('-m') + 1] == (MODEL if sessions else f'{MODEL}#high')
        assert set(config['providers']) == {'openai'}
        assert config['mcp']['servers'] == {} and 'instructions' not in config
        assert config['permissions'][0] == {'action': '*', 'resource': '*', 'effect': 'deny'}
        assert config['agents']['title']['model'] == MODEL
        assert str(image.parent) not in ' '.join(command)
        attachment = Path(command[command.index('--file') + 1])
        assert attachment.is_absolute() and attachment.is_relative_to(cwd)
        assert attachment.read_bytes() == image.read_bytes()
        assert command[-1].endswith('Attachment filenames in image order: ["front.png"]')
        sessions.append(cwd)
        events = [{'sessionID': f'session-{len(sessions)}', 'type': 'text', 'part': {'text': 'response'}}]
        if len(sessions) == 1:
            assert (cwd / '.opencode/skills/blender-director/SKILL.md').is_file()
            assert (cwd / '.opencode/skills/references/mcp-integration.md').is_file()
            assert any(rule['action'] == 'skill' for rule in config['permissions'])
            assert [rule for rule in config['permissions'] if rule['action'] == 'read'] == [
                {'action': 'read', 'resource': '.opencode/skills/**', 'effect': 'allow'},
            ]
            events.append({'type': 'tool_use', 'part': {'tool': 'skill', 'state': {
                'status': 'completed', 'input': {'id': 'blender-director'},
            }}})
            events.append({'type': 'tool_use', 'part': {'tool': 'read', 'state': {
                'status': 'completed', 'input': {'path': str(cwd / '.opencode/skills/references/mcp-integration.md')},
            }}})
        else:
            assert not (cwd / '.opencode').exists()
            assert len(config['permissions']) == 1
        return subprocess.CompletedProcess(command, 0, '\n'.join(map(json.dumps, events)), '')

    monkeypatch.setattr('blender_orchestration.v3.opencode_gpt.subprocess.run', run)
    producer = invoke_opencode_gpt(MODEL, 'design prompt', files=[image], skill_root=ROOT / '.opencode' / 'skills',
                                  skill_ids=('blender-director',), producer_variant='high')
    reviewer = invoke_opencode_gpt(MODEL, 'independent result', files=[image], producer_variant='high')
    assert len(REQUIRED_SKILLS) == 18
    assert producer['native_skills_loaded'] == ['blender-director'] and not producer['errors']
    assert producer['native_skill_reads'] == ['references/mcp-integration.md']
    assert not reviewer['native_skill_reads']
    assert reviewer['native_skills_loaded'] == [] and reviewer['attached_files'] == [str(image)]
    assert producer['model_id'] == reviewer['model_id'] == MODEL
    assert producer['effective_model_id'] == f'{MODEL}#high' and reviewer['effective_model_id'] == MODEL
    assert producer['session_id'] != reviewer['session_id'] and sessions[0] != sessions[1]


def test_benchmark_review_uses_only_original_spec_and_blind_candidate_id():
    prompt = build_review_prompt(phase='final', goal_excerpt='', plan_excerpt='', render_names=['front'],
                                 reference_lines=['benchmark.png'], prior_summary=None,
                                 benchmark_spec='original weather coat design', candidate_id='12ab34')
    assert '12ab34' in prompt and 'original weather coat design' in prompt
    assert 'execution quality only' in prompt and 'Prior' not in prompt


def test_consensus_rejects_incomplete_or_duplicate_evidence_and_reports_disagreement():
    evidence = [{'path': 'front.png', 'sha256': '1' * 64}]
    reviews = [dict(reviewer_session_id=f'session-{i}', reviewer_model_id=MODEL, evidence=evidence, score=score,
                    verdict=verdict, defects=[], summary='Inspect front')
               for i, (score, verdict) in enumerate([(88, 'PASS'), (79, 'FAIL'), (90, 'PASS')])]
    result = aggregate_blind_reviews(reviews, '12ab34')
    assert result['passed'] and result['score'] == 88
    assert result['score_spread'] == 11 and result['verdict_disagreement']
    assert aggregate_blind_reviews(reviews[:2], '12ab34')['verdict'] == 'NOT_VERIFIED'
    assert aggregate_blind_reviews([reviews[0], reviews[0], reviews[1]], '12ab34')['verdict'] == 'NOT_VERIFIED'
    reviews[1]['defects'] = [{'defect_id': 'D1', 'severity': 'MAJOR'}]
    assert aggregate_blind_reviews(reviews, '12ab34')['verdict'] == 'FAIL'


def test_native_correction_keeps_each_distinct_blocking_region_in_scope():
    regions = ['proportions', 'head', 'proportions', 'head', 'torso']
    defects = [dict(region=region, severity='MAJOR', defect_id=f'D{i}') for i, region in enumerate(regions)]
    controller = CorrectionController('silhouette', max_regions_per_order=3, distinct_regions=True)
    controller.observe_review(score=73, passed=False, defects=defects, accepted=True)
    decision = controller.decide(passed=False, defects=defects)
    assert decision.action == 'CORRECT'
    assert decision.regions == ['proportions', 'head', 'torso']
    assert len(decision.defects) == 3


def test_native_promotion_keeps_equal_score_when_a_blocking_region_clears(tmp_path):
    manager = CheckpointManager(tmp_path)

    def reviewed(label, regions):
        checkpoint = manager.new_path('silhouette', label)
        checkpoint.write_bytes(b'BLENDER' + bytes(4096))
        entry = manager.register(checkpoint, stage='silhouette', label=label)
        report = tmp_path / f'{label}.json'
        report.write_text(json.dumps({'defects': [dict(region=region, severity='MAJOR') for region in regions]}))
        manager.attach_review(entry.checkpoint_id, score=73, critical_defects=0, review_path=str(report))
        return entry.checkpoint_id

    baseline = reviewed('baseline', ['proportions', 'head', 'torso'])
    improved = reviewed('improved', ['head', 'torso'])
    replacement = reviewed('replacement', ['torso', 'arms'])
    assert manager.consider_promotion('silhouette', baseline)['promoted']
    assert manager.consider_promotion('silhouette', improved, prefer_fewer_major_regions=True)['promoted']
    assert not manager.consider_promotion('silhouette', replacement, prefer_fewer_major_regions=True)['promoted']
