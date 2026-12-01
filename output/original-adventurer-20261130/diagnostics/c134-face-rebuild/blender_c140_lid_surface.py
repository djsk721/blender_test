from array import array
from collections import deque
from hashlib import sha256
from math import ceil, floor, hypot, isfinite
from pathlib import Path

from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import barycentric_transform


def srgb(linear):
    return 12.92*linear if linear <= .0031308 else 1.055*linear**(1./2.4)-.055


def assigned_pixels(mesh, patch, points, palette, fallback, width, height):
    layer = mesh.uv_layers['AnteriorBrowProjection']
    mesh.calc_loop_triangles()
    owners = {}
    for tri in mesh.loop_triangles:
        if tri.polygon_index not in patch:
            continue
        corners = [layer.data[loop].uv for loop in tri.loops]
        (ax,ay), (bx,by), (cx,cy) = [(uv.x*width-.5, uv.y*height-.5) for uv in corners]
        det = (by-cy)*(ax-cx)+(cx-bx)*(ay-cy)
        if abs(det) < 1e-9:
            continue
        data = [palette.get(i, fallback) for i in tri.vertices]
        depths = [points[i].y for i in tri.vertices]
        x_range = range(max(0,ceil(min(ax,bx,cx))), min(width-1,floor(max(ax,bx,cx)))+1)
        y_range = range(max(0,ceil(min(ay,by,cy))), min(height-1,floor(max(ay,by,cy)))+1)
        for y in y_range:
            for x in x_range:
                a = ((by-cy)*(x-cx)+(cx-bx)*(y-cy))/det
                b = ((cy-ay)*(x-cx)+(ax-cx)*(y-cy))/det
                weights = (a, b, 1.-a-b)
                if min(weights) < -1e-8:
                    continue
                i = y*width+x
                depth = sum(w * v for w,v in zip(weights, depths, strict=True))
                if i in owners and owners[i][0] <= depth:
                    continue
                owners[i] = (depth, tuple(sum(w * v for w,v in zip(weights, values, strict=True))
                                          for values in zip(*data, strict=True)))
    return {i: value for i, (_,value) in owners.items()}


def assert_clear_source_mask(texels, source_alpha, width, height, sw, sh):
    for i in texels:
        y,x = divmod(i, width)
        sx, sy = floor((x+.5)/width*sw), floor((y+.5)/height*sh)
        assert all(source_alpha[4*(j*sw+k)+3] == 0. for j in range(max(0,sy-1), min(sh,sy+2))
                   for k in range(max(0,sx-1), min(sw,sx+2))), (sx,sy)


def packed_image(name, path, buffer, width, height, colorspace):
    assert not path.exists()
    image = bpy.data.images.new(name, width=width, height=height, alpha=True)
    image.colorspace_settings.name = colorspace
    image.pixels.foreach_set(buffer)
    image.update()
    image.filepath_raw = str(path)
    image.file_format = 'PNG'
    image.save()
    bpy.data.images.remove(image)
    saved = bpy.data.images.load(str(path), check_existing=False)
    saved.colorspace_settings.name = colorspace
    saved.pack()
    assert tuple(saved.size) == (width,height) and bytes(saved.packed_file.data) == path.read_bytes()
    return saved


def bake_lid_textures(label, palette, fallback, width, height):
    directory = Path(texture_dir)
    directory.mkdir(exist_ok=True, parents=True)
    albedo = array('f', (*map(srgb, fallback[:3]),1.)) * (width*height)
    roughness = array('f', (fallback[3],)*3+(1.,)) * (width*height)
    for i, values in palette.items():
        albedo[4*i:4*i+4] = array('f', (*map(srgb, values[:3]),1.))
        roughness[4*i:4*i+4] = array('f', (values[3],)*3+(1.,))
    paths = {kind: directory / f'Tarin_Lower_Lid_{label}_{kind}.png' for kind in ('base_color','roughness')}
    images = {
        'base_color': packed_image(paths['base_color'].stem, paths['base_color'], albedo, width,height, 'sRGB'),
        'roughness': packed_image(paths['roughness'].stem, paths['roughness'], roughness, width,height, 'Non-Color'),
    }
    return images, {kind: {'path': str(path), 'sha256': sha256(path.read_bytes()).hexdigest()} for kind,path in paths.items()}


def bind_lower_lid_material(original, label, images):
    material = original.copy()
    material.name = f'Tarin Umber lower lid {label}'
    tree = material.node_tree
    nodes, links = tree.nodes, tree.links
    bsdf = nodes['Principled BSDF']
    base_node = nodes['Image Texture']
    base_node.image = images['base_color']
    base_node.label = 'Lower lid base color in the original projection'
    nodes.remove(nodes['Mix (Legacy)'])
    links.new(base_node.outputs['Color'], bsdf.inputs['Base Color'])
    rough_node = nodes.new('ShaderNodeTexImage')
    rough_node.name = 'Lower lid roughness'
    rough_node.image = images['roughness']
    rough_node.extension = base_node.extension
    links.new(nodes['UV Map'].outputs['UV'], rough_node.inputs['Vector'])
    separate = nodes.new('ShaderNodeSeparateColor')
    separate.mode = 'RGB'
    links.new(rough_node.outputs['Color'], separate.inputs['Color'])
    links.new(separate.outputs['Green'], bsdf.inputs['Roughness'])
    return material


def material_receipt():
    mesh = scene.objects['SM_BaseBody'].data
    original = mesh.materials[mesh.polygons[257].material_index]
    assert original.node_tree.nodes['Image Texture'].image.name == 'Tarin_BrowArcs_Scar'
    patch_slot = len(mesh.materials)-1
    material = mesh.materials[patch_slot]
    graph = material.node_tree
    shader = graph.nodes['Principled BSDF']
    return {
        'material_name': material.name,
        'polygon_ids': [f.index for f in mesh.polygons if f.material_index == patch_slot],
        'texture_sha256': {kind: sha256(graph.nodes[node].image.packed_file.data).hexdigest()
                           for kind,node in (('base_color','Image Texture'), ('roughness','Lower lid roughness'))},
        'texture_sizes': {node: list(graph.nodes[node].image.size)
                          for node in ('Image Texture','Lower lid roughness')},
        'graph': {name: shader.inputs[name].links[0].from_node.bl_idname for name in ('Base Color','Roughness')},
        'uv': graph.nodes['UV Map'].uv_map,
    }


body = scene.objects['SM_BaseBody']
mesh = body.data
eyes = {side: scene.objects['SM_Eye_Seated_' + side] for side in orbits}
assert candidate_receipt() == {'geometry': expected_geometry, 'optics': expected_optics}
source = measure_mesh(body)
source_points, _, _, faces, source_surface = source
skin_slot = mesh.polygons[257].material_index
original_skin = mesh.materials[skin_slot]
source_materials = [f.material_index for f in mesh.polygons]
assert set(source_materials) == {skin_slot}
original_nodes = original_skin.node_tree.nodes
source_image = original_nodes['Image Texture'].image
sw, sh = source_image.size
old_pixels = array('f', [0.]) * len(source_image.pixels)
source_image.pixels.foreach_get(old_pixels)
base_rgb = tuple(original_nodes['Mix (Legacy)'].inputs[1].default_value)[:3]
base_roughness = original_nodes['Principled BSDF'].inputs['Roughness'].default_value
unchanged = (*base_rgb, base_roughness)
registered = {
    side: [rows[(-c if source_points[rows[16][7]].z < source_points[rows[48][7]].z else c) % 64] for c in range(64)]
    for side,rows in orbits.items()
}
stations = {
    side: [{'column': c, 'ids': {r: row[r] for r in range(4,9)} if c <= 4 or c >= 29 else {}}
           for c,row in enumerate(rows)]
    for side,rows in registered.items()
}
allowed = {i for rows in stations.values() for station in rows for i in station['ids'].values()}
skin_neighborhood = {i for rows in registered.values() for row in rows for i in row[3:10]}
source_eyes = {side: measure_mesh(obj) for side,obj in eyes.items()}
eye_uv = {side: triangle_texture_coordinates(obj, source_eyes[side][1]) for side,obj in eyes.items()}
focus = bc.face_focus_boxes(scene)
detail = LID_TURN_DETAIL_CAMERAS
frame = {'min': [-.537,-.2685,0.], 'max': [.537,.2685,1.79],
         'center': [0.,0.,.895], 'size': [1.074,.537,1.79]}
source_sight = sight(source_surface, source_eyes)
variants = []
snapshot = None

for label in (() if active_label == 'source' else (active_label,)):
    candidate, notes = plan_tarin_lid_surface(stations, base_rgb, base_roughness, label)
    assert candidate and set(candidate) <= allowed
    palette = {i: tuple(values) for i,values in candidate.items() if tuple(values) != unchanged}
    assert palette and all(len(v)==4 and all(isfinite(c) and 0. <= c <= 1. for c in v) for v in palette.values())
    assert min(v[3] for v in palette.values()) >= .45 and max(v[3] for v in palette.values()) <= .80
    patch = {f.index for f in mesh.polygons if set(f.vertices).intersection(palette)}
    assert 257 not in patch and 258 not in patch and all(set(faces[i]) <= skin_neighborhood for i in patch)
    key = material = None
    images = {}
    try:
        if label == 'defined':
            basis = mesh.shape_keys.reference_key
            key = body.shape_key_add(name='Tarin Vey fair lower lid contour', from_mix=False)
            key.relative_key = basis
            key.value = 1.
            inv = body.matrix_world.to_3x3().inverted()
            zero = Vector()
            for i,v in enumerate(key.data):
                v.co = basis.data[i].co + inv @ (Vector(faired_offsets[i]) if i in faired_offsets else zero)
            body.update_tag(refresh={'DATA'})
            bpy.context.view_layer.update()
        changed = measure_mesh(body)
        current, _, _, polygons, surface = changed
        if label == 'defined':
            assert max((b-a-Vector(faired_offsets.get(i,(0.,0.,0.)))).length
                       for i,(a,b) in enumerate(zip(source_points, current, strict=True))) < 7e-7
        else:
            assert current == source_points
        assert polygons == faces
        visibility = sight(surface, source_eyes)
        assert visibility == (faired_visibility if label == 'defined' else source_sight)
        width,height = sw*3,sh*3
        pixels = assigned_pixels(mesh, patch, current, palette, unchanged, width,height)
        assert len(pixels) > 300
        assert_clear_source_mask(pixels, old_pixels, width,height, sw,sh)
        by_texture = {}
        if selection:
            assert set(selection['appearance']) == {'base_color','roughness'}
            for kind, texture in selection['appearance'].items():
                path = Path(texture['path'])
                assert sha256(path.read_bytes()).hexdigest() == texture['sha256']
                image = bpy.data.images.load(str(path), check_existing=False)
                image.colorspace_settings.name = 'sRGB' if kind == 'base_color' else 'Non-Color'
                image.pack()
                images[kind] = image
            by_texture = selection['appearance']
        else:
            images, by_texture = bake_lid_textures(label, pixels, unchanged, width,height)
        material = bind_lower_lid_material(original_skin, label, images)
        mesh.materials.append(material)
        updated_slot = len(mesh.materials)-1
        for i in patch:
            mesh.polygons[i].material_index = updated_slot
        mesh.update()
        bpy.context.view_layer.update()
        receipt = candidate_receipt()
        appearance = material_receipt()
        geometry = receipt['geometry']
        assert receipt['optics'] == expected_optics and geometry['skin_finish'] == expected_skin
        assert geometry['other_meshes'] == expected_geometry['other_meshes']
        assert geometry['mouth_aperture'] == expected_geometry['mouth_aperture']
        assert geometry['temple_uv']['uv_layer_sha256'] == expected_uv['uv_layer_sha256']
        assert geometry['temple_uv']['packed_image_sha256'] == expected_uv['packed_image_sha256']
        assert geometry['shape_keys'][:len(expected_geometry['shape_keys'])] == expected_geometry['shape_keys']
        assert all(f.material_index == (updated_slot if f.index in patch else skin_slot) for f in mesh.polygons)
        assert appearance['texture_sha256'] == {name: r['sha256'] for name,r in by_texture.items()}
        result = {
            'label': label, 'technical_pass': True, 'colored_vertices': len(palette),
            'uv_texels': len(pixels), 'surface_receipt': appearance, 'appearance': by_texture,
            'source_shape_or_verified_fair_sculpt': label, 'iris_visibility': visibility,
            'native_diagnostics': notes, 'geometry_fingerprint': geometry['body_evaluated_geometry'],
        }
        if selection:
            assert all(selection[k] == value for k,value in json.loads(json.dumps(result)).items())
            snapshot = {'body': receipt, 'appearance': appearance}
            assert not Path(save_path).exists()
            bpy.ops.wm.save_as_mainfile(filepath=save_path, copy=True, compress=True)
        else:
            result['renders'] = render_finish(label)
        variants.append(result)
    finally:
        for i in patch:
            mesh.polygons[i].material_index = skin_slot
        if material is not None:
            mesh.materials.pop(index=len(mesh.materials)-1)
            bpy.data.materials.remove(material)
        for image in images.values():
            bpy.data.images.remove(image)
        if key is not None:
            body.shape_key_remove(key)
        mesh.update()
        body.update_tag(refresh={'DATA'})
        bpy.context.view_layer.update()
assert candidate_receipt() == {'geometry': expected_geometry, 'optics': expected_optics}
if active_label == 'source':
    variants.insert(0, {'label': 'source', 'technical_pass': True, 'renders': render_finish('source')})
with open(report_path, 'x') as stream:
    json.dump({'source_restored': True, 'snapshot': snapshot, 'variants': variants}, stream)
print('__ORCH_JSON__:' + json.dumps({'source_restored': True, 'variants': [v['label'] for v in variants],
                                     'saved': bool(snapshot)}))
