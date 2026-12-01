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
        if palpebral_contour:
            sign = 1. if side == 'L' else -1.
            outline = [(sign * v.x * 1000., v.z * 1000.) for v in vertices]
            low, high = min(p[0] for p in outline), max(p[0] for p in outline)
            cuts = {}
            for ratio in (.05, .1, .2, .3, .4, .5, .6, .7, .8, .9, .95):
                x = low + ratio * (high - low)
                branch = [
                    a[1] + (x - a[0]) * (b[1] - a[1]) / (b[0] - a[0])
                    for a, b in zip(outline, outline[1:] + outline[:1], strict=True)
                    if min(a[0], b[0]) <= x < max(a[0], b[0])
                ]
                assert len(branch) == 2, (ratio, branch)
                cuts[str(ratio)] = {'upper_z_mm': max(branch), 'lower_z_mm': min(branch)}
            result[side].update(
                reference_x_sections=cuts,
                upper_crest_x_fraction=(max(outline, key=lambda p: p[1])[0] - low) / (high - low),
                outer_corner_z_mm=vertices[0].z * 1000.,
                inner_corner_z_mm=vertices[32].z * 1000.,
            )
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


def lost_profile_iris(changed):
    witnesses = {}
    for side, sign in (('L', 1), ('R', -1)):
        globe_points, globe_triangles, _, _, globe = source_eyes[side]
        spec = focus['face_side']
        target = Vector((sign * .0319, -.051, 1.655))
        offset = Vector(spec['offset'])
        offset.x *= sign
        origin = Vector(spec['target']) + offset
        direction = (target - origin).normalized()
        horizontal = direction.cross(Vector((0., 0., 1.))).normalized()
        vertical = horizontal.cross(direction).normalized()
        for x in range(-60, 61):
            for z in range(-38, 39):
                ray = (target - origin + (horizontal * x + vertical * z) * .00032).normalized()
                hit, _, tri, globe_depth = globe.ray_cast(origin, ray, 1.4)
                if hit is None:
                    continue
                prior_depth = baseline[-1].ray_cast(origin, ray, 1.4)[3]
                if prior_depth is not None and prior_depth <= globe_depth + .00002:
                    continue
                _, _, owner, depth = changed[-1].ray_cast(origin, ray, 1.4)
                if depth is None or depth > globe_depth + .00002:
                    continue
                a, b, c = (globe_points[i] for i in globe_triangles[tri])
                uv = barycentric_transform(hit, a, b, c, *eye_uv[side][tri])
                if hypot((uv.x - .5) * .036, (uv.y - .5) * .020) <= .00574:
                    face = changed[2][owner]
                    witnesses[(side, x, z)] = list(changed[3][face])
    return witnesses


def profile_trial(offsets, weights, fraction):
    revised = offsets.copy()
    for i, amount in weights.items():
        delta = offsets[i] * (1. - fraction * amount)
        if i in wet:
            point = seat_or_keep(registered[i][0], points[i], delta.x, delta.z)
            delta = point - points[i]
        revised[i] = delta
    return revised


def profile_penalty(evidence, sides):
    return sum(max(0, evidence[name]['samples'] - source_sight[name]['samples'] - 2)
               + 6 * max(0, source_sight[name]['iris'] - evidence[name]['iris']) for name in sides)


def lift_profile_lid(offsets, iris_ids, sides):
    slots = {(registered[i][1], registered[i][2]) for i in iris_ids if registered[i][2] in (5, 6)}
    weights = {}
    for side, columns in orbits.items():
        for col, rail in slots:
            for relative, weight in ((-2, .14), (-1, .45), (0, 1.), (1, .45), (2, .14)):
                row = columns[(col + relative) % 64]
                for r, scale in ((rail, 1.), (4, .28)):
                    i = row[r]
                    if i in offsets:
                        weights[i] = max(weight * scale, weights.get(i, 0.))
    tests = []
    for lift in (.16, .32, .48, .64):
        candidates = offsets | {
            i: offsets[i] + Vector((0., .00010, lift * .001)) * weight for i, weight in weights.items()
        }
        applied = apply_lid_offsets(candidates)
        sight_result = sight(applied[-1], source_eyes)
        score = profile_penalty(sight_result, sides)
        tests.append((score, lift, candidates, sight_result, weights))
        if score == 0:
            break
    return min(tests, key=lambda q: (q[0], q[1]))


def settle_profile(changed, offsets):
    history = []
    for _ in range(3):
        before = sight(changed[-1], source_eyes)
        sides = [side + '/side' for side in orbits]
        excess = any(before[name]['samples'] > source_sight[name]['samples'] + 2 for name in sides)
        missing_iris = iris_fit and any(before[name]['iris'] < source_sight[name]['iris'] for name in sides)
        if not (excess or missing_iris):
            break
        blocked = restored_profile_vertices(baseline, changed[-1]) if excess else set()
        witnesses = lost_profile_iris(changed) if missing_iris else {}
        iris_ids = {i for vertices in witnesses.values() for i in vertices} & offsets.keys()
        direct = ((blocked | iris_ids) & offsets.keys()) - wet
        direct = {i for i in direct if offsets[i].length > 1e-8}
        if not (direct or iris_ids):
            break
        halo = ({n for i in direct for n in adjacency[i]} & offsets.keys()) - direct - wet
        dry_weights = {i: .35 for i in halo} | {i: 1. for i in direct}
        groups = [dry_weights] if dry_weights else []
        if missing_iris:
            wet_columns = {(registered[i][0], registered[i][1]) for i in iris_ids & wet}
            if wet_columns:
                column_weights = dry_weights.copy()
                for side, col in wet_columns:
                    for relative, weight in ((-1, .35), (0, 1.), (1, .35)):
                        for i in orbits[side][(col + relative) % 64][2:9]:
                            if i in offsets:
                                column_weights[i] = max(weight, column_weights.get(i, 0.))
                groups.append(column_weights)
        if not groups:
            break
        prefit = offsets.copy()
        tests = []
        for weights in groups:
            for strength in (.35, .70, 1.):
                candidate = profile_trial(prefit, weights, strength)
                applied = apply_lid_offsets(candidate)
                evidence = sight(applied[-1], source_eyes)
                penalty = profile_penalty(evidence, sides)
                tests.append((penalty, strength, candidate, evidence, weights))
                if penalty == 0:
                    break
            if tests[-1][0] == 0:
                break
        best_penalty, amount, offsets, after, weights = min(
            tests, key=lambda q: (q[0], len(q[4].keys() & wet), q[1]),
        )
        lift = {}
        if profile_clearance and missing_iris and best_penalty:
            lifted_score, height, revised, evidence, raised = lift_profile_lid(prefit, iris_ids, sides)
            if lifted_score < best_penalty:
                offsets, after, weights = revised, evidence, raised
                lift = {'local_dry_lift_mm': height, 'local_dry_lift_vertices': sorted(raised)}
        history.append({
            'lateral_globe_samples_before': {side: before[side + '/side']['samples'] for side in orbits},
            'lateral_globe_samples_after': {side: after[side + '/side']['samples'] for side in orbits},
            'direct_profile_vertices': sorted(direct), 'feathered_neighbors': sorted(halo), 'selected_blend': amount,
        })
        if iris_fit:
            history[-1].update(
                lost_iris_rays=[{'side': side, 'pixel': [x, z], 'occluding_face_vertices': ids}
                                for (side, x, z), ids in witnesses.items()],
                moved_wet_vertices=sorted(weights.keys() & wet),
                profile_iris_before={name: before[name]['iris'] for name in sides},
                profile_iris_after={name: after[name]['iris'] for name in sides},
            )
        if lift:
            history[-1].update(lift)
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
            (not retain_rim and r in (7, 8) and (palpebral_contour or corner_column(c)))}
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
source_dense_profile = sight(surface, source_eyes, profile_scale=3, profile_only=True) if palpebral_density else {}
basis = body.data.shape_keys.reference_key
key = body.shape_key_add(name='Tarin Vey rebuilt upper and lower lid turns', from_mix=False)
key.relative_key = basis
key.value = 1.
inverse = body.matrix_world.to_3x3().inverted()
results = []
trials = (
    [('strength_068', .68), ('strength_064', .64), ('strength_060', .60), ('strength_056', .56)]
    if palpebral_balanced else [('moderate', .70), ('full', 1.)]
)
try:
    for label, strength in trials:
        if palpebral_contour:
            native_offsets, diagnostics = plan_tarin_palpebral_contour(
                dict(enumerate(points)), planner_rows, profiles, fit_contact, signed_globe, strength,
            )
        else:
            native_offsets, diagnostics = plan_tarin_lid_turn(
                dict(enumerate(points)), planner_rows, profiles, seat_or_keep, signed_globe, strength,
            )
        assert native_offsets and set(native_offsets) <= eligible
        offsets = {i: Vector(delta) for i, delta in native_offsets.items()}
        for i, delta in offsets.items():
            assert all(map(isfinite, delta)) and delta.length <= .003201, (i, delta)
            if i in wet:
                wet_limits = (.001451, .002301) if palpebral_contour else (.000651, .0014)
                assert hypot(delta.x, delta.z) <= wet_limits[0] and delta.length <= wet_limits[1], (i, delta)
        changed = apply_lid_offsets(offsets)
        adjustment = []
        if profile_turn:
            if initial_turn:
                assert {str(i): list(d * 1000.) for i, d in offsets.items()} == initial_turn[label]
            changed, offsets, adjustment = settle_profile(changed, offsets)
            assert all(d.length <= .003201 for d in offsets.values())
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
        height_tolerance_mm = .85 if palpebral_contour else .0501
        checks = {
            'mesh_and_non_sculpted_geometry_exact': changed[3] == faces and
                all(measured[i] == points[i] for i in ids if i not in offsets),
            'no_new_skin_or_attachment_intersections': not overlaps and not any(attachment_changes.values()),
            'no_new_dry_globe_intersections': not dry_changes and not any(eye_contacts.values()),
            'preserved_wet_contact': max(wet_errors.values(), default=0.) < .025,
            'same_orbital_readability': all(visibility.values()),
            'preserved_aperture_height_and_width': all(
                abs(row['opening_height_mm'] - source_lids[side]['opening_height_mm']) < height_tolerance_mm and
                .98 <= row['opening_width_mm'] / source_lids[side]['opening_width_mm'] <= 1.055
                for side, row in shape.items()
            ),
            'no_inverted_faces': alignment > .20,
            'same_shape_key_graph_and_skin_uv': skin == expected_skin and current_uv['body_shape_keys'][:-1] == source['shape_keys']
                and all(current_uv[n] == expected_uv[n] for n in ('packed_image_sha256', 'uv_layer_sha256')),
            'same_eyes_jaw_mouth_and_other_meshes': oral_counts(changed[-1]) == source['mouth_aperture']
                and all(bc.evaluated_mesh_fingerprint(scene.objects[n]) == v for n, v in source['other_meshes'].items()),
        }
        if palpebral_balanced:
            checks['preserves_the_preferred_taper'] = all(
                row['upper_crest_x_fraction'] < .46 and
                row['outer_corner_z_mm'] - source_lids[side]['outer_corner_z_mm'] >= .54
                for side, row in shape.items()
            )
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
        diagnostic_only = (
            palpebral_diagnostic and not checks['same_orbital_readability']
            and all(state for name, state in checks.items() if name != 'same_orbital_readability')
            and all(state for name, state in visibility.items() if not name.endswith('/side'))
        )
        if diagnostic_only:
            result['diagnostic_only'] = True
        if palpebral_density:
            result['dense_profile_diagnostic'] = sight(changed[-1], source_eyes, profile_scale=3, profile_only=True)
        elif result['technical_pass'] or diagnostic_only:
            result['renders'] = render_lid_turn(label)
        results.append(result)
        if palpebral_balanced and result['technical_pass']:
            break
finally:
    body.shape_key_remove(key)
    bpy.context.view_layer.update()
assert shape_key_fingerprint(body) == source['shape_keys'] and measure_mesh(body)[0] == points
source_result = {'label': 'source', 'technical_pass': True, 'visibility': source_sight, 'aperture_sections': source_lids}
if palpebral_density:
    source_result['dense_profile_diagnostic'] = source_dense_profile
else:
    source_result['renders'] = render_lid_turn('source')
results.insert(0, source_result)
with open(report_path, 'x') as stream:
    json.dump({
        'source_restored': True, 'eligible': len(eligible), 'fixed_wet_vertices': len(wet - eligible),
        'variants': results,
    }, stream)
print('__ORCH_JSON__:' + json.dumps({
    'source_restored': True, 'passing_variants': [row['label'] for row in results if row['technical_pass']],
}))
