from collections import defaultdict
from hashlib import sha256
from math import isfinite
from pathlib import Path

from mathutils import Vector
from mathutils.bvhtree import BVHTree


head = scene.objects['SM_BaseBody']
assert bc.evaluated_mesh_fingerprint(head) == known_head
ear_objects = {side: scene.objects[record['object']] for side, record in ear_scope.items()}
names = {obj.name for obj in ear_objects.values()}
samples = {side: measure_mesh(obj) for side, obj in ear_objects.items()}
protected = {n: h for n, h in known_meshes.items() if n not in names}
parts = {'SM_BaseBody': measure_mesh(head)}
parts.update({obj.name: measure_mesh(obj) for obj in scene.objects
              if obj.type == 'MESH' and obj.name.startswith('SM_Hair_')})
adjacencies = {}
for side, sample in samples.items():
    assert len(sample[0]) == 770 and len(sample[3]) == 832
    connections = defaultdict(set)
    for face in sample[3]:
        for a, b in zip(face, (*face[1:], face[0])):
            connections[a].add(b)
            connections[b].add(a)
    adjacencies[side] = connections

def pairs(sample, part):
    return {(sample[2][i], part[2][j]) for i, j in sample[-1].overlap(part[-1])}

def intrinsic(sample):
    rings = [set(face) for face in sample[3]]
    return {pair for pair in pairs(sample, sample) if rings[pair[0]].isdisjoint(rings[pair[1]])}

def form_sections(side, sample):
    sign = 1 if side == 'L' else -1
    points = {}
    for name, y, z in (('upper_fold', 29., 1658.), ('antihelix', 32., 1647.), ('tragus', 20., 1640.),
                       ('concha', 25., 1645.), ('lobule', 24., 1631.)):
        start = Vector((sign*.145, y*.001, z*.001))
        position, _, _, _ = sample[-1].ray_cast(start, Vector((-sign, 0., 0.)), .2)
        if position is not None:
            points[name] = position.x*sign*1000.
    return points

def reversed_triangles(base, deformed, moved):
    problems = []
    for i,j,k in base[1]:
        if set((i,j,k)).isdisjoint(moved):
            continue
        a,b,c = (base[0][v] for v in (i,j,k))
        u,v,w = (deformed[0][v] for v in (i,j,k))
        source_normal = (b-a).cross(c-a)
        n = (v-u).cross(w-u)
        if n.length < .01*source_normal.length or n.dot(source_normal) <= 0.:
            problems.append([i,j,k])
    return problems

focus = bc.face_focus_boxes(scene)
head_focus = {name: focus[name] for name in ('face_side', 'face_three_quarter')}
detail = {}
for side, sign in (('L', 1.), ('R', -1.)):
    detail['ear_profile_' + side] = {'target': [sign*.074, .022, 1.651], 'offset': [sign*.23, -.015, .010], 'lens': 82.}
    detail['ear_oblique_' + side] = {'target': [sign*.074, .022, 1.651], 'offset': [sign*.21, -.109, .018], 'lens': 82.}
frame = {'min': [-.537, -.2685, 0.], 'max': [.537, .2685, 1.79],
         'center': [0., 0., .895], 'size': [1.074, .537, 1.79]}

def render(label):
    recorded = []
    for views, size, mode in ((head_focus, (480, 600), 'lookdev'), (detail, (672, 624), 'clay')):
        recorded.extend(bt.render_standard_views(
            scene, render_dir, f'{label}_{mode}', views=list(views), res=size, samples=12,
            focus_boxes=views, use_gpu=False, mode=mode, verify_framing=True, comparison_bounds=frame,
        )['renders'])
    for row in recorded:
        row['sha256'] = sha256(Path(row['path']).read_bytes()).hexdigest()
    return recorded

trial_keys = {}
baseline_contacts = {side: {name: pairs(sample, part) for name, part in parts.items()}
                     for side, sample in samples.items()}
before_depth = {side: form_sections(side, sample) for side, sample in samples.items()}
variants = []
try:
    for side, obj in ear_objects.items():
        original = obj.data.shape_keys is None
        if original:
            obj.shape_key_add(name='Basis', from_mix=False)
        base = obj.data.shape_keys.reference_key
        shape = obj.shape_key_add(name='Temporary ear cartilage trial', from_mix=False)
        trial_keys[side] = (shape, base, original)
        shape.relative_key = base
        shape.value = 1.
    for label, strength in (('source', 0.), ('moderate', .7), ('full', 1.)):
        results = {}
        for side, obj in ear_objects.items():
            shape, base, _ = trial_keys[side]
            start = samples[side]
            visible = set(map(int, ear_scope[side]['exterior_vertices']))
            locked = set(ear_scope[side]['immutable_root_vertices'])
            if strength:
                moves, diagnostics = plan_c140_ear(dict(enumerate(start[0])), adjacencies[side], visible, locked, side, strength)
                assert isinstance(moves, dict) and isinstance(diagnostics, dict) and moves
                assert set(moves) <= visible-locked
                assert all(Vector(v).length <= .003301 and all(map(isfinite, v)) for v in moves.values())
            else:
                moves, diagnostics = {}, {}
            rounded = {i: tuple(round(a*1e6) for a in v) for i, v in moves.items()}
            inverse = obj.matrix_world.to_3x3().inverted()
            local = {i: inverse @ (Vector(v)*1e-6) for i, v in rounded.items()}
            zero = Vector()
            for i, point in enumerate(shape.data):
                point.co = base.data[i].co + local.get(i, zero)
            obj.update_tag(refresh={'DATA'})
            bpy.context.view_layer.update()
            deformed = measure_mesh(obj)
            assert deformed[3] == start[3]
            assert all((p-q).length < 7e-7 for i,(p,q) in enumerate(zip(start[0], deformed[0], strict=True)) if i not in local)
            cross = sorted(intrinsic(deformed)-intrinsic(start))
            reversed_faces = reversed_triangles(start, deformed, local.keys())
            new_contact = {name: sorted(pairs(deformed, part)-baseline_contacts[side][name]) for name, part in parts.items()}
            new_contact = {name: pair for name, pair in new_contact.items() if pair}
            sections = form_sections(side, deformed)
            results[side] = {
                'technical_pass': not (cross or reversed_faces or new_contact), 'native_diagnostics': diagnostics,
                'self_crossings': cross, 'new_component_contact_pairs': new_contact, 'reversed_triangles': reversed_faces,
                'outward_section_deltas_mm': {name: value-before_depth[side][name] for name, value in sections.items()
                                              if name in before_depth[side]},
                'offsets_world_um': rounded,
            }
        assert bc.evaluated_mesh_fingerprint(head) == known_head
        assert all(bc.evaluated_mesh_fingerprint(scene.objects[n]) == h for n,h in protected.items())
        row = {'label': label, 'strength': strength, 'results': results,
               'technical_pass': all(ear['technical_pass'] for ear in results.values())}
        if row['technical_pass']:
            row['renders'] = render(label)
        variants.append(row)
finally:
    for side, (shape, base, original) in trial_keys.items():
        obj = ear_objects[side]
        obj.shape_key_remove(shape)
        if original:
            obj.shape_key_remove(base)
    bpy.context.view_layer.update()
assert all(bc.evaluated_mesh_fingerprint(obj) == known_meshes[obj.name] for obj in ear_objects.values())
with open(report_path, 'x') as output:
    json.dump({'source_restored': True, 'variants': variants}, output)
print('__ORCH_JSON__:' + json.dumps({'ear_count': len(ear_objects), 'detail_views': len(detail),
                                     'passes': [row['label'] for row in variants if row['technical_pass']]}))
