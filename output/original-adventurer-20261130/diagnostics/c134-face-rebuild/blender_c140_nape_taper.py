from collections import defaultdict
from hashlib import sha256
from math import isfinite
from pathlib import Path

from mathutils import Vector
from mathutils.bvhtree import BVHTree


body = scene.objects['SM_BaseBody']
name = 'SM_Hair_CroppedScalp'
scalp = scene.objects[name]
assert bc.evaluated_mesh_fingerprint(body) == head_fingerprint
assert all(bc.evaluated_mesh_fingerprint(scene.objects[n]) == h for n, h in expected_meshes.items())
original = measure_mesh(scalp)
p, tri, _, faces, _ = original
face_sets = [set(face) for face in faces]
adjacency = defaultdict(set)
for face in faces:
    for a, b in zip(face, (*face[1:], face[0])):
        adjacency[a].add(b)
        adjacency[b].add(a)
visible = {i for i, pos in enumerate(p) if pos.y > .035 and abs(pos.x) < .052 and 1.615 < pos.z < 1.690}
locked = set(range(len(p))) - visible
assert visible

components = {obj.name: measure_mesh(obj) for obj in scene.objects if obj.type == 'MESH' and obj != scalp
              and obj.name.startswith(('SM_Ear_', 'SM_Hair_'))}
def pairs(sample, component):
    return {(sample[2][i], component[2][j]) for i, j in sample[-1].overlap(component[-1])}

baseline_components = {n: pairs(original, mesh) for n, mesh in components.items()}
baseline_overlaps = independent_overlaps(original)
skin = measure_mesh(body)
rear = Vector((0., -1., 0.))

def rear_skin(x, z):
    hit = skin[-1].ray_cast(Vector((x, .21, z)), rear, .25)[0]
    return None if hit is None else hit.y

def rear_edge(sample):
    report = {}
    for x in range(-48, 49, 4):
        heights = []
        clearance = []
        for z in range(1626, 1691):
            skin_y = rear_skin(x*.001, z*.001)
            hit = sample[-1].ray_cast(Vector((x*.001, .21, z*.001)), rear, .25)[0]
            if hit is not None and skin_y is not None and hit.y > skin_y:
                heights.append(z)
                clearance.append((hit.y-skin_y)*1000.)
        if heights:
            report[x] = {'edge_z_mm': min(heights), 'sampled_steps': heights,
                         'first_five_clearance_mm': clearance[:5]}
    return report

baseline_edge = rear_edge(original)
assert 0 in baseline_edge and len(baseline_edge) == 25
focus = bc.face_focus_boxes(scene)
side = focus['face_side']
focus['face_rear'] = {'target': side['target'], 'offset': (0., side['offset'][0], side['offset'][2]), 'lens': side['lens']}
focus['face_rear_quarter'] = {'target': side['target'], 'offset': (.13, .27, .014), 'lens': side['lens']}
frame = {'min': [-.537, -.2685, 0.], 'max': [.537, .2685, 1.79],
         'center': [0., 0., .895], 'size': [1.074, .537, 1.79]}

def render(label):
    data = bt.render_standard_views(
        scene, render_dir, label, views=list(focus), res=(480, 600), samples=12,
        focus_boxes=focus, use_gpu=False, mode='lookdev', verify_framing=True, comparison_bounds=frame,
    )['renders']
    for item in data:
        item['sha256'] = sha256(Path(item['path']).read_bytes()).hexdigest()
    return data

basis = scalp.data.shape_keys.reference_key
old_keys = tuple(scalp.data.shape_keys.key_blocks.keys())
key = scalp.shape_key_add(name='Temporary Tarin nape taper', from_mix=False)
key.relative_key, key.value = basis, 1.
inverse = scalp.matrix_world.to_3x3().inverted()
zero = Vector()

def trial(label, strength):
    if strength:
        authored, diagnostics = plan_nape_edge(dict(enumerate(p)), adjacency, visible, locked, rear_skin, strength)
        assert authored and set(authored) <= visible and isinstance(diagnostics, dict)
        assert all(Vector(d).length <= .012001 and all(map(isfinite, d)) for d in authored.values())
        moves = {i: Vector(round(value*1e6)*1e-6 for value in d) for i, d in authored.items()}
        moves = {i: d for i, d in moves.items() if d.length > 0.}
    else:
        moves, diagnostics = {}, {}
    for i, point in enumerate(key.data):
        point.co = basis.data[i].co + inverse @ moves.get(i, zero)
    scalp.update_tag(refresh={'DATA'})
    bpy.context.view_layer.update()
    sample = measure_mesh(scalp)
    assert sample[3] == faces and len(sample[0]) == len(p)
    assert all((a-b).length < 7e-7 for i, (a, b) in enumerate(zip(p, sample[0], strict=True)) if i not in moves)
    crossings = sorted(independent_overlaps(sample)-baseline_overlaps)
    third_part = {n: sorted(pairs(sample, mesh)-baseline_components[n]) for n, mesh in components.items()}
    edges = rear_edge(sample)
    lost_coverage = {x: sorted({z for z in baseline_edge[x]['sampled_steps'] if z >= row['edge_z_mm']}
                               - set(row['sampled_steps'])) for x, row in edges.items()}
    triangles = triangle_integrity(sample[0], set(moves))
    center = edges.get(0, {}).get('edge_z_mm', 0)-baseline_edge[0]['edge_z_mm']
    checks = {
        'no_new_scalp_self_crossings': not crossings,
        'no_new_ear_or_curl_crossings': not any(third_part.values()),
        'no_reversed_or_collapsed_triangles': not triangles['collapsed'] and not triangles['reversed'],
        'nape_coverage_continuous': edges.keys() == baseline_edge.keys() and not any(lost_coverage.values()),
        'center_edge_within_scope': (1 <= center <= 12) if strength else center == 0,
    }
    result = {'label': label, 'strength': strength, 'technical_pass': all(checks.values()), 'checks': checks,
              'scalp_edge': edges, 'center_lift_mm': center, 'lost_coverage': lost_coverage,
              'self_crossings': crossings, 'adjacent_components': third_part, 'triangles': triangles,
              'native_diagnostics': diagnostics, 'mesh_fingerprint': bc.evaluated_mesh_fingerprint(scalp),
              'offsets_world_um': {i: [round(a*1e6) for a in delta] for i, delta in moves.items()}}
    if result['technical_pass']:
        result['renders'] = render(label)
    return result

try:
    rows = [trial(label, strength) for label, strength in (('source', 0.), ('moderate', .7), ('full', 1.))]
    assert bc.evaluated_mesh_fingerprint(body) == head_fingerprint
    assert all(bc.evaluated_mesh_fingerprint(scene.objects[n]) == h for n, h in expected_meshes.items() if n != name)
finally:
    scalp.shape_key_remove(key)
    bpy.context.view_layer.update()
assert tuple(scalp.data.shape_keys.key_blocks.keys()) == old_keys
assert bc.evaluated_mesh_fingerprint(scalp) == expected_meshes[name]
with open(report_path, 'x') as output:
    json.dump({'source_restored': True, 'variants': rows, 'scoped_vertices': len(visible)}, output)
print('__ORCH_JSON__:' + json.dumps({'variants': len(rows), 'passed': [r['label'] for r in rows if r['technical_pass']]}))
