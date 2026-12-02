from collections import deque
from hashlib import sha256
from math import degrees, hypot, isfinite
from pathlib import Path
from statistics import mean

from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import barycentric_transform


def form_witnesses(mesh, profile):
    _, _, _, _, tree = mesh
    depths = {z: row['xyz_mm'][1] for z, row in profile.items()}
    sites = {}
    for side, sign in (('L', 1), ('R', -1)):
        sites[side] = {}
        for x in (30, 37, 44, 51, 57):
            for z in (1608, 1616, 1624, 1632, 1640):
                hit, normal, _, _ = tree.ray_cast(Vector((sign * x * .001, -.24, z * .001)),
                                                  Vector((0., 1., 0.)), .32)
                if hit is not None:
                    sites[side][f'{x},{z}'] = [round(hit.y * 1000., 5), [round(v, 6) for v in normal]]
    central = [depths[step / 2] for step in range(3266, 3321)]
    slopes = [2 * (b - a) for a, b in zip(central, central[1:])]
    return {
        'true_nasal_depth_mm': depths, 'steepest_dorsal_step_mm_per_mm': max(map(abs, slopes)),
        'maximum_adjacent_dorsal_slope_change': max(abs(b - a) for a, b in zip(slopes, slopes[1:])),
        'frontal_cheek_stations': sites,
    }


def cheek_witnesses(obj, surface):
    points, triangles, _, _, tree = surface
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    try:
        mesh.calc_loop_triangles()
        assert triangles == [tuple(triangle.vertices) for triangle in mesh.loop_triangles]
        normal_transform = evaluated.matrix_world.to_3x3().inverted().transposed()
        corner_normals = [normal_transform @ corner.vector for corner in mesh.corner_normals]
        triangle_normals = [tuple(corner_normals[i] for i in triangle.loops) for triangle in mesh.loop_triangles]
    finally:
        evaluated.to_mesh_clear()
    evidence = {}
    direction = Vector((0., 1., 0.))
    for side, sign in (('L', 1), ('R', -1)):
        sections = {}
        steps = []
        for z in range(1610, 1643, 2):
            normals = []
            stations = {}
            for x in range(30, 59, 2):
                origin = Vector((sign * x * .001, -.24, z * .001))
                point, geometric, lookup, _ = tree.ray_cast(origin, direction, .32)
                assert point is not None and geometric.y < 0.
                coordinates = tuple(points[i] for i in triangles[lookup])
                normal = barycentric_transform(point, *coordinates, *triangle_normals[lookup]).normalized()
                normals.append(normal)
                stations[x] = [round(point.y * 1000., 5), [round(value, 6) for value in normal]]
            angular_steps = [degrees(first.angle(second)) for first, second in zip(normals, normals[1:])]
            steps.extend(angular_steps)
            sections[z] = {'frontal_stations': stations, 'largest_two_mm_normal_turn': max(angular_steps)}
        evidence[side] = {
            'sections': sections, 'maximum_normal_turn_degrees': max(steps),
            'mean_normal_turn_degrees': mean(steps),
            'upper_decile_normal_turn_degrees': sorted(steps)[9 * len(steps) // 10],
        }
    return evidence


def trace_far_eye_losses(source, revised, globes):
    vertices, triangles, owners, _, skin = revised
    result = {}
    three_quarter = focus['face_three_quarter']
    for side, sign in (('L', 1), ('R', -1)):
        eye_points, eye_triangles, _, _, globe = globes[side]
        offset = Vector(three_quarter['offset'])
        offset.x = -sign * abs(offset.x)
        camera = Vector(three_quarter['target']) + offset
        target = Vector((sign * .0319, -.051, 1.655))
        direction = (target - camera).normalized()
        horizontal = direction.cross(Vector((0, 0, 1))).normalized()
        vertical = horizontal.cross(direction).normalized()
        for_side = []
        for x in range(-60, 61):
            for z in range(-38, 39):
                ray = (target - camera + (horizontal * x + vertical * z) * .00032).normalized()
                hit, _, triangle, eye_depth = globe.ray_cast(camera, ray, 1.4)
                if hit is None:
                    continue
                original = source[-1].ray_cast(camera, ray, 1.4)[3]
                if original is not None and original <= eye_depth + .00002:
                    continue
                blocked, _, polygon, skin_depth = skin.ray_cast(camera, ray, 1.4)
                if blocked is None or skin_depth > eye_depth + .00002:
                    continue
                eye_tri = [eye_points[i] for i in eye_triangles[triangle]]
                uv = barycentric_transform(hit, *eye_tri, *eye_uv[side][triangle])
                iris = hypot((uv.x - .5) * .036, (uv.y - .5) * .020) <= .00574
                native = triangles[polygon]
                weight = barycentric_transform(blocked, *(vertices[i] for i in native),
                                               Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1)))
                for_side.append({
                    'ray_grid_xy': [x, z], 'hits_iris': iris, 'native_triangle': native,
                    'polygon': owners[polygon], 'triangle_weights': list(weight),
                    'blocking_point_mm': [round(p * 1000, 5) for p in blocked],
                    'globe_point_mm': [round(p * 1000, 5) for p in hit],
                    'ray_origin_mm': [round(p * 1000, 5) for p in camera],
                })
        result[side] = for_side
    return result


body = scene.objects['SM_BaseBody']
eyes = {side: scene.objects['SM_Eye_Seated_' + side] for side in orbits}
assert candidate_receipt() == {'geometry': expected_geometry, 'optics': expected_optics}
source = measure_mesh(body)
points, triangles, _, faces, surface = source
native_ids = range(len(points))
assert len(native_ids) == len(body.data.vertices)
patch = set(measured_midface_vertices)
adjacency = {i: [] for i in native_ids}
for edge in body.data.edges:
    a, b = edge.vertices
    adjacency[a].append(b)
    adjacency[b].append(a)
assert all(row['xyz_mm'] == [round(v * 1000, 5) for v in points[i]]
           and row['neighbors'] == sorted(adjacency[i]) for i, row in measured_midface_vertices.items()), 'Midface atlas changed'
profile = midface_profile(source)
assert json.loads(json.dumps(profile)) == measured_nasal_profile, 'Nasal profile atlas changed'
parts = {name: measure_mesh(scene.objects[name]) for name in original_mesh_names
         if name.startswith(('SM_Brow_', 'SM_Hair_', 'SM_Ear_', 'SM_Collar_', 'SM_Top_Wool'))}
baseline_contacts = {name: component_pairs(source, mesh) for name, mesh in parts.items()}
attached = {i for name, pairs in baseline_contacts.items() if name.startswith(('SM_Brow_', 'SM_Hair_', 'SM_Ear_'))
            for f, _ in pairs for i in faces[f]}
eye_margins = {i for rows in orbits.values() for row in rows for i in row[3:] if i is not None}
tip = {i for z, row in profile.items() if z <= 1630 for i in row['edge']}
alar = {i for i in patch if abs(points[i].x) <= .028 and points[i].y <= -.063 and points[i].z <= 1.630}
lips = {i for i in patch if abs(points[i].x) <= .033 and points[i].z <= 1.603}
pinned = attached | eye_margins | tip | alar | lips
if cheek_sections:
    pinned.update(i for i in patch if abs(points[i].x) <= .024 or not 1.603 < points[i].z < 1.645)
allowed = patch - pinned
assert allowed, 'Pinned supports consume the complete midface patch'
source_eyes = {side: measure_mesh(obj) for side, obj in eyes.items()}
eye_uv = {side: triangle_texture_coordinates(eyes[side], mesh[1]) for side, mesh in source_eyes.items()}
eye_pairs = {side: component_pairs(source, mesh) for side, mesh in source_eyes.items()}
old_overlap = geometrical_overlap(source, native_ids)
focus = bc.face_focus_boxes(scene)
detail = MIDFACE_CAMERAS
frame = {'min': [-.537, -.2685, 0.], 'max': [.537, .2685, 1.79], 'center': [0., 0., .895],
         'size': [1.074, .537, 1.79]}
visibility = sight(surface, source_eyes)
dense = sight(surface, source_eyes, profile_scale=3, profile_only=True)
source_witnesses = form_witnesses(source, profile)
if cheek_sections:
    source_witnesses['cheek_shading_normal_sections'] = cheek_witnesses(body, source)
snapshot = None

if form_label == 'source':
    outcome = {'label': 'source', 'technical_pass': True, 'editable_vertex_count': len(allowed),
               'witnesses': source_witnesses, 'visibility': visibility,
               'dense_profile': dense, 'renders': verified_source_renders if cheek_sections else render_finish('source')}
else:
    planner_arguments = (dict(enumerate(points)), adjacency, allowed, pinned, profile, form_label)
    if cheek_sections:
        offsets, diagnostics = plan_tarin_cheek_sections(*planner_arguments)
    elif midface_refit:
        previous = {i: Vector(move) for i, move in previous_midface_offsets[form_label].items()}
        offsets, diagnostics = refit_tarin_midface_surface(*planner_arguments, previous)
    else:
        offsets, diagnostics = plan_tarin_midface_surface(*planner_arguments)
    moves = {i: Vector(v) for i, v in offsets.items() if Vector(v).length > 1e-8}
    assert moves and moves.keys() <= allowed
    if cheek_sections:
        assert all(v.x == v.z == 0. and isfinite(v.y) and abs(v.y) <= .004801 for v in moves.values())
    else:
        assert all(all(map(isfinite, v)) and v.length <= .004001 and hypot(v.x, v.z) <= .001701
                   for v in moves.values())
    assert all(hypot(v.x, v.z) <= .000451 for i, v in moves.items()
               if abs(points[i].x) < .025 and points[i].y < -.058)
    key_name = ('Tarin Vey lofted malar surface' if cheek_sections else
                'Tarin Vey continuous nasal bridge and diagonal cheek planes')
    key = build_shape(body, key_name, moves)
    try:
        bpy.context.view_layer.update()
        changed = measure_mesh(body)
        actual = changed[0]
        assert max((actual[i] - points[i] - move).length for i, move in moves.items()) < 7e-7
        profile_after = midface_profile(changed)
        new_visibility = sight(changed[-1], source_eyes)
        new_dense = sight(changed[-1], source_eyes, profile_scale=3, profile_only=True)
        intersections = sorted(geometrical_overlap(changed, native_ids) - old_overlap)
        new_eye_contacts = {side: sorted(component_pairs(changed, mesh) - eye_pairs[side])
                            for side, mesh in source_eyes.items()}
        contacts = {}
        for name, mesh in parts.items():
            now = component_pairs(changed, mesh)
            added = sorted(now - baseline_contacts[name])
            removed = sorted(baseline_contacts[name] - now) if name.startswith(('SM_Brow_', 'SM_Ear_', 'SM_Hair_')) else []
            if added or removed:
                contacts[name] = {'added': added, 'removed': removed}
        minimum = normal_alignment(points, actual, triangles, moves)
        receipt = candidate_receipt()
        geometry = receipt['geometry']
        checks = {
            'same_topology_pinned_region_and_unedited_skin': changed[3] == faces
                and all(actual[i] == points[i] for i in native_ids if i not in moves),
            'no_new_intersections_or_turned_faces': not intersections and minimum > .5,
            'retained_attached_parts_and_eye_seating': not contacts and not any(new_eye_contacts.values()),
            'same_tip_alae_and_mouth': all(profile_after[z]['xyz_mm'] == row['xyz_mm']
                                          for z, row in profile.items() if z <= 1630)
                and geometry['mouth_aperture'] == expected_geometry['mouth_aperture'],
            'retained_visible_iris_and_neutral_gaze': all(
                new_visibility[v]['iris'] >= .97 * row['iris']
                and new_visibility[v]['samples'] >= (.91 if v.endswith('/side') else .96) * row['samples']
                and max(new_visibility[v]['components'][1:], default=0) <= 3 for v, row in visibility.items()
            ) and all(new_dense[v]['iris'] >= .97 * row['iris'] for v, row in dense.items()),
            'same_existing_shape_keys_materials_optics_and_other_meshes':
                geometry['shape_keys'][:-1] == expected_geometry['shape_keys']
                and geometry['other_meshes'] == expected_geometry['other_meshes'] and receipt['optics'] == expected_optics
                and geometry['skin_finish'] == expected_skin
                and all(geometry['temple_uv'][n] == expected_uv[n] for n in ('uv_layer_sha256', 'packed_image_sha256')),
        }
        witnesses = form_witnesses(changed, profile_after)
        if cheek_sections:
            checks['unchanged_entire_nasal_silhouette'] = profile_after == profile
            witnesses['cheek_shading_normal_sections'] = cheek_witnesses(body, changed)
        outcome = {
            'label': form_label, 'technical_pass': all(checks.values()), 'checks': checks,
            'witnesses': witnesses, 'visibility': new_visibility,
            'dense_profile': new_dense, 'minimum_normal_dot': minimum, 'new_overlap': intersections,
            'component_contact_changes': contacts, 'new_eye_contacts': new_eye_contacts,
            'moves_mm': {i: list(v * 1000) for i, v in moves.items()}, 'native_diagnostics': diagnostics,
            'mouth_aperture': geometry['mouth_aperture'],
        }
        if midface_trace:
            loss = trace_far_eye_losses(source, changed, source_eyes)
            for side, view in (('L', 'L/other_quarter'), ('R', 'R/quarter')):
                expected = visibility[view]['iris'] - new_visibility[view]['iris']
                assert sum(row['hits_iris'] for row in loss[side]) >= expected
            outcome['far_eye_occlusion'] = loss
        if selection:
            assert outcome['technical_pass'] and all(selection[k] == v for k, v in json.loads(json.dumps(outcome)).items())
            assert not Path(save_path).exists()
            snapshot = receipt
            bpy.ops.wm.save_as_mainfile(filepath=save_path, copy=True, compress=True)
        elif outcome['technical_pass'] and not midface_trace:
            outcome['renders'] = render_finish(form_label)
    finally:
        body.shape_key_remove(key)
        body.update_tag(refresh={'DATA'})
        bpy.context.view_layer.update()
assert candidate_receipt() == {'geometry': expected_geometry, 'optics': expected_optics}
with open(report_path, 'x') as stream:
    json.dump({'source_restored': True, 'variants': [outcome], 'candidate_snapshot': snapshot}, stream)
print('__ORCH_JSON__:' + json.dumps({'source_restored': True, 'technical_pass': outcome['technical_pass']}))
