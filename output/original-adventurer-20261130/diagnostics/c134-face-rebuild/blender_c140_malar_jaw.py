from collections import defaultdict, deque
from hashlib import sha256
from heapq import heappop, heappush
from math import cos, degrees, hypot, isfinite, radians, sin
from pathlib import Path
from statistics import median

from mathutils import Vector
from mathutils.geometry import barycentric_transform


def area_witnesses(charts, baseline):
    windows = {
        'malar_apex': ('48', -12, 12, 1632, 1638),
        'cheek_shoulder': ('48', -12, 18, 1602, 1623),
        'front_lower_cheek': ('0', 30, 57, 1587, 1608),
        'jaw_turn': ('90', -36, 9, 1557, 1578),
    }
    output = {}
    for side in charts:
        output[side] = {}
        for name, (angle, u_min, u_max, z_min, z_max) in windows.items():
            window, change, normal_step = {}, [], []
            for ij, row in charts[side][angle].items():
                u, z = map(int, ij.split(','))
                if u_min <= u <= u_max and z_min <= z <= z_max and ij in baseline[side][angle]:
                    window[u, z] = row
                    change.append(row['depth_mm'] - baseline[side][angle][ij]['depth_mm'])
            for (u, z), row in window.items():
                normal = Vector(row['normal'])
                for sample in ((u, z + 3), (u + 3, z)):
                    if sample in window:
                        point = Vector(window[sample]['normal'])
                        normal_step.append(degrees(normal.angle(point, 0.)))
            output[side][name] = {
                'matched_samples': len(change),
                'median_signed_depth_change_mm': median(change),
                'median_abs_depth_change_mm': median(map(abs, change)),
                'max_abs_depth_change_mm': max(map(abs, change)),
                'normal_step_p90_degrees': sorted(normal_step)[int(.9 * (len(normal_step) - 1))],
            }
    return output


def feature_normal_steps(tree):
    output = {}
    camera = MALAR_JAW_CAMERAS['mandible_profile']
    for side, patches in fold_trace.items():
        origin = Vector(camera['target']) + Vector(camera['offset'])
        origin.x *= 1. if side == 'L' else -1.
        output[side] = {}
        for name, rays in patches.items():
            normals = {}
            for ray in rays:
                direction = (Vector(ray['world_mm']) * .001 - origin).normalized()
                _, normal, _, _ = tree.ray_cast(origin, direction, 1.2)
                if normal is not None:
                    normals[tuple(ray['xy_px'])] = normal
            angles = [
                degrees(normal.angle(normals[neighbor], 0.))
                for (x, y), normal in normals.items() for neighbor in ((x + 1, y), (x, y + 1))
                if neighbor in normals
            ]
            output[side][name] = {
                'rays': len(normals), 'worst_step_degrees': max(angles),
                'mean_step_degrees': sum(angles) / len(angles),
            }
    return output


body = scene.objects['SM_BaseBody']
source = ear_foundation_snapshot(scene)
assert source == expected_geometry and temple_uv_snapshot(scene) == expected_uv
assert skin_finish_snapshot(scene, expected_skin) == expected_skin
original = measure_mesh(body)
points, triangles, _, faces, surface = original
assert len(points) == len(body.data.vertices) == 13099
all_ids = range(len(points))
eyes = {side: measure_mesh(scene.objects['SM_Eye_Seated_' + side]) for side in orbits}
eye_uv = {side: triangle_texture_coordinates(scene.objects['SM_Eye_Seated_' + side], sample[1])
          for side, sample in eyes.items()}
part_prefixes = ('SM_Brow_', 'SM_Ear_', 'SM_Eye_', 'SM_Hair_', 'SM_Collar_', 'SM_Top_WoolShirt')
parts = {name: measure_mesh(scene.objects[name]) for name in source['other_meshes'] if name.startswith(part_prefixes)}
source_pairs = {name: component_pairs(original, sample) for name, sample in parts.items()}
source_overlaps = geometrical_overlap(original, all_ids)
orbital_ids = {i for rows in orbits.values() for row in rows for i in row if i is not None}
pinned = set(orbital_ids)
pinned.update(i for pairs in source_pairs.values() for face, _ in pairs for i in faces[face])
pinned.update(i for i, (x, y, z) in enumerate(points)
              if abs(x) <= .022 or (abs(x) <= .030 and y < -.060 and 1.566 < z < 1.600)
              or (abs(x) <= .036 and z < 1.553) or (z > 1.617 and y > -.006))
sight_directions = [Vector((dx, 1., 0.)).normalized() for dx in (0., -.62, .62, -1.7, 1.7, -4., 4.)]
if fold_trace:
    sight_directions.extend((Vector((-1., 0., 0.)), Vector((1., 0., 0.))))
    allowed = {i for i, (x, y, z) in enumerate(points)
               if i not in pinned and .042 < abs(x) < .076 and -.009 < y < .044 and 1.540 < z < 1.602
               and visible(points, i, surface)}
    assert {10086, 10087, 9247, 9248} <= allowed, (len(allowed), {10086, 10087, 9247, 9248} - allowed)
else:
    allowed = {i for i, (x, y, z) in enumerate(points)
               if i not in pinned and .022 < abs(x) < .074 and -.082 < y < .029 and 1.540 < z < 1.648
               and visible(points, i, surface)}
    assert len(allowed) > 360, len(allowed)
adjacency = defaultdict(set)
for face in faces:
    for a, b in zip(face, face[1:] + face[:1], strict=True):
        adjacency[a].add(b)
        adjacency[b].add(a)
ramp_m = .0035
distance = boundary_distances(points, allowed, adjacency, ramp_m)
focus = bc.face_focus_boxes(scene)
frame = {'min': [-.537, -.2685, 0.], 'max': [.537, .2685, 1.79],
         'center': [0., 0., .895], 'size': [1.074, .537, 1.79]}
detail = dict(MALAR_JAW_CAMERAS)
if fold_trace:
    for view in ('profile', 'three_quarter'):
        camera = detail['mandible_' + view]
        detail['mandible_other_' + view] = {
            name: ([-value[0], *value[1:]] if name in ('target', 'offset') else value)
            for name, value in camera.items()
        }
source_charts = sample_cheek_charts(surface)
source_eyes = sight(surface, eyes)
source_witnesses = area_witnesses(source_charts, source_charts)
source_stations = stations(surface)
source_fold = feature_normal_steps(surface) if fold_trace else {}
shape_name = 'Tarin Vey faired rear mandibular fold' if fold_trace else 'Tarin Vey malar-to-mandible structure'
key = body.shape_key_add(name=shape_name, from_mix=False)
basis = body.data.shape_keys.reference_key
key.relative_key = basis
key.value = 1.
inverse = body.matrix_world.to_3x3().inverted()
results = []
candidate_snapshot = None
trials = [(selection['label'], selection['strength'])] if selection else [('moderate', .72), ('full', 1.)]
try:
    for label, strength in trials:
        if fold_trace:
            raw, diagnostics = plan_tarin_jaw_fold(dict(enumerate(points)), allowed, pinned, strength)
        else:
            raw, diagnostics = plan_tarin_malar_jaw(dict(enumerate(points)), allowed, pinned, strength)
        assert raw and set(raw) <= allowed and set(raw).isdisjoint(pinned)
        offsets = {i: Vector(values) for i, values in raw.items()}
        assert all(all(map(isfinite, d)) and d.length <= .006401 and hypot(d.x, d.z) <= .004101
                   for d in offsets.values())
        moves = {}
        for i, delta in offsets.items():
            t = min(1., distance.get(i, ramp_m) / ramp_m)
            moves[i] = delta * (t * t * (3. - 2. * t))
        for i, vertex in enumerate(key.data):
            vertex.co = basis.data[i].co + inverse @ moves.get(i, Vector())
        body.update_tag(refresh={'DATA'})
        bpy.context.view_layer.update()

        evaluated = measure_mesh(body)
        measured = evaluated[0]
        assert max((after - before - moves.get(i, Vector())).length
                   for i, (after, before) in enumerate(zip(measured, points, strict=True))) < 7e-7
        overlaps = sorted(geometrical_overlap(evaluated, all_ids) - source_overlaps)
        new_components = {name: sorted(component_pairs(evaluated, sample) - source_pairs[name])
                          for name, sample in parts.items()}
        visibility = sight(evaluated[-1], eyes)
        aperture = oral_counts(evaluated[-1])
        chart_stats = area_witnesses(sample_cheek_charts(evaluated[-1]), source_charts)
        point_stations = stations(evaluated[-1])
        alignment = normal_alignment(points, measured, triangles, moves)
        uv = temple_uv_snapshot(scene)
        skin = skin_finish_snapshot(scene, expected_skin)
        checks = {
            'same_mesh_and_protected_vertices_exact': evaluated[3] == faces and
                all(measured[i] == points[i] for i in all_ids if i not in moves),
            'no_new_self_or_secondary_mesh_intersections': not overlaps and not any(new_components.values()),
            'no_flipped_triangles': alignment > .20,
            'mouth_contact_eyes_and_nose_exact': aperture == source['mouth_aperture'] and visibility == source_eyes
                and point_stations['nose'] == source_stations['nose'],
            'skin_uv_and_existing_keys_exact': skin == expected_skin and uv['body_shape_keys'][:-1] == source['shape_keys']
                and all(uv[k] == expected_uv[k] for k in ('uv_layer_sha256', 'packed_image_sha256')),
            'other_meshes_exact': all(bc.evaluated_mesh_fingerprint(scene.objects[n]) == s
                                      for n, s in source['other_meshes'].items()),
        }
        result = {
            'label': label, 'strength': strength, 'technical_pass': all(checks.values()), 'checks': checks,
            'moved_vertices': sum(d.length > 1e-8 for d in moves.values()),
            'moved_over_one_mm': sum(d.length > .001 for d in moves.values()),
            'max_displacement_mm': max(d.length for d in moves.values()) * 1000.,
            'max_transverse_displacement_mm': max(hypot(d.x, d.z) for d in moves.values()) * 1000.,
            'minimum_normal_alignment': alignment, 'geometry_witnesses': chart_stats,
            'mouth_aperture': aperture, 'visibility': visibility, 'new_overlap': overlaps,
            'new_component_pairs': {n: v for n, v in new_components.items() if v},
            'overlap_vertex_positions_mm': {i: list(points[i] * 1000.) for pair in overlaps for face in pair for i in face},
            'offsets_mm': {i: list(d * 1000.) for i, d in moves.items()}, 'native_diagnostics': diagnostics,
        }
        if fold_trace:
            result['profile_fold_witnesses'] = feature_normal_steps(evaluated[-1])
        if selection:
            replay = json.loads(json.dumps(result))
            assert result['technical_pass'] and all(selection[name] == value for name, value in replay.items())
            candidate_snapshot = ear_foundation_snapshot(scene)
            candidate_snapshot['temple_uv'] = uv
            candidate_snapshot['skin_finish'] = skin
            assert not Path(save_path).exists()
            bpy.ops.wm.save_as_mainfile(filepath=save_path, copy=True, compress=True)
        elif result['technical_pass']:
            result['renders'] = render_views(label)
        results.append(result)
finally:
    body.shape_key_remove(key)
    bpy.context.view_layer.update()
assert shape_key_fingerprint(body) == source['shape_keys'] and measure_mesh(body)[0] == points
if not selection:
    results.insert(0, {
        'label': 'source', 'technical_pass': True, 'geometry_witnesses': source_witnesses,
        'mouth_aperture': source['mouth_aperture'], 'visibility': source_eyes, 'renders': render_views('source'),
    })
    if fold_trace:
        results[0]['profile_fold_witnesses'] = source_fold
with open(report_path, 'x') as stream:
    json.dump({
        'source_restored': True, 'eligible': len(allowed), 'pinned': len(pinned), 'frozen_orbital_vertices': len(orbital_ids),
        'candidate_snapshot': candidate_snapshot, 'variants': results,
    }, stream)
print('__ORCH_JSON__:' + json.dumps({
    'source_restored': True, 'passing_variants': [row['label'] for row in results if row['technical_pass']],
}))
