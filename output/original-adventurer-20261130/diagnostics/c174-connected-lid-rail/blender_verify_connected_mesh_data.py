from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
from struct import pack

from mathutils import Vector


def ordered_face(ids):
    ids = list(ids)
    start = ids.index(min(ids))
    return tuple(ids[start:] + ids[:start])


def visible_body_points(obj, count):
    result = sha256()
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    try:
        for v in mesh.vertices[:count]:
            result.update(pack('<fff', *(evaluated.matrix_world @ v.co)))
    finally:
        evaluated.to_mesh_clear()
    return result.hexdigest()


def fixed_meshes():
    return {obj.name: bc.evaluated_mesh_fingerprint(obj) for obj in scene.objects if obj.type == 'MESH' and obj != body}


def read_face(poly):
    face = ordered_face(poly.vertices)
    loops_by_point = dict(zip(poly.vertices, poly.loop_indices, strict=True))
    return {
        'face': face, 'material': poly.material_index, 'smooth': poly.use_smooth,
        'uv': {layer.name: [list(layer.uv[loops_by_point[i]].vector) for i in face] for layer in mesh.uv_layers},
    }


body = scene.objects['SM_BaseBody']
mesh = body.data
n, f = original_counts
geometry = visible_body_points(body, n)
fixed = fixed_meshes()
current_faces = {ordered_face(poly.vertices): read_face(poly) for poly in mesh.polygons}
assert len(current_faces) == len(mesh.polygons)
material_slots = [slot.material.name if slot.material else None for slot in body.material_slots]
if mode == 'source':
    insertable_edges = {frozenset(ends) for ends in inserted_connections.values()}
    affected = {}
    untouched = {}
    for face, metadata in current_faces.items():
        selected = sum(frozenset(edge) in insertable_edges for edge in zip(face, (*face[1:], face[0])))
        if selected:
            assert selected == 2
            affected[face] = metadata
        else:
            untouched[face] = metadata
    assert len(affected) == 128 and len(untouched) + len(affected) == f
    with Path(baseline_path).open('x') as output:
        json.dump({'affected': list(affected.values()), 'untouched': list(untouched.values()),
                   'geometry': geometry, 'fixed': fixed, 'material_slots': material_slots}, output, separators=(',', ':'))
    result = {'saved_source': True}
else:
    source = json.loads(Path(baseline_path).read_text())
    assert geometry == source['geometry'] and fixed == source['fixed'] and material_slots == source['material_slots']
    affected = {frozenset(info['face']): info for info in source['affected']}
    unaffected_count = 0
    inserted_quads = Counter()
    max_uv_error = 0.
    max_new_weight_error = 0.
    vtx_weights = {v.index: {group.group: group.weight for group in v.groups} for v in mesh.vertices}
    for info in source['untouched']:
        face = tuple(info['face'])
        now = current_faces.pop(face)
        assert now['material'] == info['material'] and now['smooth'] == info['smooth'] and now['uv'] == info['uv']
        unaffected_count += 1
    for k, part in current_faces.items():
        assert len(k) == 4
        inserted = set(k).intersection(inserted_connections)
        assert len(inserted) == 2
        source_face = frozenset(set(k) - inserted | {a for i in inserted for a in inserted_connections[i]})
        parent = affected[source_face]
        assert part['material'] == parent['material'] and part['smooth'] == parent['smooth']
        inserted_quads[source_face] += 1
        for layer, values in part['uv'].items():
            original_uv = dict(zip(parent['face'], parent['uv'][layer], strict=True))
            for i, uv in zip(k, values, strict=True):
                if i in inserted:
                    a, b = inserted_connections[i]
                    target = (Vector(original_uv[a]) + Vector(original_uv[b])) * .5
                else:
                    target = Vector(original_uv[i])
                max_uv_error = max(max_uv_error, (Vector(uv) - target).length)
    for i, (a, b) in inserted_connections.items():
        actual = vtx_weights[i]
        first, last = vtx_weights[a], vtx_weights[b]
        for group in actual.keys() | first.keys() | last.keys():
            wanted = .5 * (first.get(group, 0.) + last.get(group, 0.))
            max_new_weight_error = max(max_new_weight_error, abs(actual.get(group, 0.) - wanted))
    assert len(inserted_quads) == 128 and set(inserted_quads.values()) == {2}
    assert max_uv_error < 1e-7 and max_new_weight_error < 1e-7
    result = {
        'gate': 'PASS', 'unchanged_original_face_count': unaffected_count,
        'split_source_quads': len(inserted_quads), 'inserted_quads_per_original': 2,
        'evaluated_original_vertices_exact': True, 'other_meshes_exact': len(fixed),
        'original_uvs_exact': True, 'max_inserted_uv_error': max_uv_error,
        'max_inserted_weight_error': max_new_weight_error, 'original_materials_and_smoothing_exact': True,
    }
print('__ORCH_JSON__:' + json.dumps(result, separators=(',', ':')))
