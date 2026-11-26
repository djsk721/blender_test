import hashlib
import json
from dataclasses import replace
from unittest.mock import Mock

import pytest
from PIL import Image, ImageDraw

from blender_orchestration.base_mesh_ops import validate_stylization_controls
from blender_orchestration.blender_toolkit import sample_meter_profile
from blender_orchestration.v3.blender_checks import check_head_height, check_world_boxes
from blender_orchestration.reference_manifest import build_manifest_with_primary
from blender_orchestration.v3.pipeline import Blocked, Production, production_height
from blender_orchestration.v3.provenance import DEFAULT_REVIEWER_MODEL_ID, REQUIRED_PRODUCER_MODEL_ID, ModelRoles
from blender_orchestration.v3.status import StageStatus
from blender_orchestration.v3.reviewer import build_review_prompt, parse_review, verify_render_evidence
from blender_orchestration.v3.regional_review import region_sheet, regional_verdict
from blender_orchestration.v3.script_validator import validate_blender_script
from blender_orchestration.v3.work_orders import silhouette_step_order


def test_baseline_failures_are_technical_not_visual():
    boxes = {'SM_Body': ([-.35, -.15, 0], [.35, .15, 1.7])}
    assert check_world_boxes(boxes, height=1.7)['ok']
    for part in [([-.1, -.1, 4.4068], [.1, .12, 5.1938]),
                 ([-160.7629, -18.5471, -17.5245], [10.3036, 18.5551, 19.5645]),
                 ([-.1, -.1, 1.85], [.1, .1, 1.89]), ([float('nan'), 0, 0], [1, 1, 1])]:
        assert not check_world_boxes(boxes | {'bad': part}, height=1.7)['ok']


def test_descending_limb_samples_never_extrapolate():
    rows = [(1.2, .24, -.02, .07), (.8, .31, 0., .04)]
    assert sample_meter_profile(rows, 1.) == pytest.approx((.275, -.01, .055))
    assert sample_meter_profile(rows, -.5) == rows[1][1:]
    with pytest.raises(ValueError, match='distinct'):
        sample_meter_profile([rows[0], rows[0]], 1.)


def test_head_guard_rejects_round_one_full_height_head():
    assert check_head_height({'found': True, 'source': 'SM_Head', 'height': 1.6419}, 1.7)
    assert check_head_height({'found': True, 'source': 'top_slice', 'height': .23}, 1.7)
    assert not check_head_height({'found': True, 'source': 'SM_BaseBody/ANAT_Head', 'height': .29}, 1.7)


def test_silhouette_prompt_does_not_penalize_out_of_scope_categories():
    prompt = build_review_prompt(phase='silhouette', goal_excerpt='goal', plan_excerpt='plan',
                                 render_names=['views'], reference_lines=['ref'], prior_summary=None)
    assert 'not the sum of category_scores' in prompt
    for score, expected in [(74, False), (75, True)]:
        text = '{"stage_score_100": %s, "passed": true, "observations_by_view": {"front": ["seen"]}}' % score
        assert parse_review(text, phase='silhouette', render_views=['front'])['passed'] is expected


def test_seed_fork_preserves_failure_and_rejects_tamper(tmp_path):
    ref = tmp_path / 'ref.png'
    Image.new('RGB', (16, 16)).save(ref)
    options = dict(root=tmp_path, goal='goal', mode='animated', budget=3, timeout=30, samples=8, invoke=Mock(),
                   roles=ModelRoles(REQUIRED_PRODUCER_MODEL_ID, DEFAULT_REVIEWER_MODEL_ID),
                   manifest=build_manifest_with_primary(tmp_path, ref.name))
    source = Production(run=tmp_path / 'source', port=19892, **options)
    source.plan_path.parent.mkdir()
    source.plan_path.write_text('{"target_proportions": {"height_m": 1.7}}')
    source.ledger.start('plan')
    source.ledger.record_execution('plan', str(source.plan_path))
    source.ledger.finish('plan', StageStatus.PASS)
    source.ledger.start('silhouette')
    source.ledger.finish('silhouette', StageStatus.FAIL)
    blend = source.manager.new_path('silhouette', 'failed')
    blend.write_bytes(b'BLENDER' + b'x' * 4096)
    entry = source.manager.register(blend, stage='silhouette', label='failed', extra=source.geometry)
    source.manager.attach_review(entry.checkpoint_id, score=62, critical_defects=0, review_path=None)
    source.manager.consider_promotion('silhouette', entry.checkpoint_id)
    source.persist()
    (source.run / 'iteration_report.json').write_text(json.dumps({'status': 'BLOCKED', 'export_approved': False}))
    target = Production(run=tmp_path / 'target', port=19893, **options)
    target.import_silhouette_seed(source.run)
    local = target.manager.verify(target.seed_checkpoint)
    assert local.sha256 == entry.sha256 and local.path != entry.path
    assert target.approved is None and not target.manager.best_reviewed and local.score is None
    assert target.ledger.status('silhouette') == StageStatus.NOT_STARTED
    mismatched = Production(run=tmp_path / 'other', port=19894, **(options | {'roles': replace(options['roles'], reviewer='other/no')}))
    with pytest.raises(ValueError, match='identity mismatch'):
        mismatched.import_silhouette_seed(source.run)
    source.plan_path.write_text('{}')
    with pytest.raises(ValueError, match='plan hash mismatch'):
        target.import_silhouette_seed(source.run)


def test_toolkit_arguments_and_scope_checked():
    assert validate_blender_script('bt.make_pbr_material("MAT", base_color="#aaaaaa")').ok
    assert not validate_blender_script('bt.make_pbr_material("MAT", color="#aaaaaa")').ok
    assert not validate_blender_script('bmo.no_such_helper()').ok
    validate_stylization_controls({'head_scale': -.1})
    with pytest.raises(ValueError, match='Unknown'):
        validate_stylization_controls({'head': -.1})
    with pytest.raises(ValueError, match='finite signed delta'):
        validate_stylization_controls({'head_scale': float('nan')})
    text = silhouette_step_order('hair', 'goal', {}, 'measurements', ['ref'], base_mesh=False)
    assert 'bt.build_sculpted_hair_sheet(' in text and 'bmo.' not in text and 'bt.create_fitted_boots' not in text
    assert 'measurements' in text
    assert production_height({'target_proportions': {'height_m': 1.7}}) == 1.7
    with pytest.raises(Blocked):
        production_height({'target_proportions': {'height_m': float('inf')}})


def test_render_evidence_rejects_blank_bad_framing_and_tamper(tmp_path):
    picture = tmp_path / 'figure.png'

    def packet(valid=True):
        return [dict(path=str(picture), view=v, resolution=[120, 150], framing={'valid': valid},
                     sha256=hashlib.sha256(picture.read_bytes()).hexdigest()) for v in ('front', 'three_quarter', 'side', 'rear')]

    image = Image.new('L', (120, 150), 20)
    image.save(picture)
    with pytest.raises(ValueError, match='Blank'):
        verify_render_evidence(packet(), full_body=True)
    ImageDraw.Draw(image).ellipse((36, 14, 84, 138), fill=220)
    image.save(picture)
    evidence = packet()
    verify_render_evidence(evidence, full_body=True)
    with pytest.raises(ValueError, match='framing'):
        verify_render_evidence(packet(False), full_body=True)
    picture.write_bytes(b'tampered')
    with pytest.raises(ValueError, match='hash mismatch'):
        verify_render_evidence(evidence, full_body=True)


def test_regional_evidence_and_review_are_not_stage_approval(tmp_path):
    renders = []
    for view in ('front', 'three_quarter', 'side', 'rear'):
        path = tmp_path / f'{view}.png'
        image = Image.new('L', (120, 150), 20)
        ImageDraw.Draw(image).ellipse((36, 14, 84, 138), fill=220)
        image.save(path)
        renders.append(dict(view=view, path=str(path), resolution=[120, 150],
                            framing={'valid': True, 'rect': [.2, .08, .8, .94]},
                            sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
    path = region_sheet(renders, 'boots', tmp_path / 'crop.png')
    with Image.open(path) as image:
        assert image.size == (1440, 460)
    assert regional_verdict('{"verdict":"IMPROVED"}')['verdict'] == 'NOT_VERIFIED'
    response = '{"verdict":"IMPROVED","observed":"joined shaft in side view","reference_match":"costume cuff"}'
    assert regional_verdict(response)['verdict'] == 'IMPROVED'
    assert regional_verdict('{"verdict":"REGRESSED","observed":{"rear":"lost width"},"reference_match":"turnaround"}')['observed'] == 'rear: lost width'
    assert regional_verdict('{"verdict":"REGRESSED","observed":["lost width"],"reference_match":"turnaround"}')['observed'] == 'lost width'
    assert regional_verdict(response + '\n```python\npass\n```')['verdict'] == 'NOT_VERIFIED'
    assert not parse_review(response, phase='silhouette', render_views=['side'])['passed']
