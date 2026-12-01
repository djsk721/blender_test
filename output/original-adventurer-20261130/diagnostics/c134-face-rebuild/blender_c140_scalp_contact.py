from hashlib import sha256
from pathlib import Path

from mathutils import Vector
from mathutils.bvhtree import BVHTree


meshes = {name: scene.objects[name] for name in hair_world_um}
head = scene.objects['SM_BaseBody']
assert bc.evaluated_mesh_fingerprint(head) == head_fingerprint
frozen = {obj.name: bc.evaluated_mesh_fingerprint(obj) for obj in scene.objects
          if obj.type == 'MESH' and obj.name not in meshes}
original = {name: measure_mesh(obj) for name, obj in meshes.items()}
starting_hair = {name: bc.evaluated_mesh_fingerprint(obj) for name, obj in meshes.items()}
focus = bc.face_focus_boxes(scene)
side = focus['face_side']
focus['face_rear'] = {'target': side['target'], 'offset': (0., side['offset'][0], side['offset'][2]), 'lens': side['lens']}
frame = {'min': [-.537, -.2685, 0.], 'max': [.537, .2685, 1.79],
         'center': [0., 0., .895], 'size': [1.074, .537, 1.79]}

def local_crossings(sample):
    _, _, owners, faces, tree = sample
    vertices = [set(f) for f in faces]
    return {tuple(sorted((owners[a], owners[b]))) for a, b in tree.overlap(tree)
            if owners[a] != owners[b] and vertices[owners[a]].isdisjoint(vertices[owners[b]])}

def render(label):
    choices = bt.render_standard_views(
        scene, render_dir, label, views=list(focus), res=(480, 600), samples=12,
        focus_boxes=focus, use_gpu=False, mode='lookdev', verify_framing=True, comparison_bounds=frame,
    )['renders']
    for row in choices:
        row['sha256'] = sha256(Path(row['path']).read_bytes()).hexdigest()
    return choices

before = render('source')
temporary = []
try:
    for name, obj in meshes.items():
        added_basis = obj.data.shape_keys is None
        if added_basis:
            obj.shape_key_add(name='Basis', from_mix=False)
        base = obj.data.shape_keys.reference_key
        key = obj.shape_key_add(name='Temporary verified scalp contact', from_mix=False)
        temporary.append((obj, key, base if added_basis else None))
        key.relative_key = base
        key.value = 1.
        inverse = obj.matrix_world.to_3x3().inverted()
        offsets = {int(i): inverse @ (Vector(v)*1e-6) for i, v in hair_world_um[name].items()}
        zero = Vector()
        for i, vertex in enumerate(key.data):
            vertex.co = base.data[i].co + offsets.get(i, zero)
        obj.update_tag(refresh={'DATA'})
    bpy.context.view_layer.update()
    checks = {}
    for name, obj in meshes.items():
        coords, triangles, _, topology, _ = original[name]
        evaluated = measure_mesh(obj)
        assert topology == evaluated[3]
        observed = bc.evaluated_mesh_fingerprint(obj)
        introduced = sorted(local_crossings(evaluated) - local_crossings(original[name]))
        assert not introduced
        old_keys = set(map(int, hair_world_um[name]))
        assert all((a-b).length < 7e-7 for i, (a,b) in enumerate(zip(coords, evaluated[0], strict=True))
                   if i not in old_keys)
        checks[name] = {'moved_vertices': len(old_keys), 'replays_previous_geometry': observed == expected_hair[name],
                        'new_self_intersection_pairs': introduced, 'fingerprint': observed}
    assert all(bc.evaluated_mesh_fingerprint(scene.objects[n]) == value for n, value in frozen.items())
    after = render('seated')
finally:
    for obj, key, added_basis in reversed(temporary):
        obj.shape_key_remove(key)
        if added_basis is not None:
            obj.shape_key_remove(added_basis)
    bpy.context.view_layer.update()
assert {name: bc.evaluated_mesh_fingerprint(obj) for name, obj in meshes.items()} == starting_hair
with open(report_path, 'x') as output:
    json.dump({'source_restored': True, 'protected_meshes': len(frozen), 'hair_validation': checks,
               'variants': {'source': before, 'seated': after}}, output)
print('__ORCH_JSON__:' + json.dumps({'variants': 2, 'source_restored': True}))
