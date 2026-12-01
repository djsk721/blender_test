from array import array
from hashlib import sha256
from math import floor
from pathlib import Path


def temple_uv_snapshot(scene):
    body = scene.objects['SM_BaseBody']
    mesh = body.data
    material = mesh.materials[mesh.polygons[257].material_index]
    image = material.node_tree.nodes['Image Texture'].image
    return {
        'body_evaluated_geometry': bc.evaluated_mesh_fingerprint(body),
        'body_shape_keys': shape_key_fingerprint(body),
        'uv_layer_sha256': {uv.name: sha256(repr([tuple(entry.uv) for entry in uv.data]).encode()).hexdigest()
                            for uv in mesh.uv_layers},
        'packed_image_sha256': sha256(image.packed_file.data).hexdigest(),
    }


head = scene.objects['SM_BaseBody']
assert bc.evaluated_mesh_fingerprint(head) == expected['body_evaluated_geometry']
assert shape_key_fingerprint(head) == expected['shape_keys']
mesh = head.data
layer = mesh.uv_layers['AnteriorBrowProjection']
face_loops = {i: list(mesh.polygons[i].loop_indices) for i in (257, 258)}
face_vertices = {i: list(mesh.polygons[i].vertices) for i in face_loops}
assert all(len(loops) == 4 for loops in face_loops.values())
locked_uvs = {uv.name: [tuple(entry.uv) for entry in uv.data] for uv in mesh.uv_layers if uv != layer}
original = [tuple(entry.uv) for entry in layer.data]
allowed = {i for loops in face_loops.values() for i in loops}
coordinates = {i: original[i] for i in allowed}
material = mesh.materials[mesh.polygons[257].material_index]
assert material.name == 'Tarin_Umber.001' and mesh.materials[mesh.polygons[258].material_index] == material
texture = material.node_tree.nodes['Image Texture']
image = texture.image
assert image.name == 'Tarin_BrowArcs_Scar' and image.packed_file
packed_sha = sha256(image.packed_file.data).hexdigest()
width, height = image.size
pixels = array('f', [0.]) * len(image.pixels)
image.pixels.foreach_get(pixels)


def transparent_alpha(u, v):
    x = max(0, min(width-1, floor(u*width)))
    y = max(0, min(height-1, floor(v*height)))
    return pixels[(y*width+x)*4+3]


offsets, diagnostic = plan_c140_temple_uv(face_loops, coordinates, transparent_alpha)
assert set(offsets) == allowed and isinstance(diagnostic, dict)
if save_path:
    assert json.loads(json.dumps(offsets)) == selected
assert all(0.01 <= u <= .99 and .01 <= v <= .99 for u, v in offsets.values())
for i, f in face_loops.items():
    mapped = [offsets[loop] for loop in f]
    area = sum(a[0]*b[1]-b[0]*a[1] for a, b in zip(mapped, mapped[1:]+mapped[:1]))
    assert abs(area) > 1e-9
shared = set(face_vertices[257]) & set(face_vertices[258])
assert len(shared) == 2
for vertex in shared:
    assert offsets[face_loops[257][face_vertices[257].index(vertex)]] == offsets[face_loops[258][face_vertices[258].index(vertex)]]
left, right = min(u for u, v in offsets.values()), max(u for u, v in offsets.values())
bottom, top = min(v for u, v in offsets.values()), max(v for u, v in offsets.values())
padding = [(x, y) for x in range(floor(left*width)-3, floor(right*width)+4)
           for y in range(floor(bottom*height)-3, floor(top*height)+4)]
assert padding and all(0 <= x < width and 0 <= y < height for x, y in padding)
assert max(pixels[4*(y*width+x)+3] for x, y in padding) == 0.

focus = bc.face_focus_boxes(scene)
target = [.058, -.038, 1.676]
focus['temple_detail'] = {'target': target, 'offset': [.26, -.23, .017], 'lens': 120.}
frame = {'min': [-.537, -.2685, 0.], 'max': [.537, .2685, 1.79],
         'center': [0., 0., .895], 'size': [1.074, .537, 1.79]}


def render(label):
    images = bt.render_standard_views(
        scene, render_dir, label, views=list(focus), res=(480, 600), samples=12, focus_boxes=focus,
        use_gpu=True, mode='lookdev', verify_framing=True, comparison_bounds=frame,
    )['renders']
    for image in images:
        image['sha256'] = sha256(Path(image['path']).read_bytes()).hexdigest()
    return images


variants = [] if save_path else [{'label': 'source', 'technical_pass': True, 'renders': render('source')}]
saved_snapshot = None
try:
    for i, uv in offsets.items():
        layer.data[i].uv = uv
    mesh.update()
    bpy.context.view_layer.update()
    assert {i for i, entry in enumerate(layer.data) if tuple(entry.uv) != original[i]} == allowed
    assert all([tuple(entry.uv) for entry in mesh.uv_layers[name].data] == data for name, data in locked_uvs.items())
    assert bc.evaluated_mesh_fingerprint(head) == expected['body_evaluated_geometry']
    assert shape_key_fingerprint(head) == expected['shape_keys']
    assert sha256(image.packed_file.data).hexdigest() == packed_sha
    if save_path:
        assert not Path(save_path).exists()
        saved_snapshot = temple_uv_snapshot(scene)
        bpy.ops.wm.save_as_mainfile(filepath=save_path, check_existing=False, copy=True)
    else:
        variants.append({'label': 'mapped', 'technical_pass': True, 'renders': render('mapped')})
finally:
    for i in allowed:
        layer.data[i].uv = original[i]
    mesh.update()
    bpy.context.view_layer.update()
assert [tuple(entry.uv) for entry in layer.data] == original
assert all(bc.evaluated_mesh_fingerprint(scene.objects[name]) == fingerprint
           for name, fingerprint in expected['other_meshes'].items())
with open(report_path, 'x') as output:
    json.dump({'source_restored': True, 'altered_faces': sorted(face_loops), 'packed_image_sha256': packed_sha,
               'padded_transparent_texels': len(padding), 'native_diagnostics': diagnostic,
               'secondary_uv_after': offsets, 'variants': variants, 'saved_snapshot': saved_snapshot}, output)
print('__ORCH_JSON__:' + json.dumps({'source_restored': True, 'updated_loops': len(allowed)}))
