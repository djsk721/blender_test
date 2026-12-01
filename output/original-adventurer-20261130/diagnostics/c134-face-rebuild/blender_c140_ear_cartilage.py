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
for sample in samples.values():
    assert len(sample[0]) == 770 and len(sample[3]) == 832

def connections_of(sample):
    connections = defaultdict(set)
    for face in sample[3]:
        for a, b in zip(face, (*face[1:], face[0])):
            connections[a].add(b)
            connections[b].add(a)
    return connections

adjacencies = {side: connections_of(sample) for side, sample in samples.items()}
head_sample = parts[head.name]
head_adjacency = connections_of(head_sample) if integration else {}
def pairs(sample, part):
    return {(sample[2][i], part[2][j]) for i, j in sample[-1].overlap(part[-1])}

def intrinsic(sample):
    rings = [set(face) for face in sample[3]]
    return {pair for pair in pairs(sample, sample) if rings[pair[0]].isdisjoint(rings[pair[1]])}

def form_sections(side, sample, body=None):
    sign = 1 if side == 'L' else -1
    points = {}
    for name, y, z in (('upper_fold', 29., 1658.), ('antihelix', 32., 1647.), ('tragus', 20., 1640.),
                       ('concha', 25., 1645.), ('lobule', 24., 1631.)):
        start = Vector((sign*.145, y*.001, z*.001))
        position, _, _, _ = sample[-1].ray_cast(start, Vector((-sign, 0., 0.)), .2)
        host = body[-1].ray_cast(start, Vector((-sign, 0., 0.)), .2)[0] if body else None
        choices = {'ear': position, 'head': host}
        visible = {name: hit.x*sign*1000. for name, hit in choices.items() if hit is not None}
        if visible:
            owner = max(visible, key=visible.get)
            points[name] = (visible[owner], owner) if body else visible[owner]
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

def attached_head_skin(side):
    sign = 1. if side == 'L' else -1.
    tree = head_sample[-1]
    ear_tree = samples[side][-1]
    visible, locked = set(), set()
    ray = Vector((-sign, 0., 0.))
    for i, pos in enumerate(head_sample[0]):
        x, y, z = pos
        if not (sign*x > .055 and .017 < y < .042 and 1.624 < z < 1.670):
            continue
        origin = Vector((sign*.145, y, z))
        hit, _, _, _ = tree.ray_cast(origin, ray, .2)
        shell, _, _, _ = ear_tree.ray_cast(origin, ray, .2)
        if hit is None or (hit-pos).length > .00065:
            continue
        if shell is None:
            if z <= 1.637:
                visible.add(i)
        elif sign*(pos.x-shell.x) >= .00015:
            visible.add(i)
            if sign*(pos.x-shell.x) < .00065:
                locked.add(i)
    return visible, locked

def editable_key(obj):
    added_basis = obj.data.shape_keys is None
    if added_basis:
        obj.shape_key_add(name='Basis', from_mix=False)
    base = obj.data.shape_keys.reference_key
    shape = obj.shape_key_add(name='Temporary ear cartilage trial', from_mix=False)
    shape.relative_key = base
    shape.value = 1.
    return shape, base, added_basis

def apply_offsets(obj, key_info, offsets, baseline):
    shape, base, _ = key_info
    inverse = obj.matrix_world.to_3x3().inverted()
    local = {i: inverse @ (Vector(v)*1e-6) for i, v in offsets.items()}
    zero = Vector()
    for i, point in enumerate(shape.data):
        point.co = base.data[i].co + local.get(i, zero)
    obj.update_tag(refresh={'DATA'})
    bpy.context.view_layer.update()
    deformed = measure_mesh(obj)
    assert deformed[3] == baseline[3]
    assert all((p-q).length < 7e-7 for i, (p,q) in enumerate(zip(baseline[0], deformed[0], strict=True)) if i not in local)
    return deformed

def round_moves(moves):
    return {i: tuple(round(a*1e6) for a in v) for i, v in moves.items()}

trial_keys = {}
baseline_contacts = {side: {name: pairs(sample, part) for name, part in parts.items()}
                     for side, sample in samples.items()}
before_depth = {side: form_sections(side, sample, head_sample if integration else None) for side, sample in samples.items()}
host_scope = {side: attached_head_skin(side) for side in samples} if integration else {}
head_intrinsic = intrinsic(head_sample) if integration else set()
source_snapshot = ear_foundation_snapshot(scene) if save_path else None
saved_geometry = None
variants = []
try:
    for side, obj in ear_objects.items():
        trial_keys[side] = editable_key(obj)
    if integration:
        trial_keys['head'] = editable_key(head)
    labels = ((selected['label'], selected['strength']),) if save_path else (('source', 0.), ('moderate', .7), ('full', 1.))
    for label, strength in labels:
        plans, all_host_offsets = {}, {}
        if save_path:
            all_host_offsets = {int(i): tuple(v) for i, v in selected['head_quality']['offsets_world_um'].items()}
            editable_support = set().union(*(visible-locked for visible, locked in host_scope.values()))
            assert set(all_host_offsets) <= editable_support
        for side in ear_objects:
            start = samples[side]
            visible = set(map(int, ear_scope[side]['exterior_vertices']))
            locked = set(ear_scope[side]['immutable_root_vertices'])
            if save_path:
                known = selected['results'][side]
                moves = {int(i): Vector(v)*1e-6 for i, v in known['offsets_world_um'].items()}
                diagnostics = known['native_diagnostics']
            elif strength and integration:
                host_visible, host_locked = host_scope[side]
                host, moves, diagnostics = plan_c140_ear_integration(
                    dict(enumerate(head_sample[0])), dict(enumerate(start[0])), head_adjacency, adjacencies[side],
                    host_visible, visible, host_locked, locked, side, strength,
                )
                assert isinstance(host, dict) and set(host) <= host_visible-host_locked
                assert not (set(host) & all_host_offsets.keys())
                assert all(Vector(v).length <= .003001 and all(map(isfinite, v)) for v in host.values())
                all_host_offsets.update(round_moves(host))
            elif strength:
                moves, diagnostics = plan_c140_ear(dict(enumerate(start[0])), adjacencies[side], visible, locked, side, strength)
            else:
                moves, diagnostics = {}, {}
            assert isinstance(moves, dict) and isinstance(diagnostics, dict)
            assert set(moves) <= visible-locked
            assert all(Vector(v).length <= .003301 and all(map(isfinite, v)) for v in moves.values())
            plans[side] = (round_moves(moves), diagnostics)
        live_parts = dict(parts)
        head_quality = {}
        if integration:
            deformed_host = apply_offsets(head, trial_keys['head'], all_host_offsets, head_sample)
            live_parts[head.name] = deformed_host
            head_quality = {
                'reversed_triangles': reversed_triangles(head_sample, deformed_host, all_host_offsets.keys()),
                'new_self_crossings': sorted(intrinsic(deformed_host)-head_intrinsic),
                'offsets_world_um': all_host_offsets,
            }
        results = {}
        for side, obj in ear_objects.items():
            start = samples[side]
            rounded, diagnostics = plans[side]
            deformed = apply_offsets(obj, trial_keys[side], rounded, start)
            cross = sorted(intrinsic(deformed)-intrinsic(start))
            reversed_faces = reversed_triangles(start, deformed, rounded.keys())
            new_contact = {name: sorted(pairs(deformed, part)-baseline_contacts[side][name])
                           for name, part in live_parts.items()}
            new_contact = {name: pair for name, pair in new_contact.items() if pair}
            sections = form_sections(side, deformed, live_parts[head.name] if integration else None)
            results[side] = {
                'technical_pass': not (cross or reversed_faces or new_contact), 'native_diagnostics': diagnostics,
                'self_crossings': cross, 'new_component_contact_pairs': new_contact, 'reversed_triangles': reversed_faces,
                'offsets_world_um': rounded,
            }
            if integration:
                results[side]['visible_profile_sections'] = sections
                results[side]['outward_section_deltas_mm'] = {name: value[0]-before_depth[side][name][0]
                                                              for name, value in sections.items() if name in before_depth[side]}
            else:
                results[side]['outward_section_deltas_mm'] = {name: value-before_depth[side][name]
                                                              for name, value in sections.items() if name in before_depth[side]}
        if not integration:
            assert bc.evaluated_mesh_fingerprint(head) == known_head
        assert all(bc.evaluated_mesh_fingerprint(scene.objects[n]) == h for n,h in protected.items())
        row = {'label': label, 'strength': strength, 'results': results,
               'technical_pass': all(ear['technical_pass'] for ear in results.values())
               and not head_quality.get('reversed_triangles') and not head_quality.get('new_self_crossings'),
               'head_quality': head_quality}
        if save_path:
            assert row['technical_pass'] and json.loads(json.dumps(results)) == selected['results']
            trial_keys['head'][0].name = 'Tarin Vey concha and ear attachment'
            for side in ear_objects:
                trial_keys[side][0].name = 'Tarin Vey inner ear integration'
            saved_geometry = ear_foundation_snapshot(scene)
            assert saved_geometry['mouth_aperture'] == source_snapshot['mouth_aperture']
            assert saved_geometry['shape_keys'][:-1] == source_snapshot['shape_keys']
            for obj in ear_objects.values():
                before = source_snapshot['ear_shape_keys'][obj.name]
                if before:
                    assert saved_geometry['ear_shape_keys'][obj.name][:-1] == before
            assert not Path(save_path).exists()
            bpy.ops.wm.save_as_mainfile(filepath=save_path, check_existing=False, copy=True)
        elif row['technical_pass']:
            row['renders'] = render(label)
        variants.append(row)
finally:
    for side, (shape, base, original) in trial_keys.items():
        obj = head if side == 'head' else ear_objects[side]
        obj.shape_key_remove(shape)
        if original:
            obj.shape_key_remove(base)
    bpy.context.view_layer.update()
assert all(bc.evaluated_mesh_fingerprint(obj) == known_meshes[obj.name] for obj in ear_objects.values())
assert bc.evaluated_mesh_fingerprint(head) == known_head
with open(report_path, 'x') as output:
    json.dump({'source_restored': True, 'variants': variants,
               'visible_head_support': {side: len(visible-locked) for side, (visible, locked) in host_scope.items()},
               'saved_geometry_snapshot': saved_geometry}, output)
print('__ORCH_JSON__:' + json.dumps({'ear_count': len(ear_objects), 'detail_views': len(detail),
                                     'passes': [row['label'] for row in variants if row['technical_pass']]}))
