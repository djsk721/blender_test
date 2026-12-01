from array import array
from hashlib import sha256
from pathlib import Path


def complexion_snapshot(scene):
    body = scene.objects['SM_BaseBody']
    material = body.data.materials[body.data.polygons[257].material_index]
    nodes = material.node_tree.nodes
    weights = body.data.color_attributes.get('Tarin Complexion')
    proof = temple_uv_snapshot(scene)
    proof['material'] = material.name
    proof['material_links'] = sorted(
        (edge.from_node.name, edge.from_socket.identifier, edge.to_node.name, edge.to_socket.identifier)
        for edge in material.node_tree.links
    )
    if weights is not None:
        colors = array('f', [0.]) * (4 * len(weights.data))
        weights.data.foreach_get('color', colors)
        proof['linear_color_sha256'] = sha256(colors.tobytes()).hexdigest()
        proof['region_color_attribute'] = (weights.domain, weights.data_type, len(weights.data))
        assert nodes['Tarin Complexion Factors'].layer_name == weights.name
    return proof


body = scene.objects['SM_BaseBody']
mesh = body.data
before = complexion_snapshot(scene)
assert all(before[key] == value for key, value in expected.items() if key != 'other_meshes')
assert 'linear_color_sha256' not in before
slot = mesh.polygons[257].material_index
original = mesh.materials[slot]
assert original.name == 'Tarin_Umber.001'
facial_mix = original.node_tree.nodes['Mix (Legacy)']
assert facial_mix.blend_type == 'MIX' and not facial_mix.inputs[1].is_linked
assert facial_mix.inputs[0].links[0].from_node == original.node_tree.nodes['Image Texture']
assert facial_mix.inputs[2].links[0].from_node == original.node_tree.nodes['Image Texture']
digest_other = {obj.name: bc.evaluated_mesh_fingerprint(obj)
                for obj in scene.objects if obj.type == 'MESH' and obj != body}
assert expected['other_meshes'] == digest_other
deps = bpy.context.evaluated_depsgraph_get()
checked = body.evaluated_get(deps)
assert len(checked.data.vertices) == len(mesh.vertices)
points = [tuple((checked.matrix_world @ vertex.co) * 1000.) for vertex in checked.data.vertices]
focus = bc.face_focus_boxes(scene)
frame = {'min': [-.537, -.2685, 0.], 'max': [.537, .2685, 1.79],
         'center': [0., 0., .895], 'size': [1.074, .537, 1.79]}
detail = {'face_color_close': {'target': [0., -.053, 1.625], 'offset': [.131, -.31, .019], 'lens': 78.}}


def render(label):
    images = bt.render_standard_views(
        scene, render_dir, label, views=list(focus), res=(480, 600), samples=12,
        focus_boxes=focus, use_gpu=True, mode='lookdev', verify_framing=True, comparison_bounds=frame,
    )['renders']
    images += bt.render_standard_views(
        scene, render_dir, label + '_detail', views=list(detail), res=(672, 624), samples=12,
        focus_boxes=detail, use_gpu=True, mode='lookdev', verify_framing=True, comparison_bounds=frame,
    )['renders']
    for img in images:
        img['sha256'] = sha256(Path(img['path']).read_bytes()).hexdigest()
    return images


variants = [{'label': 'source', 'technical_pass': True, 'renders': render('source')}]
attribute = mesh.color_attributes.new(name='Tarin Complexion', type='FLOAT_COLOR', domain='POINT')
material = original.copy()
material.name = 'Tarin Umber with complexion'
tree = material.node_tree
attribute_node = tree.nodes.new('ShaderNodeVertexColor')
attribute_node.name = 'Tarin Complexion Factors'
attribute_node.label = 'Linear RGB pigment factors by point'
attribute_node.layer_name = attribute.name
multiply = tree.nodes.new('ShaderNodeMixRGB')
multiply.name = 'Tarin Skin Pigment'
multiply.label = 'Regional pigment before the brow and scar projection'
multiply.blend_type = 'MULTIPLY'
multiply.inputs[0].default_value = 1.
multiply.inputs[1].default_value = facial_mix.inputs[1].default_value
tree.links.new(attribute_node.outputs['Color'], multiply.inputs[2])
tree.links.new(multiply.outputs['Color'], tree.nodes['Mix (Legacy)'].inputs[1])
mesh.materials[slot] = material

try:
    for label, strength in (('moderate', .65), ('full', 1.)):
        rows = [tuple(tarin_complexion_factors(*point, strength)) for point in points]
        assert all(len(row) == 3 and all(.699999 <= channel <= 1.220001 for channel in row) for row in rows)
        painted = [point for point, row in zip(points, rows, strict=True)
                   if any(abs(channel - 1.) > .001 for channel in row)]
        assert len(painted) > 100
        assert all(1545 < point[2] < 1735 and point[1] < -26 for point in painted)
        mean = [sum(row[channel] for row in rows) / len(rows) for channel in range(3)]
        assert all(.95 <= channel <= 1.05 for channel in mean)
        attribute.data.foreach_set('color', array('f', (v for row in rows for v in (*row, 1.))))
        mesh.update()
        body.update_tag(refresh={'DATA'})
        bpy.context.view_layer.update()
        snapshot = complexion_snapshot(scene)
        assert all(snapshot[key] == expected[key] for key in expected if key != 'other_meshes')
        assert snapshot['region_color_attribute'] == ('POINT', 'FLOAT_COLOR', len(mesh.vertices))
        assert len(snapshot['material_links']) == len(before['material_links']) + 2
        variants.append({
            'label': label, 'strength': strength, 'technical_pass': True, 'renders': render(label),
            'painted_points': len(painted), 'mean_rgb_factors': mean, 'snapshot': snapshot,
            'painted_bounds_mm': [
                [min(point[axis] for point in painted), max(point[axis] for point in painted)]
                for axis in range(3)
            ],
        })
finally:
    mesh.materials[slot] = original
    mesh.color_attributes.remove(attribute)
    bpy.data.materials.remove(material)
    mesh.update()
    body.update_tag(refresh={'DATA'})
    bpy.context.view_layer.update()
assert complexion_snapshot(scene) == before
assert all(bc.evaluated_mesh_fingerprint(scene.objects[name]) == value for name, value in digest_other.items())
with open(report_path, 'x') as output:
    json.dump({'source_restored': True, 'variants': variants}, output)
print('__ORCH_JSON__:' + json.dumps({'source_restored': True, 'variants': len(variants)}))
