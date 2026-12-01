from collections import deque
from hashlib import sha256
from math import hypot, isfinite
from pathlib import Path
from statistics import mean

from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import barycentric_transform


def dorsal_profile(tree):
    profile = {}
    for z in range(1618, 1670):
        anterior = [
            tree.ray_cast(Vector((x*.001, -.23, z*.001)), Vector((0., 1., 0.)), .24)[0]
            for x in (-2, -1, 0, 1, 2)
        ]
        assert all(p is not None for p in anterior)
        profile[z] = round(min(p.y for p in anterior)*1000., 5)
    return profile


def profile_change(before, after):
    delta = {z: before[z] - after[z] for z in before}
    return {
        'anterior_dorsal_crest_mm': round(max(mean(delta[z] for z in range(center-1, center+2))
                                             for center in range(1644, 1655)), 5),
        'posterior_supratip_mm': round(max(-mean(delta[z] for z in range(center-1, center+2))
                                          for center in range(1634, 1643)), 5),
        'tip_max_absolute_delta_mm': round(max(abs(delta[z]) for z in range(1618, 1629)), 5),
        'dorsal_profile_before_mm': before,
        'dorsal_profile_after_mm': after,
    }


def cheek_side_gaze_trace(original, revised, globes, owners, faces):
    trace = {}
    spec = focus['face_three_quarter']
    for side, sign in (('L', 1), ('R', -1)):
        points, triangles, _, _, eye = globes[side]
        target = Vector((sign*.0319, -.051, 1.655))
        offset = Vector(spec['offset'])
        if sign > 0:
            offset.x = -offset.x
        camera = Vector(spec['target']) + offset
        direction = (target - camera).normalized()
        horizontal = direction.cross(Vector((0., 0., 1.))).normalized()
        vertical = horizontal.cross(direction).normalized()
        rows = []
        for x in range(-60, 61):
            for z in range(-38, 39):
                ray = (target-camera + (horizontal*x + vertical*z)*.00032).normalized()
                hit, _, triangle, eye_depth = eye.ray_cast(camera, ray, 1.4)
                if hit is None:
                    continue
                a,b,c = (points[i] for i in triangles[triangle])
                uv = barycentric_transform(hit,a,b,c,*eye_uv[side][triangle])
                if hypot((uv.x-.5)*.036,(uv.y-.5)*.020) > .00574:
                    continue
                old_depth = original.ray_cast(camera, ray, 1.4)[3]
                if old_depth is not None and old_depth <= eye_depth + .00002:
                    continue
                point, _, blocker, depth = revised.ray_cast(camera, ray, 1.4)
                if depth is not None and depth <= eye_depth + .00002:
                    rows.append({'sample': [x,z], 'occluder_world_mm': list(point*1000.),
                                 'face_vertices': faces[owners[blocker]],
                                 'eye_depth_beyond_occluder_mm': (eye_depth-depth)*1000.})
        trace[side] = rows
    return trace


def compare_gaze(before, after, traced):
    far_views = {'L/other_quarter': 'L', 'R/quarter': 'R'}
    for view, original in before.items():
        revised = after[view]
        base_exposed = original['samples']
        base_iris = original['iris']
        exposed_delta = revised['samples'] - base_exposed
        iris_delta = revised['iris'] - base_iris
        if revised['components'][1:] != original['components'][1:]:
            return False
        if traced is not None and view in far_views:
            if not (-2 <= exposed_delta <= .01 * base_exposed and -2 <= iris_delta <= .01 * base_iris):
                return False
            if len(traced[far_views[view]]) > 2:
                return False
        elif abs(exposed_delta) > 2 or abs(iris_delta) > 2:
            return False
    return True


body = scene.objects['SM_BaseBody']
eyes = {side: scene.objects['SM_Eye_Seated_' + side] for side in orbits}
assert candidate_receipt() == {'geometry': expected_geometry, 'optics': expected_optics}
sample = measure_mesh(body)
points, triangles, _, faces, source_tree = sample
assert len(points) == 13099 and len(faces) == 14398
ids = range(len(points))
source_overlaps = geometrical_overlap(sample, ids)
source_profile = dorsal_profile(source_tree)
source_eyes = {side: measure_mesh(obj) for side, obj in eyes.items()}
eye_uv = {side: triangle_texture_coordinates(obj, source_eyes[side][1]) for side, obj in eyes.items()}
focus = bc.face_focus_boxes(scene)
detail = nasal_focus
frame = {'min': [-.537,-.2685,0.], 'max': [.537,.2685,1.79],
         'center': [0.,0.,.895], 'size': [1.074,.537,1.79]}
source_visibility = sight(source_tree, source_eyes)
source_dense = sight(source_tree, source_eyes, profile_scale=3, profile_only=True)
previous_mouth = oral_counts(source_tree)
rails = {i for rows in orbits.values() for row in rows for i in row if i is not None}
safety = {i for i, (x,y,z) in enumerate(points) if abs(x) < .028 and y < -.048 and 1.630 < z < 1.670}
allowed = safety - rails
pinned = set(ids) - allowed
variants = []
if not selection:
    variants.append({'label': 'source', 'technical_pass': True, 'profile_mm': source_profile,
                     'visibility': source_visibility, 'dense_profile': source_dense,
                     'renders': [] if trace_gaze else render_views('source')})

basis = body.data.shape_keys.reference_key
key = body.shape_key_add(name='Tarin Vey paired dorsal relief and alar sidewall', from_mix=False)
key.relative_key = basis
key.value = 1.
inverse = body.matrix_world.to_3x3().inverted()
candidate_snapshot = None
trials = [(selection['label'], selection['strength'])] if selection else [('moderate', .72), ('full', 1.)]
try:
    for label, strength in trials:
        offsets, diagnostics = plan_tarin_nasal_planes(dict(enumerate(points)), allowed, pinned, strength)
        moves = {i: Vector(delta) for i, delta in offsets.items() if Vector(delta).length > 1e-8}
        assert moves and set(moves) <= allowed
        assert all(all(map(isfinite, v)) and v.length <= .003201 and hypot(v.x, v.z) <= .000801
                   for v in moves.values())
        for i, vertex in enumerate(key.data):
            vertex.co = basis.data[i].co + inverse @ moves.get(i, Vector())
        body.update_tag(refresh={'DATA'})
        bpy.context.view_layer.update()
        changed = measure_mesh(body)
        measured, _, owners, changed_faces, surface = changed
        assert all(measured[i] == points[i] for i in set(ids) - moves.keys())
        assert max((measured[i] - points[i] - vector).length for i, vector in moves.items()) < 7e-7
        overlap = sorted(geometrical_overlap(changed, ids) - source_overlaps)
        min_normal = normal_alignment(points, measured, triangles, moves.keys())
        visibility = sight(surface, source_eyes)
        dense = sight(surface, source_eyes, profile_scale=3, profile_only=True)
        traced = cheek_side_gaze_trace(source_tree, surface, source_eyes, owners, faces) if verify_gaze else None
        mouth = oral_counts(surface)
        projection = profile_change(source_profile, dorsal_profile(surface))
        receipt = candidate_receipt()
        geometry = receipt['geometry']
        checks = {
            'same_topology': changed_faces == faces,
            'same_orbital_rails': all(measured[i] == points[i] for i in rails),
            'same_dense_profile_iris_visibility': dense == source_dense,
            'same_gaze': compare_gaze(source_visibility, visibility, traced),
            'same_mouth_aperture': mouth == previous_mouth,
            'same_tip_projection_and_protected_vertices': projection['tip_max_absolute_delta_mm'] <= .0501,
            'same_other_meshes_and_existing_keys': geometry['other_meshes'] == expected_geometry['other_meshes']
                                                   and geometry['shape_keys'][:-1] == expected_geometry['shape_keys'],
            'same_optics_and_skin': receipt['optics'] == expected_optics and geometry['skin_finish'] == expected_skin
                                    and all(geometry['temple_uv'][k] == expected_uv[k]
                                            for k in ('uv_layer_sha256', 'packed_image_sha256')),
            'no_new_overlaps_or_folds': not overlap and min_normal > .5,
            'paired_dorsal_relief': projection['anterior_dorsal_crest_mm'] > .40
                                    and projection['posterior_supratip_mm'] > .30,
        }
        result = {
            'label': label, 'strength': strength, 'technical_pass': all(checks.values()), 'checks': checks,
            'moved_vertices': len(moves), 'displacement_mm': {i: list(v*1000.) for i,v in moves.items()},
            'maximum_delta_mm': max(v.length for v in moves.values())*1000.,
            'new_overlap': overlap, 'minimum_normal_dot': min_normal, 'profile': projection,
            'visibility': visibility, 'dense_profile': dense, 'native_diagnostics': diagnostics,
        }
        if traced is not None:
            result['far_eye_iris_blockers'] = traced
        if selection:
            assert result['technical_pass']
            assert all(selection[k] == value for k, value in json.loads(json.dumps(result)).items())
            candidate_snapshot = receipt
            assert not Path(save_path).exists()
            bpy.ops.wm.save_as_mainfile(filepath=save_path, copy=True, compress=True)
        elif trace_gaze:
            result['far_eye_iris_blockers'] = cheek_side_gaze_trace(source_tree, surface, source_eyes, owners, faces)
        elif result['technical_pass']:
            result['renders'] = render_views(label)
        variants.append(result)
finally:
    body.shape_key_remove(key)
    body.update_tag(refresh={'DATA'})
    bpy.context.view_layer.update()
assert candidate_receipt() == {'geometry': expected_geometry, 'optics': expected_optics}
with open(report_path, 'x') as stream:
    json.dump({'source_restored': True, 'candidate_snapshot': candidate_snapshot, 'variants': variants}, stream)
print('__ORCH_JSON__:' + json.dumps({
    'source_restored': True, 'variants': {v['label']: v['technical_pass'] for v in variants},
    'selected': bool(selection),
}))
