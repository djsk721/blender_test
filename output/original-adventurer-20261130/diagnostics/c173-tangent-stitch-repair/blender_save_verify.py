from hashlib import sha256
from pathlib import Path
from struct import pack

from mathutils import Vector
from mathutils.bvhtree import BVHTree


body = scene.objects['SM_BaseBody']
key_name = 'Tarin orbital stitch fan repair'
offsets = {int(i): Vector(value) * 1e-6 for i, value in raw_offsets.items()}
assert offsets and not set(offsets).intersection(protected)

def collect_body():
    ob = body.evaluated_get(bpy.context.evaluated_depsgraph_get())
    geometry = ob.to_mesh()
    try:
        geometry.calc_loop_triangles()
        points = [ob.matrix_world @ v.co for v in geometry.vertices]
        triangles = [tuple(t.vertices) for t in geometry.loop_triangles]
        owners = [t.polygon_index for t in geometry.loop_triangles]
        polygons = [set(f.vertices) for f in geometry.polygons]
        tree = BVHTree.FromPolygons(points, triangles, all_triangles=True)
        local = {i for i, polygon in enumerate(polygons) if polygon & offsets.keys()}
        overlaps = sorted({
            tuple(sorted((owners[a], owners[b]))) for a, b in tree.overlap(tree)
            if (owners[a] in local or owners[b] in local)
            and polygons[owners[a]].isdisjoint(polygons[owners[b]])
        })
        return points, tree, overlaps
    finally:
        ob.to_mesh_clear()

def inherited_body():
    mesh = body.data
    h = sha256()
    for f in mesh.polygons:
        h.update(pack('<III', f.index, len(f.vertices), f.material_index))
        h.update(pack('<' + 'I' * len(f.vertices), *f.vertices))
    for layer in mesh.uv_layers:
        h.update(layer.name.encode())
        for element in layer.uv:
            h.update(pack('<ff', *element.vector))
    for v in mesh.vertices:
        h.update(pack('<Ifff', v.index, *v.co))
        for weight in v.groups:
            h.update(pack('<If', weight.group, weight.weight))
    for material in mesh.materials:
        h.update(material.name.encode())
    for key in mesh.shape_keys.key_blocks:
        if key.name == key_name:
            continue
        h.update(key.name.encode() + key.relative_key.name.encode())
        h.update(pack('<f?ff', key.value, key.mute, key.slider_min, key.slider_max))
        for value in key.data:
            h.update(pack('<fff', *value.co))
    return h.hexdigest()

def inherited_objects():
    return {
        obj.name: [bc.evaluated_mesh_fingerprint(obj), [list(row) for row in obj.matrix_world],
                   [slot.material.name if slot.material else None for slot in obj.material_slots]]
        for obj in scene.objects if obj.type == 'MESH' and obj != body
    }

def lips(tree):
    found = {}
    for label, xangle in (('front', 0.), ('right', .25), ('left', -.25)):
        direction = Vector((xangle, 1., 0.)).normalized()
        holes = []
        for x in range(-135, 136):
            for z in range(158090, 158410, 5):
                point = Vector((x * .0001, -.077, z * 1e-5)) - direction * .145
                contact = tree.ray_cast(point, direction, .24)[0]
                if contact is None or contact.y > -.044:
                    holes.append((x, z))
        found[label] = {'gap_samples': len(holes), 'area_mm2': len(holes) * .005,
                        'sample_signature': sha256(repr(holes).encode()).hexdigest()}
    return found

native_stack = body.data.shape_keys.key_blocks
points, tree, overlaps = collect_body()
digest = inherited_body()
static = inherited_objects()
mouth = lips(tree)
assert mouth == expected_aperture, (mode, mouth, expected_aperture)
if mode == 'save':
    assert key_name not in native_stack
    original = {'points': [list(v) for v in points], 'body_sha256': digest, 'objects': static, 'overlaps': overlaps,
                'stack_count': len(native_stack), 'mouth': mouth}
    with Path(before_path).open('x') as f:
        json.dump(original, f, separators=(',', ':'))
    key = body.shape_key_add(name=key_name, from_mix=False)
    key.relative_key = body.data.shape_keys.reference_key
    inverse = body.matrix_world.to_3x3().inverted()
    for index, reference in enumerate(key.relative_key.data):
        offset = offsets.get(index)
        key.data[index].co = reference.co if offset is None else reference.co + inverse @ offset
    key.value = 1.
    body.update_tag(refresh={'DATA'})
    bpy.context.view_layer.update()
    immediate, check_tree, check_overlaps = collect_body()
    immediate_deltas = [current - prior for current, prior in zip(immediate, points, strict=True)]
    assert max((delta - offsets.get(i, Vector())).length for i, delta in enumerate(immediate_deltas)) < 7e-7
    assert lips(check_tree) == expected_aperture
    assert not (set(check_overlaps) - set(overlaps))
    assert not Path(artifact_path).exists()
    assert 'FINISHED' in bpy.ops.wm.save_as_mainfile(filepath=artifact_path, compress=True, copy=True)
    report = {'saved': artifact_path}
else:
    original = json.loads(Path(before_path).read_text())
    assert digest == original['body_sha256'], 'changed inherited mesh structure or shape keys'
    assert static == original['objects'], [name for name in static if static[name] != original['objects'].get(name)]
    assert mouth == original['mouth']
    assert len(native_stack) == original['stack_count'] + 1
    key = native_stack[key_name]
    assert key.relative_key == body.data.shape_keys.reference_key and abs(key.value - 1.) < 1e-7
    actual = [point - Vector(old) for point, old in zip(points, original['points'], strict=True)]
    error = max((actual[i] - value).length for i, value in offsets.items())
    outside = max(v.length for i, v in enumerate(actual) if i not in offsets)
    locked_drift = max(actual[i].length for i in protected)
    assert max(error, outside, locked_drift) < 7e-7
    new_overlaps = set(map(tuple, overlaps)) - set(map(tuple, original['overlaps']))
    assert not new_overlaps
    areas = {}
    for label, (ids, normal, expected) in expected_fans.items():
        a, b, c = (points[i] for i in ids)
        area = (b - a).cross(c - a).dot(Vector(normal).normalized()) * .5e6
        assert area > .10 and abs(area - expected) < .003
        areas[label] = area
    report = {
        'gate': 'PASS', 'edited_vertices': len(offsets), 'unchanged_previous_shape_keys': original['stack_count'],
        'max_offset_error_m': error, 'maximum_outside_drift_m': outside, 'maximum_locked_drift_m': locked_drift,
        'unchanged_other_meshes': len(static), 'original_topology_uv_material_and_weights_preserved': True,
        'new_nonadjacent_overlaps': [], 'absolute_mouth_aperture': mouth, 'corrected_stitch_signed_areas_mm2': areas,
    }
print('__ORCH_JSON__:' + json.dumps(report))
