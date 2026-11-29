import json

import pytest
from PIL import Image, ImageDraw

from blender_orchestration.reference_manifest import build_manifest_with_primary
from blender_orchestration.v3.checkpoints import sha256_file
from blender_orchestration.v3.regional_review import INTEGRATED_REGIONS, regional_verdict
from blender_orchestration.v3.visual_guidance import load_attachment_profile, load_profile, measure_views


def test_attachment_profile_requires_declared_surfaces_and_world_limits(tmp_path):
    path = tmp_path / 'fit.json'
    pair = {'subject': 'A', 'support': 'B', 'clearance_m': .01, 'penetration_m': .004,
            'bounds': [[-.1, -.15, .72], [.1, .15, .96]]}
    path.write_text(json.dumps({'focus': 'collar', 'pairs': [pair]}))
    assert load_attachment_profile(path) == {'focus': 'collar', 'pairs': [pair]}
    for invalid in [
        {'support': 'A'},
        {'clearance_m': float('nan')},
        {'penetration_m': -.01},
        {'bounds': [[0, 0, 3], [1, 2, 1]]},
    ]:
        path.write_text(json.dumps({'focus': 'collar', 'pairs': [pair | invalid]}))
        with pytest.raises(ValueError, match='Attachment guidance requires'):
            load_attachment_profile(path)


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
