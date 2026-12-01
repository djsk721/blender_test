from hashlib import sha256
from math import isfinite
from pathlib import Path
from struct import pack

from mathutils import Vector
from mathutils.bvhtree import BVHTree


body = scene.objects['SM_BaseBody']
original = measure_mesh(body)
p, tri, _, faces, tree = original
face_sets = [set(f) for f in faces]
assert len(p) == 13102 and len(faces) == 14398
h = sha256()
for face in faces:
    h.update(pack('<I', len(face)) + pack('<' + 'I' * len(face), *face))
assert h.hexdigest() == registered_topology
assert all(abs(p[i].x) < .022 and -.105 < p[i].y < -.041 and 1.573 < p[i].z < 1.591 for i in offsets)
before_crossings = independent_overlaps(original)
before_aperture = oral_counts(tree)

def map_contact(sample):
    points, _, owners, _, bvh = sample
    report = {}
    for label, rotation in (('front', 0.), ('left', -.25), ('right', .25)):
        ray = Vector((rotation, 1., 0.)).normalized()
        rows = {}
        for x in range(-130, 131, 5):
            measurements = []
            for z in range(158000, 158500, 5):
                position = Vector((x*.0001, -.077, z*.00001)) - .145 * ray
                measurements.append(bvh.ray_cast(position, ray, .240))
            front_hits = [point is not None and point.y <= -.044 for point, *_ in measurements]
            intervals = []
            start = None
            for index, hit in enumerate(front_hits):
                if not hit and start is None:
                    start = index
                if hit and start is not None:
                    if start > 0:
                        sides = {}
                        for name, at in (('lower', start-1), ('upper', index)):
                            point, normal, triangle, _ = measurements[at]
                            polygon = owners[triangle]
                            sides[name] = {'polygon': polygon, 'point_mm': [round(v*1000, 5) for v in point],
                                           'normal': list(normal),
                                           'vertex_xyz_mm': {i: [round(v*1000, 5) for v in points[i]]
                                                             for i in faces[polygon]}}
                        intervals.append({'height_mm': .05 * (index-start), 'backing_surfaces': sides})
                    start = None
            if intervals:
                rows[str(x/10.)] = intervals
        report[label] = rows
    return report

baseline_map = map_contact(original) if map_gap else {}
before_shapes = tuple((k.name, k.value) for k in body.data.shape_keys.key_blocks)
source_integrity = oral_foundation_snapshot(scene) if save_path else None
basis = body.data.shape_keys.reference_key
inverse = body.matrix_world.to_3x3().inverted()
key = body.shape_key_add(name='Temporary C140 oral registration trial', from_mix=False)
key.relative_key = basis
key.value = 1.
converted = {i: inverse @ (Vector(shift) * 1e-6) for i, shift in offsets.items()}
world_to_local = inverse
if native_rebuild:
    adjacency = {i: set() for i in range(len(p))}
    for face in faces:
        for a, b in zip(face, (*face[1:], face[0])):
            adjacency[a].add(b)
            adjacency[b].add(a)
    focus = bc.face_focus_boxes(scene)
    closeups = {
        'mouth_oblique': {'target': [0., -.069, 1.605], 'offset': [.159, -.267, .012], 'lens': 77.},
        'mouth_profile': {'target': [0., -.062, 1.596], 'offset': [.272, -.018, .012], 'lens': 77.},
    }
    frame = {'min': [-.537, -.2685, 0.], 'max': [.537, .2685, 1.79],
             'center': [0., 0., .895], 'size': [1.074, .537, 1.79]}

def evaluate(moves):
    zero = Vector()
    for i, vertex in enumerate(key.data):
        vertex.co = basis.data[i].co + moves.get(i, zero)
    body.update_tag(refresh={'DATA'})
    bpy.context.view_layer.update()
    return measure_mesh(body)

def render_review_views(label):
    records = []
    for mode in ('clay', 'lookdev'):
        records.extend(bt.render_standard_views(
            scene, render_dir, f'{label}_{mode}', views=list(focus), res=(480, 600),
            samples=12, focus_boxes=focus, use_gpu=False, mode=mode, verify_framing=True,
            comparison_bounds=frame,
        )['renders'])
    records.extend(bt.render_standard_views(
        scene, render_dir, f'{label}_detail', views=list(closeups), res=(672, 624), samples=12,
        focus_boxes=closeups, use_gpu=False, mode='clay', verify_framing=True, comparison_bounds=frame,
    )['renders'])
    for image in records:
        image['sha256'] = sha256(Path(image['path']).read_bytes()).hexdigest()
    return records

if native_rebuild:
    seed = {i: delta * .85 for i, delta in converted.items()}
    seeded = evaluate(seed)
    seeded_points = dict(enumerate(seeded[0]))

trials = []
source_renders = []
selected_snapshot = None
try:
    strengths = (.7, 1.) if native_rebuild else (.85,) if map_gap else (.55, .85, 1.)
    if save_path:
        strengths = (1.,)
    for strength in strengths:
        additional, diagnostics = {}, {}
        if native_rebuild:
            additional, diagnostics = plan_c140_oral_contact(seeded_points, adjacency, authored_contact, strength)
            assert isinstance(additional, dict) and isinstance(diagnostics, dict) and additional
            assert all(abs(p[i].x) <= .016 and -.104 < p[i].y < -.043 and 1.573 < p[i].z < 1.592
                       for i in additional)
            assert all(Vector(v).length <= .000851 and all(map(isfinite, v)) for v in additional.values())
            moves = dict(seed)
            for i, delta in additional.items():
                moves[i] = moves.get(i, Vector()) + world_to_local @ Vector(delta)
        else:
            moves = {i: delta * strength for i, delta in converted.items()}
        tested = evaluate(moves)
        moved = {i for i, (a, b) in enumerate(zip(p, tested[0], strict=True)) if (a - b).length > 2e-7}
        assert moved <= moves.keys() and tested[3] == faces
        if not native_rebuild:
            assert moved == set(offsets)
        triangles = triangle_integrity(tested[0], moved)
        intersections = sorted(independent_overlaps(tested) - before_crossings)
        counts = oral_counts(tested[-1])
        technical_pass = not (intersections or triangles['collapsed'] or triangles['reversed'])
        trial = {'strength': strength, 'moved_vertices': sorted(moved), 'triangle_integrity': triangles,
                 'new_nonadjacent_intersections': intersections, 'oral_aperture': counts,
                 'technical_pass': technical_pass,
                 'tight_mouth_contact': technical_pass and max(row['area_mm2'] for row in counts.values()) <= .05}
        if map_gap:
            trial['contact_map'] = map_contact(tested)
        if native_rebuild:
            trial['native_diagnostics'] = diagnostics
            trial['extra_offsets_world_um'] = {i: [round(v * 1e6) for v in delta] for i, delta in additional.items()}
            trial['remaining_gap_map'] = map_contact(tested)
            if technical_pass and not save_path:
                label = 'moderate' if strength < 1. else 'full'
                trial['renders'] = render_review_views(label)
        if save_path:
            assert technical_pass and counts == expected_aperture
            key.name = 'Tarin Vey neutral lip contact'
            selected_snapshot = oral_foundation_snapshot(scene)
            assert selected_snapshot['shape_keys'][:-1] == source_integrity['shape_keys']
            assert selected_snapshot['mouth_aperture'] == expected_aperture
            assert selected_snapshot['other_meshes'] == source_integrity['other_meshes']
            assert not Path(save_path).exists()
            bpy.ops.wm.save_as_mainfile(filepath=save_path, check_existing=False, copy=True)
        trials.append(trial)
    if native_rebuild and not save_path and any(trial['technical_pass'] for trial in trials):
        restored = evaluate({})
        assert restored[0] == p
        source_renders = render_review_views('source')
finally:
    body.shape_key_remove(key)
    bpy.context.view_layer.update()
assert before_shapes == tuple((k.name, k.value) for k in body.data.shape_keys.key_blocks)
assert measure_mesh(body)[0] == p
with open(report_path, 'x') as output:
    data = {'restored': True, 'cage_matches_registered_topology': True, 'key_count': len(before_shapes),
            'before_oral_aperture': before_aperture, 'variants': trials}
    if map_gap:
        data['baseline_contact_map'] = baseline_map
    if native_rebuild:
        data['source_renders'] = source_renders
    if selected_snapshot:
        data['selected_scene_snapshot'] = selected_snapshot
    json.dump(data, output)
print('__ORCH_JSON__:' + json.dumps({'restored': True,
      'front_gaps_mm2': [before_aperture['front']['area_mm2']] + [v['oral_aperture']['front']['area_mm2'] for v in trials],
      'passes': [v['strength'] for v in trials if v['tight_mouth_contact']]}))
