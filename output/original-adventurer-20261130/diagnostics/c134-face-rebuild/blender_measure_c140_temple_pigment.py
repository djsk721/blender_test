from math import floor

from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import barycentric_transform


head = scene.objects['SM_BaseBody']
assert bc.evaluated_mesh_fingerprint(head) == expected['body_evaluated_geometry']
mesh_points, _, owners, _, tree = measure_mesh(head)
evaluated = head.evaluated_get(bpy.context.evaluated_depsgraph_get())
mesh = evaluated.to_mesh()

def describe(material):
    nodes = []
    for node in material.node_tree.nodes:
        data = {'name': node.name, 'type': node.bl_idname, 'label': node.label}
        if node.type == 'UVMAP':
            data['uv_map'] = node.uv_map
        if node.type == 'TEX_IMAGE' and node.image is not None:
            img = node.image
            data.update({'image': img.name, 'dimensions': list(img.size), 'packed': bool(img.packed_file),
                         'interpolation': node.interpolation})
        nodes.append(data)
    return {'nodes': nodes, 'links': [[link.from_node.name, link.from_socket.name,
                                      link.to_node.name, link.to_socket.name] for link in material.node_tree.links]}

def rgba(image, uv):
    w, h = image.size
    px = max(0, min(w-1, floor(uv.x*w)))
    py = max(0, min(h-1, floor(uv.y*h)))
    i = 4*(py*w+px)
    return {'image_pixel_bottom_left': [px, py], 'sample_rgba': list(image.pixels[i:i+4])}

report = {'materials': {}, 'pixels': {}}
try:
    mesh.calc_loop_triangles()
    for pixel, (object_name, face, x, y, z, _) in pixel_probes.items():
        assert object_name == head.name
        point, _, index, distance = tree.find_nearest(Vector((x*.001, y*.001, z*.001)))
        assert owners[index] == face and distance < .00008
        triangle = mesh.loop_triangles[index]
        material = mesh.materials[mesh.polygons[face].material_index]
        vertices = [mesh_points[i] for i in triangle.vertices]
        coordinates = {}
        for layer in mesh.uv_layers:
            v = [Vector((*layer.data[i].uv, 0.)) for i in triangle.loops]
            uv = barycentric_transform(point, *vertices, *v)
            coordinates[layer.name] = uv
        if material.name not in report['materials']:
            report['materials'][material.name] = describe(material)
        images = {}
        for node in material.node_tree.nodes:
            if node.type != 'TEX_IMAGE' or node.image is None:
                continue
            links = node.inputs['Vector'].links
            if not links or links[0].from_node.type != 'UVMAP':
                continue
            uv_map = links[0].from_node.uv_map
            if uv_map in coordinates:
                images[node.name] = rgba(node.image, coordinates[uv_map])
        report['pixels'][pixel] = {'face': face, 'material': material.name, 'uv': {n: list(uv)[:2] for n, uv in coordinates.items()},
                                   'direct_mask_samples': images}
finally:
    evaluated.to_mesh_clear()
with open(report_path, 'x') as output:
    json.dump(report, output)
print('__ORCH_JSON__:' + json.dumps({'shape_keys': len(head.data.shape_keys.key_blocks),
                                   'pixel_probes': len(report['pixels'])}))
