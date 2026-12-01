from array import array
from hashlib import sha256
from math import hypot
from pathlib import Path


def production_face():
    snapshot = ear_foundation_snapshot(scene)
    other = snapshot['other_meshes']
    additional = set(other) - expected_geometry['other_meshes'].keys()
    for name in additional:
        obj = scene.objects[name]
        assert obj.is_shadow_catcher and any(c.name == 'COL_Studio' for c in obj.users_collection), name
        del other[name]
    return snapshot


original_face = production_face()
assert original_face == expected_geometry
assert temple_uv_snapshot(scene) == expected_uv
assert skin_finish_snapshot(scene, expected_skin) == expected_skin
eyes = [scene.objects['SM_Eye_Seated_' + side] for side in ('L', 'R')]
slots = [eye.material_slots[0] for eye in eyes]
original_materials = [slot.material for slot in slots]
original_links = [slot.link for slot in slots]
original = original_materials[0]
assert all(material == original for material in original_materials)
original_shader = original.node_tree.nodes['Principled BSDF']
texture_node = original_shader.inputs['Base Color'].links[0].from_node
image = texture_node.image
assert image.name == 'Tarin_Painted_Amber' and image.packed_file
width, height = image.size
assert (width, height) == (128, 128)
old_pixels = array('f', [0.]) * len(image.pixels)
image.pixels.foreach_get(old_pixels)
source_packed = sha256(image.packed_file.data).hexdigest()
source_uvs = [sha256(repr([tuple(uv.uv) for uv in eye.data.uv_layers.active.data]).encode()).hexdigest()
              for eye in eyes]
coordinates = []
for row in range(height):
    for column in range(width):
        u, v = (column+.5)/width, (row+.5)/height
        x, z = (u-.5)*36., (v-.5)*20.
        iris_or_apron = hypot(x, z) <= 6.1
        rear_map = u <= .21 and v >= .79
        coordinates.append((x, z, iris_or_apron, rear_map))

focus = bc.face_focus_boxes(scene)
frame = {'min': [-.537, -.2685, 0], 'max': [.537, .2685, 1.79],
         'center': [0, 0, .895], 'size': [1.074, .537, 1.79]}
detail = {'face_color_close': {'target': [0., -.053, 1.625], 'offset': [.131, -.31, .019], 'lens': 78.}}
variants = [{'label': 'source', 'technical_pass': True, 'renders': render('source')}]
after_source_render = production_face()
assert after_source_render == original_face, ('source render state',
    [key for key, value in after_source_render.items() if value != original_face[key]])
modified_material = original.copy()
modified_material.name = 'Tarin eye enamel with graded sclera'
shader = modified_material.node_tree.nodes['Principled BSDF']
working_node = shader.inputs['Base Color'].links[0].from_node
output_dir = Path(texture_dir)
output_dir.mkdir(exist_ok=True)
temporary_images = []
try:
    for slot in slots:
        slot.link = 'OBJECT'
        slot.material = modified_material
    for label, strength in (('moderate', .7), ('full', 1.)):
        pixels = array('f', old_pixels)
        for i, (x, z, iris_or_apron, rear_map) in enumerate(coordinates):
            if iris_or_apron or rear_map:
                continue
            start = i*4
            old_rgb = tuple(old_pixels[start:start+3])
            new_rgb = tuple(tarin_scleral_rgb(x, z, old_rgb, strength))
            assert len(new_rgb) == 3 and all(0. <= value <= 1. for value in new_rgb)
            assert max(abs(a-b) for a, b in zip(old_rgb, new_rgb)) < .300001
            pixels[start:start+3] = array('f', new_rgb)
        texture_path = output_dir / f'Tarin_Sclera_{label}.png'
        assert not texture_path.exists()
        preview = bpy.data.images.new('Temporary Tarin sclera source', width=width, height=height, alpha=False)
        temporary_images.append(preview)
        preview.colorspace_settings.name = image.colorspace_settings.name
        preview.pixels.foreach_set(pixels)
        preview.update()
        preview.filepath_raw = str(texture_path)
        preview.file_format = 'PNG'
        preview.save()
        texture = bpy.data.images.load(str(texture_path), check_existing=False)
        temporary_images.append(texture)
        texture.colorspace_settings.name = image.colorspace_settings.name
        texture.pack()
        packed = texture.packed_file.data
        assert sha256(packed).hexdigest() == sha256(texture_path.read_bytes()).hexdigest(), 'packed texture differs from its Blender PNG'
        stored = array('f', [0.]) * len(texture.pixels)
        texture.pixels.foreach_get(stored)
        protected_errors = [max(abs(stored[4*i+c]-old_pixels[4*i+c]) for c in range(3))
                            for i, (_, _, iris_or_apron, rear_map) in enumerate(coordinates) if iris_or_apron or rear_map]
        assert max(protected_errors) == 0., ('protected texture RGB drift', max(protected_errors), sum(value > 0 for value in protected_errors))
        changes = [max(abs(stored[4*i+c]-old_pixels[4*i+c]) for c in range(3))
                   for i in range(len(coordinates))]
        assert sum(value > .004 for value in changes) >= 200, ('insufficient paint change', sum(value > .004 for value in changes))
        working_node.image = texture
        bpy.context.view_layer.update()
        current = production_face()
        divergent = [key for key, value in current.items() if value != original_face[key]]
        meshes = [name for name, value in current['other_meshes'].items() if value != original_face['other_meshes'][name]]
        assert not divergent, ('face snapshot diverged', divergent, meshes)
        assert sha256(image.packed_file.data).hexdigest() == source_packed
        assert source_uvs == [sha256(repr([tuple(uv.uv) for uv in eye.data.uv_layers.active.data]).encode()).hexdigest()
                              for eye in eyes]
        variants.append({
            'label': label, 'strength': strength, 'technical_pass': True, 'renders': render(label),
            'texture': str(texture_path), 'texture_sha256': sha256(packed).hexdigest(),
            'changed_texels': sum(value > .004 for value in changes),
            'protected_texels': len(protected_errors), 'maximum_protected_rgb_drift': max(protected_errors),
            'maximum_rgb_delta': max(changes),
        })
finally:
    for slot, mode, material in zip(slots, original_links, original_materials, strict=True):
        slot.link = mode
        slot.material = material
    bpy.data.materials.remove(modified_material)
    for temporary in temporary_images:
        bpy.data.images.remove(temporary)
    bpy.context.view_layer.update()
assert production_face() == original_face
assert sha256(image.packed_file.data).hexdigest() == source_packed
with open(report_path, 'x') as handle:
    json.dump({'source_restored': True, 'source_eye_texture_sha256': source_packed,
               'original_iris_uv_sha256': source_uvs, 'variants': variants}, handle)
print('__ORCH_JSON__:' + json.dumps({'source_restored': True, 'variants': len(variants)}))
