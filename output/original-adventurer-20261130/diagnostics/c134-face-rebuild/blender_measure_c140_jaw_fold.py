from collections import Counter
from math import degrees
from mathutils import Vector
from mathutils.bvhtree import BVHTree


body = scene.objects['SM_BaseBody']
assert bc.evaluated_mesh_fingerprint(body) == expected_head
points, _, owners, faces, surface = measure_mesh(body)
components = {
    obj.name: measure_mesh(obj)[-1] for obj in scene.objects
    if obj.type == 'MESH' and obj.name.startswith(('SM_Ear_', 'SM_Collar_', 'SM_Hair_', 'SM_Top_WoolShirt'))
}
patch_midpoints = {
    'fold_point': (608, 325), 'upper_fold': (598, 345), 'fold_turn': (586, 366),
    'lower_fold': (590, 385), 'below_ear_line': (604, 160),
}
specification = MALAR_JAW_CAMERAS['mandible_profile']
data = bpy.data.cameras.new('TMP_Tarin_JawFoldTrace_Camera')
camera = bpy.data.objects.new('TMP_Tarin_JawFoldTrace_Camera', data)
scene.collection.objects.link(camera)
data.type = 'PERSP'
data.lens = specification['lens']
width, height = 672, 624
render = scene.render
original_resolution = (render.resolution_x, render.resolution_y, render.resolution_percentage)
render.resolution_x, render.resolution_y, render.resolution_percentage = width, height, 100
attribution, hit_faces = {}, set()
sample_count = 0
try:
    for side, sign in (('L', 1.), ('R', -1.)):
        target, offset = Vector(specification['target']), Vector(specification['offset'])
        target.x *= sign
        offset.x *= sign
        camera.location = target + offset
        camera.rotation_euler = (-offset).to_track_quat('-Z', 'Y').to_euler()
        bpy.context.view_layer.update()
        frustum = data.view_frame(scene=scene)
        x0, x1 = min(p.x for p in frustum), max(p.x for p in frustum)
        y0, y1 = min(p.y for p in frustum), max(p.y for p in frustum)
        rotation = camera.matrix_world.to_3x3()
        origin = camera.matrix_world.translation
        attribution[side] = {}
        for name, (cx, cy) in patch_midpoints.items():
            if sign < 0:
                cx = width - 1 - cx
            rays, surface_counts = [], Counter()
            for y in range(cy - 4, cy + 5):
                for x in range(cx - 8, cx + 9):
                    frame_point = Vector((x0 + (x + .5) * (x1 - x0) / width,
                                          y0 + (height - y - .5) * (y1 - y0) / height, frustum[0].z))
                    direction = (rotation @ frame_point).normalized()
                    hit, normal, triangle, distance = surface.ray_cast(origin, direction, 1.2)
                    if hit is None:
                        continue
                    face = owners[triangle]
                    closer = [other_name for other_name, tree in components.items()
                              if (other_dist := tree.ray_cast(origin, direction, distance + .0004)[3]) is not None
                              and other_dist + .00005 < distance]
                    surface_counts.update(closer or ['SM_BaseBody'])
                    if closer:
                        continue
                    hit_faces.add(face)
                    rays.append({'xy_px': [x, y], 'face': face, 'world_mm': list(hit * 1000.), 'normal': list(normal)})
            sample_count += len(rays)
            normal_by_pixel = {tuple(ray['xy_px']): Vector(ray['normal']) for ray in rays}
            angles = []
            for (x, y), normal in normal_by_pixel.items():
                for neighbor in ((x + 1, y), (x, y + 1)):
                    if neighbor in normal_by_pixel:
                        angles.append((degrees(normal.angle(normal_by_pixel[neighbor], 0.)), (x, y), neighbor))
            attribution[side][name] = {
                'centre_px': [cx, cy], 'rays': rays, 'first_visible_components': surface_counts,
                'strongest_neighbor_normal_steps_degrees': sorted(angles, reverse=True)[:8],
            }
finally:
    render.resolution_x, render.resolution_y, render.resolution_percentage = original_resolution
    bpy.data.objects.remove(camera, do_unlink=True)
    bpy.data.cameras.remove(data)

witness_ids = {i for face in hit_faces for i in faces[face]}
keys_by_vertex = {}
transform = body.matrix_world.to_3x3()
for i in sorted(witness_ids):
    records = {}
    for key in body.data.shape_keys.key_blocks:
        if key.mute or not key.value or key.relative_key is None:
            continue
        delta = transform @ (key.data[i].co - key.relative_key.data[i].co) * (key.value * 1000.)
        if delta.length > .03:
            records[key.name] = [round(v, 4) for v in delta]
    keys_by_vertex[i] = records
with open(report_path, 'x') as stream:
    json.dump({
        'source_profile_render_sha256': profile_sha256, 'profile_resolution_px': [width, height],
        'views': attribution, 'face_native_vertices': {face: faces[face] for face in sorted(hit_faces)},
        'vertices_world_mm': {i: list(points[i] * 1000.) for i in sorted(witness_ids)},
        'active_shape_key_offsets_mm': keys_by_vertex,
    }, stream)
print('__ORCH_JSON__:' + json.dumps({'samples': sample_count, 'body_face_count': len(hit_faces)}))
