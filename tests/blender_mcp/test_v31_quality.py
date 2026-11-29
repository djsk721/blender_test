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
from blender_orchestration.v3.pipeline import Blocked, Production, production_height, regional_inventory
from blender_orchestration.v3.provenance import DEFAULT_REVIEWER_MODEL_ID, REQUIRED_PRODUCER_MODEL_ID, ModelRoles
from blender_orchestration.v3.status import StageStatus
from blender_orchestration.v3.reviewer import build_review_prompt, parse_review, verify_render_evidence
from blender_orchestration.v3.regional_review import REGIONS, region_sheet, regional_verdict
from blender_orchestration.v3.script_validator import validate_blender_script
from blender_orchestration.v3.work_orders import EXECUTION_CONTRACT, silhouette_step_order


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
    diagnostic_blend = source.manager.new_path('silhouette', 'archived')
    diagnostic_blend.write_bytes(b'BLENDER' + b'd' * 4096)
    diagnostic = source.manager.register(diagnostic_blend, stage='silhouette', label='archived',
                                         kind='diagnostic', extra=source.geometry)
    diagnostic_target = Production(run=tmp_path / 'diagnostic_target', port=19897, **options)
    with pytest.raises(ValueError, match='archived diagnostic'):
        diagnostic_target.import_silhouette_seed(source.run, diagnostic_checkpoint=entry.checkpoint_id)
    diagnostic_target.import_silhouette_seed(source.run, diagnostic_checkpoint=diagnostic.checkpoint_id)
    copied = diagnostic_target.manager.verify(diagnostic_target.seed_checkpoint)
    assert copied.sha256 == diagnostic.sha256 and copied.kind == 'diagnostic' and copied.score is None
    assert diagnostic_target.approved is None and not diagnostic_target.manager.best_reviewed
    assert json.loads(diagnostic_target.state_path.read_text())['diagnostic_silhouette_seed']
    assert source.manager.best_reviewed_entry('silhouette').checkpoint_id == entry.checkpoint_id
    mismatched = Production(run=tmp_path / 'other', port=19894, **(options | {'roles': replace(options['roles'], reviewer='other/no')}))
    with pytest.raises(ValueError, match='identity mismatch'):
        mismatched.import_silhouette_seed(source.run)

    legacy_source = Production(
        run=tmp_path / 'legacy_source',
        port=19896,
        **(options | {'roles': replace(options['roles'], reviewer='legacy/prev-reviewer')}),
    )
    legacy_source.plan_path.parent.mkdir()
    legacy_source.plan_path.write_text('{"target_proportions": {"height_m": 1.7}}')
    legacy_source.ledger.start('plan')
    legacy_source.ledger.record_execution('plan', str(legacy_source.plan_path))
    legacy_source.ledger.finish('plan', StageStatus.PASS)
    legacy_source.ledger.start('silhouette')
    legacy_blend = legacy_source.manager.new_path('silhouette', 'best')
    legacy_blend.write_bytes(b'BLENDER' + b'z' * 4096)
    legacy_entry = legacy_source.manager.register(legacy_blend, stage='silhouette', label='best', extra=legacy_source.geometry)
    legacy_source.manager.attach_review(legacy_entry.checkpoint_id, score=66, critical_defects=0, review_path=None)
    legacy_source.manager.consider_promotion('silhouette', legacy_entry.checkpoint_id)
    pending_blend = legacy_source.manager.new_path('silhouette', 'pending')
    pending_blend.write_bytes(b'BLENDER' + b'y' * 4096)
    pending_entry = legacy_source.manager.register(pending_blend, stage='silhouette', label='pending', kind='technical', extra=legacy_source.geometry)
    legacy_source.pending = {'stage': 'silhouette', 'index': 2, 'checkpoint': pending_entry.checkpoint_id, 'renders': []}
    legacy_source.ledger.finish('silhouette', StageStatus.NOT_VERIFIED, reason='reviewer quota interrupted')
    legacy_source.persist()
    (legacy_source.run / 'iteration_report.json').write_text(json.dumps({'status': 'BLOCKED', 'export_approved': False}))
    ev_img = legacy_source.run / 'evidence_boots.png'
    Image.new('RGB', (16, 16), (80, 90, 100)).save(ev_img)
    reg_rev = legacy_source.run / 'candidates/silhouette/01/boots/regional_qa/review.json'
    reg_rev.parent.mkdir(parents=True)
    reg_rev.write_text(json.dumps({
        'verdict': 'REGRESSED',
        'observed': 'foot sole flared',
        'next_correction': 'narrow sole',
        'reviewer_model_id': 'legacy/prev-reviewer',
        'evidence': [{'path': str(ev_img), 'sha256': hashlib.sha256(ev_img.read_bytes()).hexdigest()}],
    }))
    migrated = Production(run=tmp_path / 'migrated', port=19895, **(options | {'roles': replace(options['roles'], reviewer='agy/gemini-4-neon-medium')}))
    with pytest.raises(ValueError, match='identity mismatch'):
        migrated.import_silhouette_seed(legacy_source.run)
    migrated.import_silhouette_seed(legacy_source.run, allow_reviewer_change=True)
    assert migrated.manager.verify(migrated.seed_checkpoint).sha256 == legacy_entry.sha256
    seed_meta = json.loads((migrated.run / 'silhouette_seed.json').read_text())
    assert seed_meta['previous_reviewer_model_id'] == 'legacy/prev-reviewer' and seed_meta['reviewer_changed'] is True
    handoff = json.loads((migrated.run / 'silhouette_seed_feedback.json').read_text())
    assert handoff['boots']['verdict'] == 'REGRESSED' and handoff['boots']['source_reviewer_model_id'] == 'legacy/prev-reviewer'

    source.plan_path.write_text('{}')
    with pytest.raises(ValueError, match='plan hash mismatch'):
        target.import_silhouette_seed(source.run)


def test_mesh_vertex_and_shrinkwrap_contracts():
    invalid = validate_blender_script(
        'coords = [ev.matrix_world @ Vector(v) for v in ev.data.vertices]\n'
        'm = mesh.modifiers.new("Seat", type="SHRINKWRAP")\n'
        'm.wrap_target = support\nm.factor = .35\nm.shrinkwrap_factor = .5\nm.nearest_mode = "SURFACE"'
    )
    assert not invalid.ok and len(invalid.errors) == 5
    assert 'vertex.co' in invalid.errors[0]
    assert all('vertex_group' in problem for problem in invalid.errors[1:])
    assert validate_blender_script(
        'coords = [ev.matrix_world @ v.co for v in ev.data.vertices]\n'
        'm = mesh.modifiers.new("Seat", "SHRINKWRAP")\n'
        'm.target = support\nm.wrap_method = "NEAREST_SURFACEPOINT"\nm.offset = .003\nm.vertex_group = "Root"\n'
        'def other():\n    m.factor = .5\n'
        'm = mesh.modifiers.new("Smooth", "SMOOTH")\nm.factor = .35'
    ).ok


def test_unedited_diagnostic_seed_cannot_pass_gate(tmp_path):
    ref = tmp_path / 'ref.png'
    Image.new('RGB', (16, 16)).save(ref)
    prod = Production(run=tmp_path / 'seed_attempt', root=tmp_path, goal='goal', mode='animated',
                      budget=0, timeout=30, samples=4, invoke=Mock(),
                      roles=ModelRoles(REQUIRED_PRODUCER_MODEL_ID, DEFAULT_REVIEWER_MODEL_ID),
                      manifest=build_manifest_with_primary(tmp_path, ref.name))
    prod.diagnostic_seed = True
    blend = prod.manager.new_path('silhouette', 'seed')
    blend.write_bytes(b'BLENDER' + b's' * 4096)
    entry = prod.manager.register(blend, stage='silhouette', label='seed', kind='diagnostic')
    prod.seed_checkpoint = entry.checkpoint_id
    prod.ledger.start('plan')
    prod.ledger.record_execution('plan', 'verified seed plan')
    prod.ledger.finish('plan', StageStatus.PASS)
    prod.ledger.start('silhouette')
    ex = Mock()
    ex.measure.return_value = {}
    ex.save_checkpoint.return_value = entry
    ex.render.return_value = {'render': {'renders': []}}
    prod.review_candidate = Mock(return_value={'passed': True, 'score': 80, 'defects': [], 'verdict': 'PASS'})
    prod.consider_pending_promotion = Mock(return_value={'promoted': True})
    with pytest.raises(Blocked, match='mandatory review gate'):
        prod.candidate(ex, 'silhouette', {})
    assert prod.ledger.status('silhouette') == StageStatus.FAIL and prod.approved is None
    correction = json.loads((prod.run / 'candidates/silhouette/00/correction.json').read_text())
    assert correction['diagnostic_baseline']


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


def test_repair_seeded_silhouette_keyword_routing(tmp_path):
    ref = tmp_path / 'ref.png'
    Image.new('RGB', (16, 16)).save(ref)
    prod = Production(
        run=tmp_path / 'run',
        root=tmp_path,
        goal='goal',
        mode='animated',
        budget=3,
        timeout=30,
        samples=4,
        invoke=Mock(),
        roles=ModelRoles(REQUIRED_PRODUCER_MODEL_ID, DEFAULT_REVIEWER_MODEL_ID),
        manifest=build_manifest_with_primary(tmp_path, ref.name),
    )
    seen_regions = []

    class FakeEx:
        def render(self, out_dir, prefix, **kwargs):
            out_dir.mkdir(parents=True, exist_ok=True)
            renders = []
            for v in ('front', 'three_quarter', 'side', 'rear'):
                p = out_dir / f'{v}.png'
                im = Image.new('L', (120, 150), 20)
                ImageDraw.Draw(im).ellipse((36, 14, 84, 138), fill=220)
                im.save(p)
                renders.append({'view': v, 'path': str(p), 'resolution': [120, 150], 'framing': {'valid': True, 'rect': [.2, .08, .8, .94]}})
            return {'render': {'renders': renders}}

        def measure(self):
            return {'anatomy': {}, 'audit': {'meshes': []}}

        def load_checkpoint(self, cid):
            return {'ok': True}

    def fake_edit(ex, stage, prompt, files, sub, checkpoint, step=None, protect_body=None):
        seen_regions.append((sub.name, protect_body))
        if sub.name == 'boots':
            assert 'Derive the shaft or collar height' in prompt
            assert 'knee_z + 0.015' not in prompt
        if sub.name == 'proportions' and prod.anchor_proportion_repair:
            scope, _, order = prompt.partition('\n\n')
            assert 'anchor_below_z' in scope and 'target_height_m' in scope
            assert 'YOUR REFERENCE-DERIVED PLAN' in order
        else:
            assert not prompt.startswith('Scope for this targeted run')
        raise __import__('blender_orchestration.v3.pipeline', fromlist=['Blocked']).Blocked('bounded technical retries exhausted: simulated')

    prod.edit = fake_edit
    best = {
        'defects': [
            {'defect_id': 'D0', 'region': 'proportions', 'category': 'oversized-head-and-missing-ear-silhouett', 'observed': 'Head too large (~6.1 heads) and pointed Hylian ears barely protrude', 'severity': 'MINOR'},
            {'defect_id': 'D1', 'region': 'silhouette', 'category': 'boot_contour', 'observed': 'ankle shaft broken', 'severity': 'MAJOR'},
            {'defect_id': 'D2', 'region': 'proportions', 'category': 'sleeve_break', 'observed': 'cuff missing flare', 'severity': 'MAJOR'},
            {'defect_id': 'D3', 'region': 'silhouette', 'category': 'waist_peplum', 'observed': 'belt hip panels boxy', 'severity': 'MAJOR'},
            {'defect_id': 'D4', 'region': 'silhouette', 'category': 'narrow-flat-hair-mass', 'observed': 'Rear hair mass is too flat in side profile with bun', 'severity': 'MAJOR'},
        ]
    }
    d = tmp_path / 'cand_01'
    d.mkdir()
    prod.repair_seeded_silhouette(FakeEx(), {'target_proportions': {'height_m': 1.7}}, d, 'ckpt_001', Mock(strategy=Mock(value='REMODEL')), best, [])
    assert seen_regions == [('proportions', False), ('ears', False), ('boots', True), ('sleeves', True), ('waist', True), ('hair', True)]
    seen_regions.clear()
    prod.silhouette_repair_region = 'boots'
    restricted = tmp_path / 'restricted' / 'cand_01'
    restricted.mkdir(parents=True)
    prod.repair_seeded_silhouette(FakeEx(), {'target_proportions': {'height_m': 1.7}}, restricted, 'ckpt_001',
                                 Mock(strategy=Mock(value='REMODEL')), best, [])
    assert seen_regions == [('boots', True)]
    seen_regions.clear()
    prod.silhouette_repair_region = 'proportions'
    prod.base_source = {'object_name': 'Fixture'}
    prod.anchor_proportion_repair = True
    ratio = tmp_path / 'ratio' / 'cand_01'
    ratio.mkdir(parents=True)
    body_ratio = {'defects': [{'defect_id': 'D1', 'region': 'proportions', 'category': 'head_body_ratio',
                              'severity': 'CRITICAL', 'observed': 'The crown-to-chin span is too large.'}]}
    prod.repair_seeded_silhouette(FakeEx(), {'target_proportions': {'height_m': 1.7}}, ratio, 'ckpt_001',
                                 Mock(strategy=Mock(value='REMODEL')), body_ratio, [])
    assert seen_regions == [('proportions', False)]
    for reg_name in ('proportions', 'ears', 'collar'):
        reg_sheet = region_sheet(
            [{'view': v, 'path': str(d / 'before' / f'{v}.png'), 'resolution': [120, 150],
              'framing': {'valid': True, 'rect': [.2, .08, .8, .94]},
              'sha256': hashlib.sha256((d / 'before' / f'{v}.png').read_bytes()).hexdigest()}
             for v in ('front', 'three_quarter', 'side', 'rear')],
            reg_name,
            tmp_path / f'{reg_name}_crop.png',
        )
        assert reg_sheet.is_file()


def test_collar_and_sleeve_inventory_routing_and_kdtree_contract(tmp_path):
    assert 'collar' in REGIONS
    assert 'kd.insert(co, idx)' in EXECUTION_CONTRACT
    assert 'kd.find(pt)' in EXECUTION_CONTRACT
    assert 'VertexGroup' in EXECUTION_CONTRACT and 'vg.index' in EXECUTION_CONTRACT
    measurement = {
        'head': {'chin': [0.0, -0.07, 1.50]},
        'anatomy': {
            'head_center': [0.0, 0.0, 1.58],
            'head_top_z': 1.70,
            'cranium_rx_m': 0.074,
            'cranium_ry_m': 0.095,
            'chin': [0.0, -0.07, 1.50],
            'neck': [0.0, 0.0, 1.44],
            'shoulder_L': [0.16, 0.05, 1.36],
            'elbow_L': [0.24, 0.05, 1.19],
            'wrist_L': [0.32, 0.01, 1.02],
        },
        'audit': {
            'meshes': [
                {'name': 'SM_Collar_Undershirt', 'bbox_min': [-0.1, -0.1, 1.39], 'bbox_max': [0.1, 0.12, 1.52]},
                {'name': 'SM_Top_Bolero', 'bbox_min': [-0.14, -0.1, 1.26], 'bbox_max': [0.14, 0.13, 1.44]},
                {'name': 'SM_Acc_CuffTrim_L', 'bbox_min': [0.28, -0.06, 0.93], 'bbox_max': [0.40, 0.06, 1.03]},
            ]
        },
    }
    hair_inv = regional_inventory(measurement, 'hair')
    assert 'cranium_rx_m' in hair_inv
    hair_order = silhouette_step_order('hair', 'goal', {'hair_masses': {}}, hair_inv, ['ref'], base_mesh=True)
    cloth_order = silhouette_step_order('clothing', 'goal', {'costume_layers': {}, 'accessories': {}}, hair_inv, ['ref'], base_mesh=True)
    assert 'bmo.create_fitted_crown_braid' in hair_order
    assert 'bmo.create_fitted_hip_pouch' in cloth_order
    collar_inv = regional_inventory(measurement, 'collar')
    assert 'SM_Collar_Undershirt' in collar_inv and 'SM_Top_Bolero' in collar_inv
    assert 'chin' in collar_inv and 'neck' in collar_inv
    sleeve_inv = regional_inventory(measurement, 'sleeves')
    assert 'SM_Acc_CuffTrim_L' in sleeve_inv

    ref = tmp_path / 'ref.png'
    Image.new('RGB', (16, 16)).save(ref)
    prod = Production(
        run=tmp_path / 'run2',
        root=tmp_path,
        goal='goal',
        mode='animated',
        budget=3,
        timeout=30,
        samples=4,
        invoke=Mock(),
        roles=ModelRoles(REQUIRED_PRODUCER_MODEL_ID, DEFAULT_REVIEWER_MODEL_ID),
        manifest=build_manifest_with_primary(tmp_path, ref.name),
    )
    seen = []

    class FakeEx:
        def render(self, out_dir, prefix, **kwargs):
            out_dir.mkdir(parents=True, exist_ok=True)
            renders = []
            for v in ('front', 'three_quarter', 'side', 'rear'):
                p = out_dir / f'{v}.png'
                im = Image.new('L', (120, 150), 20)
                ImageDraw.Draw(im).ellipse((36, 14, 84, 138), fill=220)
                im.save(p)
                renders.append({'view': v, 'path': str(p), 'resolution': [120, 150], 'framing': {'valid': True, 'rect': [.2, .08, .8, .94]}})
            return {'render': {'renders': renders}}

        def measure(self):
            return {'anatomy': {}, 'audit': {'meshes': []}}

        def load_checkpoint(self, cid):
            return {'ok': True}

    def fake_edit(ex, stage, prompt, files, sub, checkpoint, step=None, protect_body=None):
        seen.append((sub.name, protect_body))
        raise Blocked('bounded technical retries exhausted: simulated')

    prod.edit = fake_edit
    best = {
        'defects': [
            {'defect_id': 'D1', 'region': 'head', 'category': 'collar_chin_overlap_no_neck', 'observed': 'A bulky collar overlaps the chin and jaw.', 'severity': 'CRITICAL'},
            {'defect_id': 'D2', 'region': 'head', 'category': 'neck_collar_and_ears', 'observed': 'Bulky collar erases the neck and pointed ears are thick.', 'severity': 'CRITICAL'},
        ]
    }
    d = tmp_path / 'cand_02'
    d.mkdir()
    prod.repair_seeded_silhouette(FakeEx(), {'target_proportions': {'height_m': 1.7}}, d, 'ckpt_001', Mock(strategy=Mock(value='REMODEL')), best, [])
    assert seen == [('collar', True), ('ears', False)]

    seen.clear()
    best_torso_collar = {
        'defects': [
            {'defect_id': 'D2', 'region': 'torso', 'category': 'blocky_bodice_and_missing_collar', 'observed': 'Neck is bare with missing standing collar and flat peplum.', 'severity': 'MAJOR'},
        ]
    }
    d2 = tmp_path / 'cand_03'
    d2.mkdir()
    prod.repair_seeded_silhouette(FakeEx(), {'target_proportions': {'height_m': 1.7}}, d2, 'ckpt_001', Mock(strategy=Mock(value='REMODEL')), best_torso_collar, [])
    assert seen == [('collar', True), ('waist', True)]


@pytest.mark.parametrize('all_repairs_rejected', [False, True])
def test_seed_budget_and_working_base_accumulation(tmp_path, all_repairs_rejected):
    ref = tmp_path / 'ref.png'
    Image.new('RGB', (16, 16)).save(ref)
    options = dict(root=tmp_path, goal='goal', mode='animated', timeout=30, samples=4, invoke=Mock(),
                   roles=ModelRoles(REQUIRED_PRODUCER_MODEL_ID, DEFAULT_REVIEWER_MODEL_ID),
                   manifest=build_manifest_with_primary(tmp_path, ref.name))
    source = Production(run=tmp_path / 'src_b', port=19890, budget=3, **options)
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
    source.manager.attach_review(entry.checkpoint_id, score=54.0, critical_defects=0, review_path=None)
    source.manager.consider_promotion('silhouette', entry.checkpoint_id)
    source.persist()
    (source.run / 'iteration_report.json').write_text(json.dumps({'status': 'BLOCKED', 'export_approved': False}))

    target = Production(run=tmp_path / 'tgt_b', port=19891, budget=1 if all_repairs_rejected else 5, **options)
    target.import_silhouette_seed(source.run)
    assert target.seed_checkpoint

    loaded = []
    saved_n = {'n': 0}

    class FakeEx:
        def load_checkpoint(self, cid):
            loaded.append(cid)

        def measure(self):
            return {'anatomy': {}, 'audit': {'meshes': []}}

        def save_checkpoint(self, *, stage, label):
            saved_n['n'] += 1
            p = target.manager.new_path(stage, label)
            p.write_bytes(b'BLENDER' + f'{saved_n["n"]}'.encode() * 2048)
            return target.manager.register(p, stage=stage, label=label, extra=target.geometry)

        def render(self, out_dir, prefix, **kwargs):
            out_dir.mkdir(parents=True, exist_ok=True)
            renders = []
            for v in ('front', 'three_quarter', 'side', 'rear'):
                p = out_dir / f'{v}.png'
                im = Image.new('L', (120, 150), 20)
                ImageDraw.Draw(im).ellipse((36, 14, 84, 138), fill=220)
                im.save(p)
                renders.append({'view': v, 'path': str(p), 'resolution': [120, 150], 'framing': {'valid': True, 'rect': [.2, .08, .8, .94]}})
            return {'render': {'renders': renders}}

    baseline = {'verdict': 'FAIL', 'passed': False, 'score': 54.0, 'critical_defects': 0,
                'defects': [{'defect_id': 'D1', 'region': 'hair', 'severity': 'MAJOR'}], 'sheet': None}
    working_base_reviews = [
        {'verdict': 'FAIL', 'passed': False, 'score': 53.0, 'critical_defects': 1, 'defects': [{'defect_id': 'D1', 'region': 'hair', 'severity': 'CRITICAL'}], 'sheet': None},
        {'verdict': 'FAIL', 'passed': False, 'score': 52.0, 'critical_defects': 1, 'defects': [{'defect_id': 'D1', 'region': 'hair', 'severity': 'CRITICAL'}], 'sheet': None},
        {'verdict': 'PASS', 'passed': True, 'score': 78.0, 'critical_defects': 0, 'defects': [], 'sheet': None},
    ]
    no_op_review = {'verdict': 'PASS', 'passed': True, 'score': 81.0, 'critical_defects': 0, 'defects': [], 'sheet': None}
    reviews = iter([baseline, no_op_review] if all_repairs_rejected else [baseline, *working_base_reviews])
    retained_seq = iter([0] if all_repairs_rejected else [3, 1, 2])

    def fake_review(stage, plan, renders, directory, best, candidate):
        r = next(reviews)
        target.manager.attach_review(candidate.checkpoint_id, score=r['score'], critical_defects=r['critical_defects'], review_path=None)
        return r

    target.review_candidate = fake_review

    def fake_repair(ex, plan, d, ckpt, decision, best, images, **kwargs):
        target._last_retained_regions = next(retained_seq)
        return 'pass'

    target.repair_seeded_silhouette = fake_repair
    target.ledger.start('silhouette')
    if all_repairs_rejected:
        with pytest.raises(Blocked, match='mandatory review gate'):
            target.candidate(FakeEx(), 'silhouette', {'target_proportions': {'height_m': 1.7}})
        unchanged = json.loads((target.run / 'candidates/silhouette/01/correction.json').read_text())
        assert not unchanged['promotion']['promoted']
        assert unchanged['promotion']['reason'] == 'No regional repair was retained'
        assert loaded[-1] == target.manager.best_reviewed['silhouette'] == 'ckpt_002'
        return

    best_cid, best_sc = target.candidate(FakeEx(), 'silhouette', {'target_proportions': {'height_m': 1.7}})
    assert best_sc == 78.0
    assert loaded[2] == 'ckpt_003'
    assert json.loads((target.run / 'candidates/silhouette/01/correction.json').read_text())['kept_working_base'] is True
    assert json.loads((target.run / 'candidates/silhouette/02/correction.json').read_text())['kept_working_base'] is False
    assert loaded[3] == 'ckpt_002'
    assert target.manager.best_reviewed_entry('silhouette').checkpoint_id == best_cid
