from collections import deque
from hashlib import sha256
from math import hypot, isfinite
from pathlib import Path

from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import barycentric_transform


def measure_mouth_profile(mesh, native_patch):
    points, triangles, _, _, surface = mesh
    local_triangles = [face for face in triangles if native_patch.intersection(face)]
    profile = {}
    for step in range(3128, 3189):
        z = step * .0005
        edge_hits = (
            cross_at_height(points[a], points[b], z)
            for i, j, k in local_triangles for a, b in ((i, j), (j, k), (k, i))
        )
        profile[step / 2] = millimetres(min(
            (hit for hit in edge_hits if hit is not None), key=lambda point: point.y,
        ))[1]
    lower_steps = {step / 2: abs(profile[step / 2 + .5] - profile[step / 2]) * 2
                   for step in range(3134, 3154)}
    samples = {}
    for x in (-18, -12, -6, -3, 0, 3, 6, 12, 18):
        samples[x] = {}
        for z in (1567, 1570, 1572, 1575, 1577, 1583, 1585, 1587, 1589, 1592, 1595):
            hit = surface.ray_cast(Vector((x * .001, -.22, z * .001)), Vector((0, 1, 0)), .25)[0]
            assert hit is not None, (x, z)
            samples[x][z] = millimetres(hit)[1]
    return {'profile_y_mm': profile, 'frontal_depth_mm': samples,
            'lower_return_peak_slope': max(lower_steps.values()), 'lower_return_slopes': lower_steps}


body = scene.objects['SM_BaseBody']
eyes = {side: scene.objects['SM_Eye_Seated_' + side] for side in orbits}
assert candidate_receipt() == {'geometry': expected_geometry, 'optics': expected_optics}
source = measure_mesh(body)
points, triangles, _, faces, surface = source
patch = set(mouth_patch)
adjacency = {i: [] for i in range(len(points))}
for edge in body.data.edges:
    first, second = edge.vertices
    adjacency[first].append(second)
    adjacency[second].append(first)
assert all(millimetres(points[i]) == row['xyz_mm'] and sorted(adjacency[i]) == row['neighbors']
           for i, row in mouth_patch.items())
contact = body.data.shape_keys.key_blocks['Tarin Vey neutral lip contact']
protected = {i for i, vertex in enumerate(contact.data)
             if (vertex.co - contact.relative_key.data[i].co).length > 3e-7}
assert protected == set(mouth_seal) and len(protected) == 15
collision_guard = {i for i in patch if -.018 <= points[i].x <= -.012
                   and 1.5815 <= points[i].z <= 1.5848 and points[i].y > -.077}
locked = protected | collision_guard
allowed = {i for i in patch if abs(points[i].x) <= .030 and points[i].y < -.048
           and 1.558 <= points[i].z <= 1.600} - locked
assert len(allowed) > 120 and allowed.isdisjoint(i for rows in orbits.values() for row in rows for i in row)
garments = {n: measure_mesh(scene.objects[n]) for n in original_mesh_names
            if n.startswith(('SM_Collar_', 'SM_Top_Wool'))}
old_contacts = {n: component_pairs(source, geometry) for n, geometry in garments.items()}
old_self_overlap = geometrical_overlap(source, range(len(points)))
baseline_profile = measure_mouth_profile(source, patch)
assert abs(baseline_profile['lower_return_peak_slope'] - expected_return_slope) < .00003
baseline_oral = oral_counts(surface)
assert baseline_oral == expected_geometry['mouth_aperture']
baseline_wide = wide_contact_scan(surface)
source_eyes = {side: measure_mesh(obj) for side, obj in eyes.items()}
eye_uv = {side: triangle_texture_coordinates(obj, source_eyes[side][1]) for side, obj in eyes.items()}
focus = bc.face_focus_boxes(scene)
detail = {name: MOUTH_DETAIL_CAMERAS[name] for name in ('muzzle_frontal', 'muzzle_profile')}
frame = {'min': [-.537, -.2685, 0.], 'max': [.537, .2685, 1.79],
         'center': [0., 0., .895], 'size': [1.074, .537, 1.79]}
baseline_eye_view = sight(surface, source_eyes)
baseline_dense = sight(surface, source_eyes, profile_scale=3, profile_only=True)
outcome = {'label': form_label, 'technical_pass': True, 'profile': baseline_profile,
           'mouth_aperture': baseline_oral, 'wide_contact': baseline_wide}
snapshot = None

if form_label != 'source':
    planner_arguments = (dict(enumerate(points)), adjacency, allowed, locked, form_label)
    if lip_refit:
        previous = {i: Vector(move) for i, move in previous_lip_offsets.items()}
        raw, diagnostics = refit_tarin_lip_chin(*planner_arguments, previous, upper_lip_front_mm)
    else:
        raw, diagnostics = plan_tarin_lip_chin(*planner_arguments)
    moves = {i: Vector(move) for i, move in raw.items() if Vector(move).length > 1e-8}
    assert moves and moves.keys() <= allowed
    assert all(all(map(isfinite, move)) and move.length <= .003201
               and abs(move.x) <= .000701 and abs(move.z) <= .001601 for move in moves.values())
    key = build_shape(body, 'Tarin Vey defined lip volumes and continuous chin return', moves)
    try:
        bpy.context.view_layer.update()
        changed = measure_mesh(body)
        actual = changed[0]
        assert max((actual[i] - points[i] - move).length for i, move in moves.items()) < 7e-7
        aperture = oral_counts(changed[-1])
        wide = wide_contact_scan(changed[-1])
        overlap = sorted(geometrical_overlap(changed, range(len(points))) - old_self_overlap)
        new_contacts = {n: sorted(component_pairs(changed, geo) - old_contacts[n]) for n, geo in garments.items()}
        minimum = normal_alignment(points, actual, triangles, moves.keys())
        receipt = candidate_receipt()
        geometry = receipt['geometry']
        profile = measure_mouth_profile(changed, patch)
        checks = {
            'same_topology_and_protected_contact': changed[3] == faces
                and all(actual[i] == p for i, p in enumerate(points) if i not in moves),
            'preserved_closed_mouth': all(
                aperture[view]['area_mm2'] <= baseline_oral[view]['area_mm2'] + .050001
                and row['area_mm2'] <= baseline_wide[view]['area_mm2'] + .050001
                and row['max_column_gap_mm'] <= baseline_wide[view]['max_column_gap_mm'] + .050001
                for view, row in wide.items()
            ),
            'no_new_overlaps_or_sharp_folds': not overlap and minimum > .5,
            'no_new_contacts_with_collar_or_shirt': not any(new_contacts.values()),
            'exact_optics_and_visibility': receipt['optics'] == expected_optics
                and sight(changed[-1], source_eyes) == baseline_eye_view
                and sight(changed[-1], source_eyes, profile_scale=3, profile_only=True) == baseline_dense,
            'retained_materials_shape_keys_and_other_meshes': geometry['skin_finish'] == expected_skin
                and geometry['shape_keys'][:-1] == expected_geometry['shape_keys']
                and geometry['other_meshes'] == expected_geometry['other_meshes']
                and all(geometry['temple_uv'][n] == expected_uv[n] for n in ('uv_layer_sha256', 'packed_image_sha256')),
        }
        if lip_refit:
            checks['upper_lip_within_original_profile'] = all(
                y >= baseline_profile['profile_y_mm'][z] - .12
                for z, y in profile['profile_y_mm'].items() if 1585 <= z <= 1593
            )
        outcome = {'label': form_label, 'technical_pass': all(checks.values()), 'checks': checks,
                   'profile': profile, 'mouth_aperture': aperture,
                   'wide_contact': wide, 'minimum_normal_dot': minimum, 'new_overlap': overlap,
                   'new_garment_contacts': new_contacts, 'native_diagnostics': diagnostics,
                   'moves_mm': {i: millimetres(move) for i, move in sorted(moves.items())}}
        if selection:
            assert outcome['technical_pass'] and all(selection[k] == v for k, v in json.loads(json.dumps(outcome)).items())
            assert not Path(save_path).exists()
            snapshot = receipt
            bpy.ops.wm.save_as_mainfile(filepath=save_path, copy=True, compress=True)
        elif outcome['technical_pass']:
            outcome['renders'] = render_finish(form_label)
    finally:
        body.shape_key_remove(key)
        body.update_tag(refresh={'DATA'})
        bpy.context.view_layer.update()
assert candidate_receipt() == {'geometry': expected_geometry, 'optics': expected_optics}
with open(report_path, 'x') as stream:
    json.dump({'source_restored': True, 'variants': [outcome], 'candidate_snapshot': snapshot}, stream)
print('__ORCH_JSON__:' + json.dumps({'source_restored': True, 'technical_pass': outcome['technical_pass']}))
