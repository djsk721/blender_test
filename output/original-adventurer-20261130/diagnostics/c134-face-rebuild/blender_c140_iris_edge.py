from collections import deque
from hashlib import sha256
from math import hypot, isfinite
from pathlib import Path

from mathutils import Vector
from mathutils.geometry import barycentric_transform, closest_point_on_tri


def candidate_receipt():
    geometry = ear_foundation_snapshot(scene)
    for name in geometry['other_meshes'].keys() - original_mesh_names:
        obj = scene.objects[name]
        assert obj.is_shadow_catcher and any(c.name == 'COL_Studio' for c in obj.users_collection), name
        del geometry['other_meshes'][name]
    geometry['temple_uv'] = temple_uv_snapshot(scene)
    geometry['skin_finish'] = skin_finish_snapshot(scene, expected_skin)
    return {'geometry': geometry, 'optics': {side: local_eye_snapshot(obj) for side, obj in eyes.items()}}


def uv_metric(uv):
    return Vector(((uv[0] - .5) * 36., (uv[1] - .5) * 20., 0.))


def triangle_area(uv, loops):
    a, b, c = [uv_metric(uv[i]) for i in loops]
    return (b - a).cross(c - a).z


def protected_uvs(uv, triangles):
    protected = set()
    for loops in triangles:
        coords = [uv_metric(uv[i]) for i in loops]
        if abs(triangle_area(uv, loops)) > 1e-8:
            hit = closest_point_on_tri(Vector((0., 0., 0.)), *coords)
            if hit.length <= 2.83:
                protected.update(uv[i] for i in loops)
    return protected


def render_iris_fit(label):
    images = render_views(label)
    views = ('eye_corners', 'eyes_three_quarter')
    added = bt.render_standard_views(
        scene, render_dir, label + '_lookdev_detail', views=list(views), res=(672, 624),
        samples=12, mode='lookdev', use_gpu=True, verify_framing=True, comparison_bounds=frame,
        focus_boxes={name: detail[name] for name in views},
    )['renders']
    return images + [row | {'sha256': sha256(Path(row['path']).read_bytes()).hexdigest()} for row in added]


def set_iris_uv(expansion):
    diagnostics = {}
    for side, obj in eyes.items():
        original_uv = old_uv[side]
        layer = obj.data.uv_layers.active.data
        assert obj.data.uv_layers.active.name == 'UVMap'
        mapped = {}
        for uv in set(original_uv):
            radius = uv_metric(uv).length
            if uv in pinned_uv[side] or radius <= 3.15 or radius >= 8.3:
                mapped[uv] = uv
            else:
                mapped[uv] = tuple(tarin_iris_edge_uv(*uv, expansion))
                assert len(mapped[uv]) == 2 and all(isfinite(v) and 0. <= v <= 1. for v in mapped[uv])
                assert (uv_metric(mapped[uv]) - uv_metric(uv)).length <= .34
        for loop, uv in zip(layer, original_uv, strict=True):
            loop.uv = mapped[uv]
        obj.data.update()
        current = [tuple(loop.uv) for loop in layer]
        ratios = [
            triangle_area(current, triangle) / original_area
            for triangle, original_area in uv_areas[side] if abs(original_area) > 1e-7
        ]
        unaffected = [i for i, uv in enumerate(original_uv)
                      if uv in pinned_uv[side] or uv_metric(uv).length <= 3.15 or uv_metric(uv).length >= 8.3]
        diagnostics[side] = {
            'untouched_uv_corners': len(unaffected),
            'pupil_and_surrounding_uvs_exact': all(current[i] == original_uv[i] for i in unaffected),
            'changed_uv_corners': sum(a != b for a, b in zip(original_uv, current, strict=True)),
            'min_signed_uv_triangle_area_ratio': min(ratios), 'max_signed_uv_triangle_area_ratio': max(ratios),
            'uv_sha256': sha256(repr(current).encode()).hexdigest(),
        }
    bpy.context.view_layer.update()
    return diagnostics


body = scene.objects['SM_BaseBody']
source_geometry = ear_foundation_snapshot(scene)
assert source_geometry == expected_geometry and temple_uv_snapshot(scene) == expected_uv
assert skin_finish_snapshot(scene, expected_skin) == expected_skin
baseline = measure_mesh(body)
points, _, _, faces, source_surface = baseline
assert len(points) == 13099 and len(faces) == 14398
eyes = {side: scene.objects['SM_Eye_Seated_' + side] for side in orbits}
assert eyes['L'].data != eyes['R'].data
old_optics = {side: local_eye_snapshot(obj) for side, obj in eyes.items()}
source_eyes = {side: measure_mesh(obj) for side, obj in eyes.items()}
eye_uv = {side: triangle_texture_coordinates(obj, source_eyes[side][1]) for side, obj in eyes.items()}
old_uv = {side: [tuple(q.uv) for q in obj.data.uv_layers.active.data] for side, obj in eyes.items()}
uv_areas, pinned_uv = {}, {}
for side, obj in eyes.items():
    mesh = obj.data
    mesh.calc_loop_triangles()
    uv_triangles = [tuple(t.loops) for t in mesh.loop_triangles]
    uv_areas[side] = [(loop, triangle_area(old_uv[side], loop)) for loop in uv_triangles]
    pinned_uv[side] = protected_uvs(old_uv[side], uv_triangles)
    assert pinned_uv[side]
focus = bc.face_focus_boxes(scene)
detail = LID_TURN_DETAIL_CAMERAS
frame = {'min': [-.537, -.2685, 0.], 'max': [.537, .2685, 1.79],
         'center': [0., 0., .895], 'size': [1.074, .537, 1.79]}
source_visibility = sight(source_surface, source_eyes)
source_dense = sight(source_surface, source_eyes, profile_scale=3, profile_only=True)
assert source_visibility == expected_original_visibility and source_dense == expected_dense_visibility['source']
variants = []
if not selection:
    variants.append({
        'label': 'source', 'technical_pass': True, 'visibility': source_visibility,
        'dense_profile': source_dense, 'renders': render_iris_fit('source'),
    })
basis = body.data.shape_keys.reference_key
key = body.shape_key_add(name='Tarin Vey moderated upper and lower eyelid contour', from_mix=False)
key.relative_key = basis
key.value = 1.
inv = body.matrix_world.to_3x3().inverted()
allowed = {i for rows in orbits.values() for row in rows for i in row[2:9] if i is not None}
assert set(lid_offsets_mm) <= allowed and len(lid_offsets_mm) == 896
offsets = {i: Vector([d * .001 for d in delta]) for i, delta in lid_offsets_mm.items()}
for i, vertex in enumerate(key.data):
    vertex.co = basis.data[i].co + inv @ offsets.get(i, Vector())
body.update_tag(refresh={'DATA'})
bpy.context.view_layer.update()
candidate_snapshot = None
try:
    changed = measure_mesh(body)
    after = changed[0]
    assert changed[3] == faces
    assert all(after[i] == points[i] for i in range(len(points)) if i not in offsets)
    assert max((moved - prior - offsets.get(i, Vector())).length
               for i, (moved, prior) in enumerate(zip(after, points, strict=True))) < 7e-7
    assert geometrical_overlap(changed, range(len(points))) <= geometrical_overlap(baseline, range(len(points)))
    wet_ids = {i: side for side, rows in orbits.items() for row in rows for i in row[7:9]}
    errors = {i: abs(signed_clearance(source_eyes[side][-1], after[i])[0] -
                     signed_clearance(source_eyes[side][-1], points[i])[0]) * 1000.
              for i, side in wet_ids.items()}
    assert max(errors.values()) < .025
    for side, globe in source_eyes.items():
        old = component_pairs(baseline, globe)
        assert all(any(i in wet_ids for i in faces[f]) for f, _ in component_pairs(changed, globe) - old)
    lid_hash = bc.evaluated_mesh_fingerprint(body)
    raw_lid_visibility = sight(changed[-1], source_eyes)
    raw_lid_dense = sight(changed[-1], source_eyes, profile_scale=3, profile_only=True)
    assert raw_lid_visibility == expected_lid_visibility and raw_lid_dense == expected_dense_visibility['moderate']
    assert oral_counts(changed[-1]) == source_geometry['mouth_aperture']
    if not selection:
        variants.append({
            'label': 'contour', 'technical_pass': False, 'diagnostic_only': True,
            'visibility': raw_lid_visibility, 'dense_profile': raw_lid_dense, 'renders': render_iris_fit('contour'),
        })
    expansions = [selection['expansion_mm']] if selection else [.07, .12, .17, .22, .27, .32]
    passed = 0
    for expansion in expansions:
        uv_evidence = set_iris_uv(expansion)
        eye_uv = {side: triangle_texture_coordinates(obj, source_eyes[side][1]) for side, obj in eyes.items()}
        visibility = sight(changed[-1], source_eyes)
        dense_profile = sight(changed[-1], source_eyes, profile_scale=3, profile_only=True)
        measured = candidate_receipt()
        geometry, optics = measured['geometry'], measured['optics']
        checks = {
            'preferred_lid_geometry_exact_after_uv_edit': geometry['body_evaluated_geometry'] == lid_hash,
            'original_skin_and_all_other_meshes_exact': geometry['other_meshes'] == source_geometry['other_meshes']
                and geometry['skin_finish'] == expected_skin
                and geometry['shape_keys'][:-1] == source_geometry['shape_keys']
                and geometry['mouth_aperture'] == source_geometry['mouth_aperture']
                and all(geometry['temple_uv'][n] == expected_uv[n] for n in ('packed_image_sha256', 'uv_layer_sha256')),
            'iris_uv_changed_with_original_pupil_and_good_triangles': all(
                m['pupil_and_surrounding_uvs_exact'] and m['changed_uv_corners'] > 0
                and m['min_signed_uv_triangle_area_ratio'] >= .72 and m['max_signed_uv_triangle_area_ratio'] <= 1.36
                for m in uv_evidence.values()
            ),
            'globes_and_original_color_texture_exact': all(
                all(optics[side][item] == value for item, value in old_optics[side].items() if item != 'uv')
                and optics[side]['uv'] == uv_evidence[side]['uv_sha256'] for side in eyes
            ),
            'existing_side_and_oblique_visibility_rules': all(lid_visibility(visibility, source_visibility).values()),
            'recovered_iris_coverage_at_three_times_profile_ray_density': all(
                state['iris'] >= source_dense[name]['iris'] for name, state in dense_profile.items()
            ),
            'front_iris_area_within_original_design_range': all(
                visibility[side + '/front']['iris'] <= 1.09 * source_visibility[side + '/front']['iris'] for side in eyes
            ),
        }
        technical_pass = all(checks.values())
        label = selection['label'] if selection else ('minimum' if passed == 0 else 'next') if technical_pass else f'trial_{round(expansion * 100):02d}'
        result = {
            'label': label, 'expansion_mm': expansion, 'technical_pass': technical_pass, 'checks': checks,
            'visibility': visibility, 'dense_profile': dense_profile, 'uv_evidence': uv_evidence,
            'preferred_lid_geometry_sha256': lid_hash, 'maximum_wet_contact_error_mm': max(errors.values()),
        }
        if selection:
            replayed = json.loads(json.dumps(result))
            assert technical_pass and all(selection[n] == v for n, v in replayed.items())
            candidate_snapshot = measured
            assert not Path(save_path).exists()
            bpy.ops.wm.save_as_mainfile(filepath=save_path, copy=True, compress=True)
        elif technical_pass:
            passed += 1
            result['renders'] = render_iris_fit(label)
        variants.append(result)
        if passed >= 2:
            break
finally:
    for side, obj in eyes.items():
        for corner, uv in zip(obj.data.uv_layers.active.data, old_uv[side], strict=True):
            corner.uv = uv
        obj.data.update()
    body.shape_key_remove(key)
    bpy.context.view_layer.update()
restored = candidate_receipt()['geometry']
assert restored.pop('temple_uv') == expected_uv and restored.pop('skin_finish') == expected_skin
assert restored == source_geometry
assert {side: local_eye_snapshot(obj) for side, obj in eyes.items()} == old_optics
with open(report_path, 'x') as stream:
    json.dump({
        'source_restored': True, 'original_optics': old_optics, 'source_preferred_lid_visibility': raw_lid_visibility,
        'candidate_snapshot': candidate_snapshot, 'variants': variants,
    }, stream)
print('__ORCH_JSON__:' + json.dumps({
    'source_restored': True, 'passing_variants': [v['label'] for v in variants if v['technical_pass']],
}))
