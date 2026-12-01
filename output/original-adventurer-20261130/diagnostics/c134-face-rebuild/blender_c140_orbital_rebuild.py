from collections import defaultdict, deque
from hashlib import sha256
from math import atan2, degrees, isfinite
from pathlib import Path

from mathutils import Vector
from mathutils.bvhtree import BVHTree


body = scene.objects['SM_BaseBody']
original = measure_mesh(body)
p, tri, owners, faces, original_tree = original
assert len(p) == 13102 and len(faces) == 14398
assert bc.evaluated_mesh_fingerprint(body) == expected_body
face_sets = [set(face) for face in faces]
adjacency = defaultdict(set)
for face in faces:
    for a, b in zip(face, (*face[1:], face[0])):
        adjacency[a].add(b)
        adjacency[b].add(a)

wet = {i for rows in orbits.values() for ring in rows for i in ring[7:]}
dry = {i for rows in orbits.values() for ring in rows for i in ring[:7]}
secondary = {
    obj.name: measure_mesh(obj) for obj in scene.objects
    if obj.type == 'MESH' and obj.name.startswith(('SM_Brow_', 'SM_Hair_', 'SM_Ear_', 'SM_Eye_Seated_'))
}
eye_trees = {side: secondary['SM_Eye_Seated_' + side][-1] for side in orbits}
other_mesh_facts = {name: bc.evaluated_mesh_fingerprint(scene.objects[name]) for name in secondary}

def component_pairs(body_sample, component):
    return {(body_sample[2][i], component[2][j]) for i, j in body_sample[-1].overlap(component[-1])}

baseline_contacts = {name: component_pairs(original, sample) for name, sample in secondary.items()}
rim_support = set()
for name, pairs in baseline_contacts.items():
    if name.startswith('SM_Brow_'):
        rim_support.update(i for face, _ in pairs for i in faces[face])
locked = wet | rim_support
visible = set(dry)
view_directions = [Vector((dx, 1., 0.)).normalized() for dx in (0., -.40, .40)]
for i, pos in enumerate(p):
    x, y, z = pos
    if not (.010 <= abs(x) <= .063 and -.109 < y < -.016 and 1.620 < z < 1.682):
        continue
    if abs(x) < .016 and y < -.071:
        locked.add(i)
        continue
    for ray in view_directions:
        hit, _, _, _ = original_tree.ray_cast(pos - ray*.197, ray, .285)
        if hit is not None and (pos-hit).length < .00105:
            visible.add(i)
            break
assert len(visible-locked) >= 800

focus = bc.face_focus_boxes(scene)
detail_focus = {
    'eyes_three_quarter': {'target': [0., -.054, 1.655], 'offset': [.145, -.265, .012], 'lens': 78.},
    'eyes_far_quarter': {'target': [0., -.053, 1.655], 'offset': [-.178, -.231, .008], 'lens': 78.},
}
frame = {'min': [-.537, -.2685, 0.], 'max': [.537, .2685, 1.79],
         'center': [0., 0., .895], 'size': [1.074, .537, 1.79]}
baseline_sight = orbital_sight(original_tree, eye_trees)
baseline_skin_crossings = independent_overlaps(original)
baseline_openings = {side: aperture(p, side) for side in orbits}
assert oral_counts(original_tree) == expected_mouth
signed = {side: {i: signed_clearance(eye_trees[side], p[i])[0] for ring in rows for i in ring[:7]}
          for side, rows in orbits.items()}
old_key_names = tuple(body.data.shape_keys.key_blocks.keys())
assert len(old_key_names) == 40 and old_key_names[-1] == 'Tarin Vey neutral lip contact'
base_snapshot = oral_foundation_snapshot(scene) if save_path else None
basis = body.data.shape_keys.reference_key
key = body.shape_key_add(name='Temporary Tarin lid recovery test', from_mix=False)
key.relative_key = basis
key.value = 1.
inverse = body.matrix_world.to_3x3().inverted()

def evaluate(moves):
    zero = Vector()
    converted = {i: inverse @ d for i, d in moves.items()}
    for i, vertex in enumerate(key.data):
        vertex.co = basis.data[i].co + converted.get(i, zero)
    body.update_tag(refresh={'DATA'})
    bpy.context.view_layer.update()
    return measure_mesh(body)

def render_views(label):
    renders = []
    for mode in ('clay', 'lookdev'):
        renders.extend(bt.render_standard_views(
            scene, render_dir, f'{label}_{mode}', views=list(focus), res=(480, 600), samples=12,
            focus_boxes=focus, use_gpu=True, mode=mode, verify_framing=True, comparison_bounds=frame,
        )['renders'])
    renders.extend(bt.render_standard_views(
        scene, render_dir, f'{label}_detail', views=list(detail_focus), res=(672, 624), samples=12,
        focus_boxes=detail_focus, use_gpu=True, mode='clay', verify_framing=True, comparison_bounds=frame,
    )['renders'])
    for image in renders:
        image['sha256'] = sha256(Path(image['path']).read_bytes()).hexdigest()
    return renders

def trial(label, amount):
    if save_path:
        moves = {int(i): Vector(delta)*1e-6 for i, delta in selected['offsets_world_um'].items()}
        assert set(moves) <= visible-locked
        diagnostics = selected['native_diagnostics']
    elif amount:
        authored, diagnostics = plan_c140_lid_form(dict(enumerate(p)), orbits, visible, locked, adjacency, amount)
        assert isinstance(authored, dict) and isinstance(diagnostics, dict) and authored
        assert set(authored) <= visible-locked
        assert all(Vector(v).length <= .004201 and all(map(isfinite, v)) for v in authored.values())
        moves = {i: Vector(round(v*1e6)*1e-6 for v in offset) for i, offset in authored.items()
                 if Vector(offset).length >= 1e-6}
    else:
        moves, diagnostics = {}, {}
    sample = evaluate(moves)
    moved = sample[0]
    assert sample[3] == faces
    assert all((a-b).length < 7e-7 for i, (a,b) in enumerate(zip(moved,p)) if i not in moves)
    assert all((moved[i]-p[i]).length < 7e-7 for i in locked)
    assert all(bc.evaluated_mesh_fingerprint(scene.objects[name]) == value for name, value in other_mesh_facts.items())
    crossings = sorted(independent_overlaps(sample) - baseline_skin_crossings)
    triangles = triangle_integrity(moved, set(moves))
    component_crossings = {}
    for name, part in secondary.items():
        added = component_pairs(sample, part) - baseline_contacts[name]
        if name.startswith('SM_Eye_Seated_'):
            added = {pair for pair in added if face_sets[pair[0]].isdisjoint(wet)}
        if added:
            component_crossings[name] = sorted(added)
    new_penetration = {side: [i for i, previous in values.items()
                             if signed_clearance(eye_trees[side], moved[i])[0] < min(-.00004, previous-.000075)]
                       for side, values in signed.items()}
    sight = orbital_sight(sample[-1], eye_trees)
    sight_ok = all(data['visible_samples'] >= .85*baseline_sight[name]['visible_samples']
                   and (len(data['components']) <= len(baseline_sight[name]['components'])
                        or max(data['components'][1:], default=0) <= 3) for name, data in sight.items())
    aperture_now = {side: aperture(moved, side) for side in orbits}
    lips = oral_counts(sample[-1])
    checks = {
        'wet_aperture_and_globes_preserved': aperture_now == baseline_openings,
        'no_new_detached_or_obscured_globe': sight_ok,
        'preserved_neutral_mouth': lips == expected_mouth,
        'no_new_exterior_overlap': not crossings and not component_crossings,
        'no_new_dry_lid_penetration': not any(new_penetration.values()),
        'no_reversed_or_collapsed_triangles': not triangles['reversed'] and not triangles['collapsed'],
    }
    result = {'label': label, 'strength': amount, 'technical_pass': all(checks.values()),
              'checks': checks, 'aperture': aperture_now, 'oral_aperture': lips,
              'globe_visibility': sight, 'skin_crossings': crossings, 'component_crossings': component_crossings,
              'new_dry_penetrations': new_penetration, 'triangle_integrity': triangles,
              'offsets_world_um': {i: [round(v*1e6) for v in delta] for i, delta in moves.items()},
              'native_diagnostics': diagnostics}
    if result['technical_pass'] and not save_path:
        result['renders'] = render_views(label)
    return result

candidate_snapshot = None
try:
    if save_path:
        verified = trial(selected['label'], selected['strength'])
        for name in ('checks', 'oral_aperture', 'aperture', 'globe_visibility', 'offsets_world_um'):
            assert json.loads(json.dumps(verified[name])) == selected[name], name
        assert verified['technical_pass']
        key.name = 'Tarin Vey rounded eyelid wrap'
        candidate_snapshot = oral_foundation_snapshot(scene)
        assert candidate_snapshot['shape_keys'][:-1] == base_snapshot['shape_keys']
        assert candidate_snapshot['other_meshes'] == base_snapshot['other_meshes']
        assert candidate_snapshot['mouth_aperture'] == expected_mouth
        assert not Path(save_path).exists()
        bpy.ops.wm.save_as_mainfile(filepath=save_path, check_existing=False, copy=True)
        variants = [verified]
    else:
        variants = [trial(label, amount) for label, amount in (('source', 0.), ('moderate', .7), ('full', 1.))]
finally:
    body.shape_key_remove(key)
    bpy.context.view_layer.update()
assert tuple(body.data.shape_keys.key_blocks.keys()) == old_key_names
assert measure_mesh(body)[0] == p
with open(report_path, 'x') as output:
    json.dump({'source_restored': True, 'variants': variants, 'visible_vertices': len(visible),
               'scar_support_vertices': sorted(rim_support), 'locked_vertices': len(locked),
               'candidate_snapshot': candidate_snapshot}, output)
print('__ORCH_JSON__:' + json.dumps({
    'source_restored': True,
    'passes': [row['label'] for row in variants if row['technical_pass']],
}))
