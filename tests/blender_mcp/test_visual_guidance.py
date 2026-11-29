import json
from unittest.mock import Mock

import pytest
from PIL import Image, ImageDraw

from blender_orchestration.reference_manifest import build_manifest_with_primary
from blender_orchestration.v3.checkpoints import sha256_file
from blender_orchestration.v3.pipeline import Production
from blender_orchestration.v3.provenance import DEFAULT_REVIEWER_MODEL_ID, REQUIRED_PRODUCER_MODEL_ID, ModelRoles
from blender_orchestration.v3.regional_review import INTEGRATED_REGIONS, regional_verdict
from blender_orchestration.v3.visual_guidance import load_attachment_profile, load_profile, measure_views


def test_attachment_profile_requires_declared_surfaces_and_world_limits(tmp_path):
    path = tmp_path / 'fit.json'
    pair = {'subject': 'A', 'support': 'B', 'clearance_m': .01, 'penetration_m': .004,
            'bounds': [[-.1, -.15, .72], [.1, .15, .96]]}
    path.write_text(json.dumps({'focus': 'collar', 'pairs': [pair]}))
    assert load_attachment_profile(path) == {'focus': 'collar', 'pairs': [pair]}
    limited = pair | {'max_bound_shift_m': {'x': 0, 'z': .005}, 'max_intersecting_triangle_pairs': 0}
    path.write_text(json.dumps({'focus': 'collar', 'pairs': [limited]}))
    assert load_attachment_profile(path) == {'focus': 'collar', 'pairs': [limited]}
    for invalid in [
        {'support': 'A'},
        {'clearance_m': float('nan')},
        {'penetration_m': -.01},
        {'bounds': [[0, 0, 3], [1, 2, 1]]},
        {'max_bound_shift_m': {'width': .005}},
        {'max_bound_shift_m': {'z': -.005}},
        {'max_bound_shift_m': {'z': True}},
        {'max_intersecting_triangle_pairs': -1},
        {'max_intersecting_triangle_pairs': True},
    ]:
        path.write_text(json.dumps({'focus': 'collar', 'pairs': [pair | invalid]}))
        with pytest.raises(ValueError, match='Attachment guidance requires'):
            load_attachment_profile(path)


def test_integrated_proposal_retained_only_within_declared_bounds(tmp_path, monkeypatch):
    ref = tmp_path / 'reference.png'
    panel = Image.new('RGB', (160, 160), '#7d7d7d')
    ImageDraw.Draw(panel).rectangle((60, 20, 99, 139), fill='#252322')
    panel.save(ref)
    guide = tmp_path / 'guide.json'
    guide.write_text(json.dumps({'reference_sha256': sha256_file(ref), 'views': {'front': {'crop_px': [0, 0, 160, 160]}}}))
    pair = {'subject': 'A', 'support': 'B', 'clearance_m': .01, 'penetration_m': .004,
            'max_bound_shift_m': {'z': .005}, 'max_intersecting_triangle_pairs': 0}
    profile = tmp_path / 'joins.json'
    profile.write_text(json.dumps({'focus': 'collar', 'pairs': [pair]}))
    prod = Production(run=tmp_path / 'run', root=tmp_path, goal='goal', mode='static',
                      budget=1, timeout=30, samples=4, invoke=Mock(),
                      roles=ModelRoles(REQUIRED_PRODUCER_MODEL_ID, DEFAULT_REVIEWER_MODEL_ID),
                      manifest=build_manifest_with_primary(tmp_path, ref.name),
                      silhouette_guide=guide, silhouette_hypothesis='Fit front depth', silhouette_attachments=profile)
    render = tmp_path / 'render.png'
    cutout = Image.new('RGBA', (160, 160))
    ImageDraw.Draw(cutout).rectangle((60, 20, 99, 139), fill='#d0d0ce')
    cutout.save(render)
    renders = [{'view': view, 'path': str(render), 'sha256': sha256_file(render), 'resolution': [160, 160],
                'camera': {'id': view}, 'framing': {'valid': True, 'rect': [.2, .1, .8, .9]}}
               for view in ('front', 'three_quarter', 'side', 'rear')]
    (tmp_path / 'evidence.json').write_text(json.dumps(renders))
    report = pair | {'status': 'MEASURED', 'subject_world_bounds': [[0, 0, .8], [.1, .1, .9]]}
    producer = Mock(return_value='producer script')
    prod.edit = producer
    prod.comparison_renders = Mock(return_value=renders)
    reviewer = Mock(return_value={'verdict': 'IMPROVED'})
    monkeypatch.setattr('blender_orchestration.v3.pipeline.review_region', reviewer)
    defects = [
        {'region': 'legs', 'severity': 'CRITICAL', 'observed': 'Toe outline too narrow'},
        {'region': 'torso', 'severity': 'MAJOR', 'observed': 'Collar visibly protrudes'},
    ]
    (prod.run / 'silhouette_seed_feedback.json').write_text(json.dumps({'integrated': {'region_findings': {
        'waist_costume': {'verdict': 'REGRESSED', 'observed': 'Previous front closure protrudes'},
        'legs_footwear': {'verdict': 'UNCHANGED', 'observed': 'Previous toe outline'},
    }}}))

    for name, shift, crossings in [('fit', 0, 0), ('lift', .08, 0), ('cross', 0, 4), ('missing', 0, None)]:
        ex = Mock()
        ex.measure.return_value = {'audit': {'meshes': []}}
        ex.save_checkpoint.return_value.checkpoint_id = 'proposal'
        proposed = report | {'subject_world_bounds': [[0, .02, .8 + shift], [.1, .12, .9 + shift]]}
        if crossings is not None:
            proposed['intersecting_triangle_pairs'] = crossings
        ex.measure_attachments.side_effect = [[report], [proposed]]
        folder = prod.run / name
        folder.mkdir()
        result = prod.repair_integrated_silhouette(ex, {'costume_layers': ['Unrelated garment plan']}, folder, 'prior',
                                                   {'renders': renders, 'defects': defects})
        decision = json.loads((folder / 'integrated' / 'decision.json').read_text())
        assert decision['review']['verdict'] == 'IMPROVED' and decision['proposal'] == 'proposal'
        retained = shift == 0 and crossings == 0
        assert decision['retained'] is retained
        assert decision['attachment_bound_checks'][0]['max_bound_delta_m'] == pytest.approx(shift)
        assert decision['attachment_intersection_checks'][0]['observed'] == crossings
        if not retained:
            assert result is None
            ex.load_checkpoint.assert_called_once_with('prior')
        else:
            assert result == 'producer script'
            ex.load_checkpoint.assert_not_called()
    assert 'Keep both evaluated subject bounds' in producer.call_args.args[2]
    assert 'Limit intersecting triangle pairs to 0' in producer.call_args.args[2]
    assert 'KDTree(size), insert(co, index) for each point, then balance()' in producer.call_args.args[2]
    assert 'from mathutils.kdtree import KDTree' in producer.call_args.args[2]
    assert 'evaluated_object.closest_point_on_mesh(origin)' in producer.call_args.args[2]
    assert 'Collar visibly protrudes' in producer.call_args.args[2]
    assert 'Previous front closure protrudes' in producer.call_args.args[2]
    for unrelated in ('Toe outline too narrow', 'Previous toe outline', 'Unrelated garment plan'):
        assert unrelated not in producer.call_args.args[2]
    assert reviewer.call_count == 4
    assert reviewer.call_args.args[3] == defects
    assert [crop.parent.name for crop in reviewer.call_args.kwargs['focus_crops']] == ['before', 'after']
    assert all(crop.is_file() for crop in reviewer.call_args.kwargs['focus_crops'])


def test_guidance_measures_scale_independent_shape_and_bound_landmarks(tmp_path):
    reference = tmp_path / 'reference.png'
    panel = Image.new('RGB', (160, 160), '#7d7d7d')
    ImageDraw.Draw(panel).rectangle((60, 20, 99, 139), fill='#36302b')
    panel.save(reference)
    manifest = build_manifest_with_primary(tmp_path, reference.name)
    profile_path = tmp_path / 'guide.json'
    profile_path.write_text(json.dumps({
        'reference_sha256': sha256_file(reference),
        'views': {'front': {'crop_px': [0, 0, 160, 160],
                            'landmarks': {'chin': {'px': [80, 50], 'radius_px': 6}}}},
    }))
    profile, source = load_profile(profile_path, manifest)

    render_path = tmp_path / 'render.png'
    render = Image.new('RGBA', (200, 200))
    ImageDraw.Draw(render).rectangle((88, 30, 137, 179), fill=(210, 212, 211, 255))
    render.save(render_path)
    evidence = {'view': 'front', 'path': str(render_path), 'resolution': [200, 200],
                'framing': {'valid': True, 'rect': [.44, .10, .69, .85]}, 'sha256': sha256_file(render_path),
                'projected_landmarks': {'chin': [.565, .3375]}}
    renders = [evidence | {'view': view} for view in ('front', 'three_quarter', 'side', 'rear')]
    result, overlay = measure_views(profile, source, renders, tmp_path / 'comparison')
    frontal = result['views']['front']
    assert frontal['iou'] == 1.0
    assert frontal['bands']['feet']['midband_inner_gap_per_height'] == [0., 0.]
    assert frontal['bands']['feet']['midband_outer_span_per_height'] == [.333, .333]
    assert frontal['landmarks']['chin'] == {'target': [0.0, .75], 'render': [0.0, .75], 'radius': .05}
    assert result['overlay_sha256'] == sha256_file(overlay)
    reference.write_bytes(b'changed')
    with pytest.raises(ValueError, match='reference digest changed'):
        measure_views(profile, source, renders, tmp_path / 'changed')


def test_integrated_review_requires_regional_evidence_and_rejects_regressions():
    result = {'verdict': 'IMPROVED', 'observed': 'Front and profile contours were compared.',
              'reference_match': 'Prior profile fit.'}
    assert regional_verdict(json.dumps(result), integrated=True)['verdict'] == 'NOT_VERIFIED'
    result['region_findings'] = {region: {'verdict': 'UNCHANGED', 'observed': 'Same clearance in profile.'}
                                 for region in INTEGRATED_REGIONS}
    assert regional_verdict(json.dumps(result), integrated=True)['verdict'] == 'UNCHANGED'
    result['region_findings']['head_hair']['verdict'] = 'IMPROVED'
    assert regional_verdict(json.dumps(result), integrated=True)['verdict'] == 'IMPROVED'
    result['region_findings']['legs_footwear']['verdict'] = 'REGRESSED'
    assert regional_verdict(json.dumps(result), integrated=True)['verdict'] == 'REGRESSED'
