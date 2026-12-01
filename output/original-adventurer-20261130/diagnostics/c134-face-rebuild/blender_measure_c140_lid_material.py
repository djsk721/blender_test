from array import array
from collections import Counter
from hashlib import sha256

from mathutils import Vector
from mathutils.bvhtree import BVHTree


def input_description(socket):
    if socket.is_linked:
        link = socket.links[0]
        return {'from_node': link.from_node.name, 'from_socket': link.from_socket.identifier}
    value = getattr(socket, 'default_value', None)
    if value is None or isinstance(value, (str, bool, float, int)):
        return value
    return list(value)


body = scene.objects['SM_BaseBody']
assert bc.evaluated_mesh_fingerprint(body) == expected['body_evaluated_geometry']
mesh = body.data
mesh.calc_loop_triangles()
points, _, _, _, _ = measure_mesh(body)
ordered = {
    side: [rows[(-c if points[rows[16][7]].z < points[rows[48][7]].z else c) % 64] for c in range(64)]
    for side, rows in rails.items()
}
skin_slot = mesh.polygons[257].material_index
mat = mesh.materials[skin_slot]
nodes = mat.node_tree.nodes
mix = nodes['Mix (Legacy)']
image = nodes['Image Texture'].image
width, height = image.size
assert image.packed_file and image.name == 'Tarin_BrowArcs_Scar'
projection = mesh.uv_layers['AnteriorBrowProjection']
candidate_uvs = {layer.name: layer for layer in mesh.uv_layers}
skin_columns = set(range(29, 64)) | set(range(5))
registered = {
    rows[c][r]: [side, c, r]
    for side, rows in ordered.items() for c in skin_columns for r in range(3, 10)
}
local = [tri for tri in mesh.loop_triangles if tri.material_index == skin_slot
         and sum(i in registered for i in tri.vertices) >= 2]
near = set(registered)
for tri in local:
    near.update(tri.vertices)
material = {
    'name': mat.name, 'material_index': skin_slot,
    'polygons_by_material': dict(Counter(face.material_index for face in mesh.polygons)),
    'active_uv': mesh.uv_layers.active.name if mesh.uv_layers.active else None,
    'active_color': mesh.color_attributes.active_color.name if mesh.color_attributes.active_color else None,
    'node_inputs': {node.name: [input_description(s) for s in node.inputs] for node in nodes},
    'node_types': {node.name: node.bl_idname for node in nodes},
    'node_labels': {node.name: {'layer_name': getattr(node, 'layer_name', None), 'uv_map': getattr(node, 'uv_map', None)}
                    for node in nodes},
    'mix_type': mix.blend_type, 'image': image.name, 'image_size': [width, height],
    'image_color_space': image.colorspace_settings.name, 'image_packed_sha256': sha256(image.packed_file.data).hexdigest(),
    'image_extension': nodes['Image Texture'].extension,
}
pixels = array('f', [0.]) * len(image.pixels)
image.pixels.foreach_get(pixels)
projected_faces = {}
for side, rows in ordered.items():
    projected_faces[side] = {}
    for c in (0, 31, 34, 38, 44, 48, 52, 56, 60):
        mapping = {}
        for r in (3, 4, 5, 6, 7, 8, 9):
            index = rows[c][r]
            corners = set(tuple(projection.data[loop].uv)
                          for tri in local for loop, i in zip(tri.loops, tri.vertices, strict=True) if i == index)
            marks = []
            for u, v in sorted(corners):
                x = max(0, min(width-1, int(u*width)))
                y = max(0, min(height-1, int(v*height)))
                off = (y*width+x)*4
                marks.append({'uv': [u,v], 'rgba': list(pixels[off:off+4])})
            mapping[r] = {'xyz_mm': list(points[index]*1000.), 'source_texels': marks}
        projected_faces[side][c] = mapping
triangles = [
    {'polygon': tri.polygon_index, 'vertices': list(tri.vertices),
     'uv': {name: [list(layer.data[loop].uv) for loop in tri.loops] for name, layer in candidate_uvs.items()}}
    for tri in local
]
report = {
    'shade': material, 'registration': registered, 'projected_faces': projected_faces,
    'local_triangles': triangles, 'eval_world_mm': {i: list(points[i]*1000.) for i in sorted(near)},
}
counts = {'shape_keys': len(body.data.shape_keys.key_blocks), 'local_triangles': len(local),
          'registered_vertices': len(registered), 'uv_layers': list(candidate_uvs)}
with open(report_path, 'x') as stream:
    json.dump({'material_atlas': report, 'summary': counts}, stream, separators=(',', ':'))
print('__ORCH_JSON__:' + json.dumps(counts))
