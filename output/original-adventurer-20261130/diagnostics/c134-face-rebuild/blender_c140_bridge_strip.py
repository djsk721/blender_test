import bmesh
from collections import Counter, defaultdict, deque
from hashlib import sha256
from math import cos, degrees, hypot, isfinite, radians, sin
from pathlib import Path

from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import barycentric_transform


def split_polygon(old, matching, triangle_rows):
    children = list(triangle_rows)
    for edge, midpoint in matching.items():
        next_children = []
        did_split = False
        for a, b, c in children:
            if set(edge) <= {a, b, c}:
                for start, end, opposite in ((a, b, c), (b, c, a), (c, a, b)):
                    if tuple(sorted((start, end))) == edge:
                        next_children.extend(((start, midpoint, opposite), (midpoint, end, opposite)))
                        did_split = True
                        break
            else:
                next_children.append((a, b, c))
        assert did_split, (old, edge, triangle_rows)
        children = next_children
    return children


def original_face_owner(faces, vertex_ids, parents, unchanged, family):
    result = {}
    for index, face in enumerate(faces):
        labels = tuple(vertex_ids[i] for i in face)
        key = tuple(sorted(labels))
        if key in unchanged:
            result[index] = unchanged[key]
            continue
        old_vertices = {corner for i in labels for corner in parents.get(i, (i,))}
        owners = [face_id for face_id, vertices in family.items() if old_vertices <= vertices]
        assert len(owners) == 1, (index, labels, owners)
        result[index] = owners[0]
    return result


def source_face_crossings(sample, original_faces, remap):
    _, _, face_ids, _, tree = sample
    owners = [remap[f] for f in face_ids]
    return {tuple(sorted((owners[a], owners[b]))) for a, b in tree.overlap(tree)
            if owners[a] != owners[b] and original_faces[owners[a]].isdisjoint(original_faces[owners[b]])}


def bridge_line_deltas(before, after):
    per_view = {}
    for yaw in (0, -32, 32, 80, -80):
        angle = radians(yaw)
        outward = Vector((sin(angle), -cos(angle), 0.))
        across = Vector((cos(angle), sin(angle), 0.))
        deviations = []
        missed = 0
        for z in range(1635, 1649):
            for u in range(-18, 19):
                origin = outward * .25 + across * (u * .001) + Vector((0., 0., z * .001))
                a, b = (tree.ray_cast(origin, -outward, .33)[0] for tree in (before, after))
                if (a is None) != (b is None):
                    missed += 1
                if a is not None and b is not None:
                    deviations.append((a - b).length * 1000.)
        per_view[yaw] = {'compared_hits': len(deviations), 'changed_coverage_rays': missed,
                         'max_difference_mm': max(deviations, default=0.)}
    return per_view


def bridge_shape_witness(sample):
    profile = midface_profile(sample)
    values = {z: row['xyz_mm'][1] for z, row in profile.items()}
    ordered = [values[i / 2] for i in range(3266, 3321)]
    slopes = [2 * (b - a) for a, b in zip(ordered, ordered[1:])]
    return {'nasal_depth_mm': values, 'maximum_dorsal_slope': max(map(abs, slopes)),
            'maximum_dorsal_slope_change': max(abs(b - a) for a, b in zip(slopes, slopes[1:]))}


def corner_normals(obj):
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    try:
        assert len(mesh.loops) == len(obj.data.loops)
        assert all(a.vertex_index == b.vertex_index for a, b in zip(mesh.loops, obj.data.loops, strict=True))
        return [row.vector.copy() for row in mesh.corner_normals]
    finally:
        evaluated.to_mesh_clear()


def apply_corner_normals(obj, normals):
    obj.data.normals_split_custom_set(normals)
    obj.data.update()
    obj.update_tag(refresh={'DATA'})
    bpy.context.view_layer.update()
    return corner_normals(obj)


def bridge_reference_normals(original, old_normals, clone, remap, parents, scope):
    reference = {}
    for face in clone.polygons:
        parent = original.polygons[remap[face.index]]
        corners = {original.loops[i].vertex_index: old_normals[i] for i in parent.loop_indices}
        for index in face.loop_indices:
            vertex = clone.loops[index].vertex_index
            if vertex in scope or original.has_custom_normals:
                a, b = parents.get(vertex, (vertex, vertex))
                reference[index] = (corners[a] + corners[b]).normalized()
    return reference


def fit_bridge_normals(obj, goal, initial):
    def errors(normals):
        distances = [degrees(normals[i].angle(target)) for i, target in goal.items()]
        return max(distances), sum(distances) / len(distances)

    proposed = [goal.get(i, Vector()) for i in range(len(initial))]
    observed = apply_corner_normals(obj, proposed)
    before = errors(initial)
    best = errors(observed)
    best_proposal = proposed.copy()
    for _ in range(8):
        if best[0] < .32:
            break
        for i, target in goal.items():
            halfway = observed[i].lerp(target, .5).normalized()
            proposed[i] = observed[i].rotation_difference(halfway) @ proposed[i]
        observed = apply_corner_normals(obj, proposed)
        candidate = errors(observed)
        if candidate < best:
            best, best_proposal = candidate, proposed.copy()
    after = errors(apply_corner_normals(obj, best_proposal))
    return {'control_corners': len(goal), 'raw_maximum_error_degrees': before[0],
            'fitted_maximum_error_degrees': after[0], 'raw_mean_error_degrees': before[1],
            'fitted_mean_error_degrees': after[1], 'maximum_and_mean_errors_reduced': all(
                fitted <= raw + .01 for fitted, raw in zip(after, before, strict=True)
            )}


body = scene.objects['SM_BaseBody']
eyes = {s: scene.objects['SM_Eye_Seated_' + s] for s in orbits}
baseline = candidate_receipt()
assert baseline == {'geometry': expected_geometry, 'optics': expected_optics}
original = body.data
baseline_normals = corner_normals(body) if normal_fit else []
original_sample = measure_mesh(body)
points, original_triangles, source_owners, faces, baseline_tree = original_sample
source_metadata = vertex_state(original)
source_keys = shape_key_fingerprint(body)
key_metadata = [{k: v for k, v in row.items() if k != 'coordinates_sha256'} for row in source_keys]
chosen_faces = (5025, 5026, 5863, 5864)
assert all(list(faces[i]) == bridge_faces[i]['vertices'] for i in chosen_faces)
old_triangles = {i: [] for i in chosen_faces}
for tri, owner in zip(original_triangles, source_owners, strict=True):
    if owner in old_triangles:
        old_triangles[owner].append(tri)
assert all([list(t) for t in old_triangles[i]] == bridge_faces[i]['triangles'] for i in chosen_faces)
roles = {'center': (10340, 10341), 'left_rail': (8719, 9134), 'right_rail': (9558, 9973),
         'left_diagonal': (9134, 10341), 'right_diagonal': (9973, 10341)}
controls = {role: {'id': len(points) + index, 'parents': edge}
            for index, (role, edge) in enumerate(roles.items())}
parents = {row['id']: row['parents'] for row in controls.values()}
assert not set().union(*map(set, parents.values())).intersection(
    i for rows in orbits.values() for row in rows for i in row
)
old_polygons = {i: source_face_data(original, original.polygons[i]) for i in chosen_faces}
affected = {i: {edge: j for j, edge in parents.items() if any(set(edge) <= set(t) for t in old_triangles[i])}
            for i in chosen_faces}
assert all(affected.values()) and {j for row in affected.values() for j in row.values()} == parents.keys()
original_faces = [set(face) for face in faces]
untouched = {tuple(sorted(face)): i for i, face in enumerate(faces) if i not in affected}
source_signature = Counter(polygon_signature(source_face_data(original, original.polygons[i]))
                           for i in untouched.values())
baseline_crossings = source_face_crossings(original_sample, original_faces, list(range(len(faces))))
source_eyes = {side: measure_mesh(obj) for side, obj in eyes.items()}
eye_uv = {side: triangle_texture_coordinates(eyes[side], sample[1]) for side, sample in source_eyes.items()}
focus = bc.face_focus_boxes(scene)
detail = MIDFACE_CAMERAS
frame = {'min': [-.537, -.2685, 0.], 'max': [.537, .2685, 1.79],
         'center': [0., 0., .895], 'size': [1.074, .537, 1.79]}
visibility = sight(baseline_tree, source_eyes)
dense = sight(baseline_tree, source_eyes, profile_scale=3, profile_only=True)
bridge_before = bridge_shape_witness(original_sample)
clone, ids = update_mesh_with_support(original, affected, parents, old_polygons, old_triangles, key_metadata)
clone.name = 'Tarin body with lower nasal bridge controls'
assert ids == list(range(len(points) + len(parents))), 'Native vertex IDs changed order'
expected_children = sum(len(split_polygon(old_polygons[i]['verts'], affected[i], old_triangles[i])) for i in affected)
expected_face_count = len(faces) - len(affected) + expected_children
study = []
snapshot = None
try:
    body.data = clone
    bpy.context.view_layer.update()
    neutral = measure_mesh(body)
    neutral_points, neutral_tris, _, neutral_faces, neutral_tree = neutral
    assert len(neutral_faces) == expected_face_count
    assert neutral_points[:len(points)] == points
    state = vertex_state(clone)
    assert all(state[name][:len(points)] == source_metadata[name] for name in ('coordinates', 'deforms'))
    assert all(state[name] == value for name, value in source_metadata.items() if name not in ('coordinates', 'deforms'))
    for i, (a, b) in parents.items():
        assert (neutral_points[i] - points[a].lerp(points[b], .5)).length < 7e-7
        left, right = dict(source_metadata['deforms'][a]), dict(source_metadata['deforms'][b])
        blend = dict(state['deforms'][i])
        assert blend.keys() == left.keys() | right.keys()
        assert all(abs(w - .5 * (left.get(g, 0.) + right.get(g, 0.))) < 1e-7 for g, w in blend.items())
    assert [{k: v for k, v in row.items() if k != 'coordinates_sha256'}
            for row in shape_key_fingerprint(body)] == key_metadata
    for old, new in zip(original.shape_keys.key_blocks, clone.shape_keys.key_blocks, strict=True):
        assert all(tuple(old.data[i].co) == tuple(new.data[i].co) for i in range(len(points)))
        assert all((new.data[i].co - old.data[a].co.lerp(old.data[b].co, .5)).length < 1e-7
                   for i, (a, b) in parents.items())
    signature = Counter(polygon_signature(source_face_data(clone, face)) for face in clone.polygons)
    assert not source_signature - signature
    remap = original_face_owner(neutral_faces, ids, parents, untouched, {i: original_faces[i] for i in affected})
    mapped_faces = defaultdict(list)
    for i, old_index in remap.items():
        if old_index in affected:
            mapped_faces[old_index].append(i)
    for old_index, children in mapped_faces.items():
        parent = old_polygons[old_index]
        for child in children:
            p = source_face_data(clone, clone.polygons[child])
            assert p['material'] == parent['material'] and p['smooth'] == parent['smooth']
            for name, child_uvs in p['uv'].items():
                old_uvs = parent['uv'][name]
                for i, uv in child_uvs.items():
                    a, b = parents.get(i, (i, i))
                    assert all(abs(value - .5 * (u + v)) < 1e-7
                               for value, u, v in zip(uv, old_uvs[a], old_uvs[b], strict=True))
    topology = {
        'source_vertices': len(points), 'retopologized_vertices': len(neutral_points),
        'source_polygons': len(faces), 'retopologized_polygons': len(neutral_faces),
        'subdivided_source_faces': list(chosen_faces), 'preserved_original_shape_keys': len(source_keys),
        'verified_untouched_face_count': sum(source_signature.values()), 'controls': controls,
        'neutral_surface_probe': bridge_line_deltas(baseline_tree, neutral_tree),
    }
    assert source_face_crossings(neutral, original_faces, remap) == baseline_crossings
    assert all(row['changed_coverage_rays'] == 0 and row['max_difference_mm'] < .002
               for row in topology['neutral_surface_probe'].values())
    assert sight(neutral_tree, source_eyes) == visibility
    assert sight(neutral_tree, source_eyes, profile_scale=3, profile_only=True) == dense
    assert oral_counts(neutral_tree) == expected_geometry['mouth_aperture']
    if normal_fit:
        scope = set(parents) | set().union(*(original_faces[i] for i in affected))
        reference = bridge_reference_normals(original, baseline_normals, clone, remap, parents, scope)
        auto = [Vector()] * len(clone.loops)
        neutral_auto = apply_corner_normals(body, auto)
        topology['neutral_normal_transfer'] = fit_bridge_normals(body, reference, neutral_auto)
        assert topology['neutral_normal_transfer']['maximum_and_mean_errors_reduced'], topology['neutral_normal_transfer']
    if not selection and active_variant in ('', 'neutral'):
        study.append({'label': 'neutral', 'technical_pass': True, 'renders': render_finish('neutral'),
                      'bridge': bridge_shape_witness(neutral)})
    if selection.get('label') == 'neutral':
        outcome = {'label': 'neutral', 'technical_pass': True, 'bridge': bridge_shape_witness(neutral)}
        assert all(selection[k] == v for k, v in json.loads(json.dumps(outcome)).items())
        assert not Path(save_path).exists()
        snapshot = candidate_receipt()
        bpy.ops.wm.save_as_mainfile(filepath=save_path, copy=True, compress=True)
        study.append(outcome)
        trials = ()
    else:
        if selection:
            trials = (selection['label'],)
        elif active_variant:
            trials = () if active_variant == 'neutral' else (active_variant,)
        else:
            trials = ('soft', 'formed')
    for label in trials:
        raw, notes = plan_tarin_bridge_strip(dict(enumerate(neutral_points)), controls, label)
        moves = {i: Vector(v) for i, v in raw.items() if Vector(v).length > 1e-9}
        caps = {'center': .00081, 'left_rail': .00045, 'right_rail': .00045,
                'left_diagonal': .00078, 'right_diagonal': .00078}
        assert moves and moves.keys() <= parents.keys()
        for role, row in controls.items():
            move = moves.get(row['id'], Vector())
            assert isfinite(move.y) and move.x == 0 and move.z == 0 and -caps[role] - 1e-9 <= move.y <= 0
        key = build_shape(body, 'Tarin Vey lower dorsal roll with fitted sidewalls', moves)
        try:
            bpy.context.view_layer.update()
            if normal_fit:
                sculpted_auto = apply_corner_normals(body, auto)
                sculpted_reference = {i: neutral_auto[i].rotation_difference(sculpted_auto[i]) @ n
                                      for i, n in reference.items()}
                normal_result = fit_bridge_normals(body, sculpted_reference, sculpted_auto)
            changed = measure_mesh(body)
            after = changed[0]
            assert max((after[i] - neutral_points[i] - offset).length for i, offset in moves.items()) < 7e-7
            bridge = bridge_shape_witness(changed)
            current = candidate_receipt()
            geo = current['geometry']
            overlap = sorted(geometrical_overlap(changed, ids) - geometrical_overlap(neutral, ids))
            minimum = normal_alignment(neutral_points, after, neutral_tris, moves.keys())
            checks = {
                'existing_vertices_fixed': after[:len(points)] == points and changed[3] == neutral_faces,
                'no_new_self_intersections_or_turned_faces': not overlap and minimum > .5,
                'same_mouth_tip_and_legacy_meshes': geo['mouth_aperture'] == expected_geometry['mouth_aperture']
                    and all(y == bridge_before['nasal_depth_mm'][z] for z, y in bridge['nasal_depth_mm'].items() if z <= 1630)
                    and geo['other_meshes'] == expected_geometry['other_meshes'],
                'same_eye_gaze': current['optics'] == expected_optics
                    and sight(changed[-1], source_eyes) == visibility
                    and sight(changed[-1], source_eyes, profile_scale=3, profile_only=True) == dense,
                'no_more_abrupt_dorsal_slope': bridge['maximum_dorsal_slope'] <= bridge_before['maximum_dorsal_slope'] + .007,
                'same_skin_and_packed_brow_image': geo['skin_finish'] == expected_skin
                    and geo['temple_uv']['packed_image_sha256'] == expected_geometry['temple_uv']['packed_image_sha256'],
            }
            if normal_fit:
                checks['reduced_corner_normal_discontinuity'] = normal_result['maximum_and_mean_errors_reduced']
            outcome = {'label': label, 'technical_pass': all(checks.values()), 'checks': checks,
                       'bridge': bridge, 'new_overlap': overlap, 'minimum_normal_dot': minimum,
                       'verified_moves_mm': {i: list((after[i] - neutral_points[i]) * 1000.) for i in moves},
                       'native_diagnostics': notes}
            if normal_fit:
                outcome['normal_transfer'] = normal_result
            if selection:
                assert outcome['technical_pass'] and all(selection[k] == v for k, v in json.loads(json.dumps(outcome)).items())
                assert not Path(save_path).exists()
                snapshot = current
                bpy.ops.wm.save_as_mainfile(filepath=save_path, copy=True, compress=True)
            elif outcome['technical_pass']:
                outcome['renders'] = render_finish(label)
            study.append(outcome)
        finally:
            body.shape_key_remove(key)
            body.update_tag(refresh={'DATA'})
            bpy.context.view_layer.update()
finally:
    body.data = original
    bpy.context.view_layer.update()
    assert candidate_receipt() == baseline
with open(report_path, 'x') as stream:
    json.dump({'source_restored': True, 'topology': topology, 'variants': study, 'candidate_snapshot': snapshot}, stream)
print('__ORCH_JSON__:' + json.dumps({'source_restored': True,
                                     'variants': {row['label']: row['technical_pass'] for row in study}}))
