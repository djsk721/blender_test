from pathlib import Path

body = scene.objects['SM_BaseBody']
mesh = body.data
before = complexion_snapshot(scene)
assert all(before[key] == value for key, value in expected.items() if key != 'other_meshes')
slot = mesh.polygons[257].material_index
original = mesh.materials[slot]
assert original.name == 'Tarin_Umber.001'
digest_other = {obj.name: bc.evaluated_mesh_fingerprint(obj)
                for obj in scene.objects if obj.type == 'MESH' and obj != body}
assert expected['other_meshes'] == digest_other


def measure_principled(material):
    node = material.node_tree.nodes['Principled BSDF']
    assert all(not node.inputs[name].is_linked for name in expected_principled)
    return {name: node.inputs[name].default_value for name in expected_principled}


baseline = measure_principled(original)
assert all(abs(value - expected_principled[name]) < 1e-6 for name, value in baseline.items())
focus = bc.face_focus_boxes(scene)
frame = {'min': [-.537, -.2685, 0.], 'max': [.537, .2685, 1.79],
         'center': [0., 0., .895], 'size': [1.074, .537, 1.79]}
detail = {'face_color_close': {'target': [0., -.053, 1.625], 'offset': [.131, -.31, .019], 'lens': 78.}}
variants = [] if save_path else [
    {'label': 'source', 'technical_pass': True, 'renders': render('source'), 'principled': baseline}]
saved_candidate = None
material = original.copy()
material.name = 'Tarin Umber with softened sheen'
mesh.materials[slot] = material
try:
    candidates = (selected_finish['label'],) if save_path else authored_variants
    for label in candidates:
        authored = authored_variants[label]
        node = material.node_tree.nodes['Principled BSDF']
        for name, value in authored.items():
            node.inputs[name].default_value = value
        bpy.context.view_layer.update()
        actual = measure_principled(material)
        assert all(abs(actual[name] - value) < 1e-6 for name, value in (baseline | authored).items())
        snapshot = complexion_snapshot(scene)
        assert all(snapshot[key] == value for key, value in before.items() if key != 'material')
        candidate = {'label': label, 'technical_pass': True, 'principled': actual}
        if save_path:
            assert actual == selected_finish['principled']
            saved_candidate = {'material': snapshot, 'principled': actual}
            assert not Path(save_path).exists()
            bpy.ops.wm.save_as_mainfile(filepath=save_path, check_existing=False, copy=True)
        else:
            candidate['renders'] = render(label)
        variants.append(candidate)
finally:
    mesh.materials[slot] = original
    bpy.data.materials.remove(material)
    bpy.context.view_layer.update()
assert complexion_snapshot(scene) == before and measure_principled(original) == baseline
assert all(bc.evaluated_mesh_fingerprint(scene.objects[name]) == value for name, value in digest_other.items())
with open(report_path, 'x') as output:
    json.dump({'source_restored': True, 'variants': variants, 'saved_candidate': saved_candidate}, output)
print('__ORCH_JSON__:' + json.dumps({'source_restored': True, 'variants': len(variants)}))
