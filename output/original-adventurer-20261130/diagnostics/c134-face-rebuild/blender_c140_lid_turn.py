from collections import defaultdict, deque
from hashlib import sha256
from math import hypot, isfinite
from pathlib import Path
from statistics import median

from mathutils import Vector
from mathutils.geometry import barycentric_transform


def corner_column(column):
    return min(column, 64 - column, abs(column - 32)) <= 5


def seat_or_keep(side, point, dx, dz):
    fitted = fit_contact(side, point, dx, dz)
    return fitted if fitted is not None else point.copy()


def lid_witnesses(mesh_points):
    result = {}
    for side, rows in orbits.items():
        contours = {}
        for c in (0, 8, 12, 16, 20, 24, 32, 40, 44, 48, 52, 56):
            row = rows[c]
            axis = Vector((profiles[side][c]['axis_xz'][0], 0., profiles[side][c]['axis_xz'][1]))
            rim = mesh_points[row[7]]
            contours[c] = {
                r: {'outward_mm': (mesh_points[row[r]] - rim).dot(axis) * 1000.,
                    'anterior_mm': (rim.y - mesh_points[row[r]].y) * 1000.}
                for r in (2, 3, 4, 5, 6)
            }
        vertices = [mesh_points[row[7]] for row in rows]
        result[side] = {
            'contours': contours,
            'lower_r6_mid_arc_median_width_mm': median(contours[c][6]['outward_mm'] for c in (44, 48, 52)),
            'upper_r5_mid_arc_median_anterior_mm': median(contours[c][5]['anterior_mm'] for c in (12, 16, 20)),
            'opening_width_mm': (max(p.x for p in vertices) - min(p.x for p in vertices)) * 1000.,
            'opening_height_mm': (max(p.z for p in vertices) - min(p.z for p in vertices)) * 1000.,
        }
    return result


def lid_visibility(after, baseline):
    status = {}
    for name, value in after.items():
        before = baseline[name]
        if name.endswith('/side'):
            accepted = (.80 * before['samples'] <= value['samples'] <= 1.07 * before['samples'] + 2 and
                        value['iris'] >= before['iris'])
        else:
            accepted = (.94 * before['samples'] <= value['samples'] <= 1.07 * before['samples'] + 2 and
                        value['iris'] >= .94 * before['iris'])
        status[name] = accepted and max(value['components'][1:], default=0) <= 3
    return status


def render_lid_turn(label):
    images = render_views(label)
    names = ('eye_corners', 'eyes_three_quarter')
    color = bt.render_standard_views(
        scene, render_dir, label + '_lookdev_detail', views=list(names), res=(672, 624), samples=12,
        mode='lookdev', focus_boxes={name: detail[name] for name in names},
        use_gpu=True, verify_framing=True, comparison_bounds=frame,
    )['renders']
    return images + [im | {'sha256': sha256(Path(im['path']).read_bytes()).hexdigest()} for im in color]


def apply_lid_offsets(offsets):
    for i, vertex in enumerate(key.data):
        vertex.co = basis.data[i].co + inverse @ offsets.get(i, Vector())
    body.update_tag(refresh={'DATA'})
    bpy.context.view_layer.update()
    return measure_mesh(body)


def settle_profile(changed, offsets):
    history = []
    for _ in range(3):
        before = sight(changed[-1], source_eyes)
        if all(before[side + '/side']['samples'] <= source_sight[side + '/side']['samples'] + 2 for side in orbits):
            break
        direct = (restored_profile_vertices(baseline, changed[-1]) & offsets.keys()) - wet
        direct = {i for i in direct if offsets[i].length > 1e-8}
        if not direct:
            break
        halo = ({n for i in direct for n in adjacency[i]} & offsets.keys()) - direct - wet
        weights = {}
        for i in halo:
            weights[i] = .35
        for i in direct:
            weights[i] = 1.
        prefit = offsets.copy()
        tests = []
        for strength in (.35, .70, 1.):
            candidate = prefit | {i: prefit[i] * (1. - strength * amount) for i, amount in weights.items()}
            applied = apply_lid_offsets(candidate)
            evidence = sight(applied[-1], source_eyes)
            sides = [side + '/side' for side in orbits]
            penalty = sum(max(0, evidence[name]['samples'] - source_sight[name]['samples'] - 2)
                          + 6 * max(0, source_sight[name]['iris'] - evidence[name]['iris']) for name in sides)
            tests.append((penalty, strength, candidate, evidence))
            if penalty == 0:
                break
        _, amount, offsets, after = min(tests, key=lambda q: (q[0], q[1]))
        history.append({
            'lateral_globe_samples_before': {side: before[side + '/side']['samples'] for side in orbits},
            'lateral_globe_samples_after': {side: after[side + '/side']['samples'] for side in orbits},
            'direct_profile_vertices': sorted(direct), 'feathered_neighbors': sorted(halo), 'selected_blend': amount,
        })
        changed = apply_lid_offsets(offsets)
    return changed, offsets, history


body = scene.objects['SM_BaseBody']
source = ear_foundation_snapshot(scene)
assert source == expected_geometry and temple_uv_snapshot(scene) == expected_uv
assert skin_finish_snapshot(scene, expected_skin) == expected_skin
baseline = measure_mesh(body)
points, triangles, _, faces, surface = baseline
assert len(points) == 13099 and len(faces) == 14398
ids = range(len(points))
orbits = {side: [rows[profiles[side][c]['native_column']] for c in range(64)] for side, rows in orbits.items()}
for side, rows in orbits.items():
    assert all(list(points[row[7]] * 1000.) == profiles[side][c]['rim_xyz_mm'] for c, row in enumerate(rows))
    assert points[rows[16][7]].z > points[rows[48][7]].z
# Three outer R0 slots were removed by a previous topology repair. The
# planner reads whole rows, so supply R1 at those unused R0 positions.
assert sum(row[0] is None for rows in orbits.values() for row in rows) == 3
assert all(None not in row[1:] for rows in orbits.values() for row in rows)
planner_rows = {side: [[row[1] if row[0] is None else row[0], *row[1:]] for row in rows]
                for side, rows in orbits.items()}
registered = {i: (side, c, r) for side, rows in orbits.items()
              for c, row in enumerate(rows) for r, i in enumerate(row) if i is not None}
wet = {i for i, (_, _, r) in registered.items() if r >= 7}
eligible = {i for i, (_, c, r) in registered.items() if 2 <= r <= 6 or
            (not retain_rim and r in (7, 8) and corner_column(c))}
assert len(registered) == 1661 and len(wet) == 768
eyes = {side: scene.objects['SM_Eye_Seated_' + side] for side in orbits}
source_eyes = {side: measure_mesh(obj) for side, obj in eyes.items()}
eye_uv = {side: triangle_texture_coordinates(obj, source_eyes[side][1]) for side, obj in eyes.items()}
parts = {name: measure_mesh(scene.objects[name]) for name in source['other_meshes']
         if name.startswith(('SM_Brow_', 'SM_Ear_', 'SM_Hair_'))}
source_parts = {name: component_pairs(baseline, sample) for name, sample in parts.items()}
source_eye_pairs = {side: component_pairs(baseline, sample) for side, sample in source_eyes.items()}
source_crossings = geometrical_overlap(baseline, ids)
adjacency = defaultdict(set)
if profile_turn:
    for face in faces:
        for a, b in zip(face, face[1:] + face[:1], strict=True):
            adjacency[a].add(b)
            adjacency[b].add(a)
clearances = {i: signed_globe(registered[i][0], points[i]) for i in eligible}
focus = bc.face_focus_boxes(scene)
frame = {'min': [-.537, -.2685, 0.], 'max': [.537, .2685, 1.79],
         'center': [0., 0., .895], 'size': [1.074, .537, 1.79]}
detail = LID_TURN_DETAIL_CAMERAS
source_sight = sight(surface, source_eyes)
source_lids = lid_witnesses(points)
basis = body.data.shape_keys.reference_key
key = body.shape_key_add(name='Tarin Vey rebuilt upper and lower lid turns', from_mix=False)
key.relative_key = basis
key.value = 1.
inverse = body.matrix_world.to_3x3().inverted()
results = []
try:
    for label, strength in (('moderate', .70), ('full', 1.)):
        native_offsets, diagnostics = plan_tarin_lid_turn(
            dict(enumerate(points)), planner_rows, profiles, seat_or_keep, signed_globe, strength,
        )
        assert native_offsets and set(native_offsets) <= eligible
        offsets = {i: Vector(delta) for i, delta in native_offsets.items()}
        for i, delta in offsets.items():
            assert all(map(isfinite, delta)) and delta.length <= .003201, (i, delta)
            if i in wet:
                assert hypot(delta.x, delta.z) <= .000651 and delta.length <= .0014, (i, delta)
        changed = apply_lid_offsets(offsets)
        adjustment = []
        if profile_turn:
            if initial_turn:
                assert {str(i): list(d * 1000.) for i, d in offsets.items()} == initial_turn[label]
            changed, offsets, adjustment = settle_profile(changed, offsets)
        measured = changed[0]
        assert max((after - before - offsets.get(i, Vector())).length
                   for i, (after, before) in enumerate(zip(measured, points, strict=True))) < 7e-7
        signed_after = {i: signed_globe(registered[i][0], measured[i]) for i in offsets}
        wet_errors = {i: abs(signed_after[i] - clearances[i]) * 1000. for i in offsets if i in wet}
        dry_changes = {i: [clearances[i] * 1000., signed_after[i] * 1000.] for i in offsets
                       if i not in wet and signed_after[i] < min(-.00005, clearances[i] - .000075)}
        eye_contacts = {}
        for side, sample in source_eyes.items():
            pairs = component_pairs(changed, sample) - source_eye_pairs[side]
            eye_contacts[side] = sorted((f, e) for f, e in pairs if set(faces[f]).isdisjoint(wet))
        attachment_changes = {name: sorted(component_pairs(changed, sample) - source_parts[name])
                              for name, sample in parts.items()}
        overlaps = sorted(geometrical_overlap(changed, ids) - source_crossings)
        result_sight = sight(changed[-1], source_eyes)
        visibility = lid_visibility(result_sight, source_sight)
        shape = lid_witnesses(measured)
        alignment = normal_alignment(points, measured, triangles, offsets)
        current_uv = temple_uv_snapshot(scene)
        skin = skin_finish_snapshot(scene, expected_skin)
        checks = {
            'mesh_and_non_sculpted_geometry_exact': changed[3] == faces and
                all(measured[i] == points[i] for i in ids if i not in offsets),
            'no_new_skin_or_attachment_intersections': not overlaps and not any(attachment_changes.values()),
            'no_new_dry_globe_intersections': not dry_changes and not any(eye_contacts.values()),
            'preserved_wet_contact': max(wet_errors.values(), default=0.) < .025,
            'same_orbital_readability': all(visibility.values()),
            'preserved_aperture_height_and_width': all(
                abs(row['opening_height_mm'] - source_lids[side]['opening_height_mm']) < .0501 and
                .98 <= row['opening_width_mm'] / source_lids[side]['opening_width_mm'] <= 1.055
                for side, row in shape.items()
            ),
            'no_inverted_faces': alignment > .20,
            'same_shape_key_graph_and_skin_uv': skin == expected_skin and current_uv['body_shape_keys'][:-1] == source['shape_keys']
                and all(current_uv[n] == expected_uv[n] for n in ('packed_image_sha256', 'uv_layer_sha256')),
            'same_eyes_jaw_mouth_and_other_meshes': oral_counts(changed[-1]) == source['mouth_aperture']
                and all(bc.evaluated_mesh_fingerprint(scene.objects[n]) == v for n, v in source['other_meshes'].items()),
        }
        result = {
            'label': label, 'strength': strength, 'technical_pass': all(checks.values()), 'checks': checks,
            'aperture_sections': shape, 'visibility': result_sight, 'visibility_checks': visibility,
            'max_wet_contact_error_mm': max(wet_errors.values(), default=0.),
            'minimum_normal_alignment': alignment, 'new_dry_globe_penetrations_mm': dry_changes,
            'new_dry_face_globe_contacts': eye_contacts, 'new_skin_overlaps': overlaps,
            'new_part_contacts': {name: pairs for name, pairs in attachment_changes.items() if pairs},
            'offsets_mm': {i: list(d * 1000.) for i, d in offsets.items()}, 'native_diagnostics': diagnostics,
        }
        if profile_turn:
            result['profile_adjustments'] = adjustment
        if result['technical_pass']:
            result['renders'] = render_lid_turn(label)
        results.append(result)
finally:
    body.shape_key_remove(key)
    bpy.context.view_layer.update()
assert shape_key_fingerprint(body) == source['shape_keys'] and measure_mesh(body)[0] == points
results.insert(0, {
    'label': 'source', 'technical_pass': True, 'visibility': source_sight, 'aperture_sections': source_lids,
    'renders': render_lid_turn('source'),
})
with open(report_path, 'x') as stream:
    json.dump({
        'source_restored': True, 'eligible': len(eligible), 'fixed_wet_vertices': len(wet - eligible),
        'variants': results,
    }, stream)
print('__ORCH_JSON__:' + json.dumps({
    'source_restored': True, 'passing_variants': [row['label'] for row in results if row['technical_pass']],
}))
