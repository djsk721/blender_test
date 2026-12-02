from array import array

from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def trace_render_point(camera, frame, sample, x, y, width, height):
    right_min, right_max, up_min, up_max, depth = frame
    u, v = (x + .5) / width, 1. - (y + .5) / height
    local = Vector((right_min + u * (right_max - right_min),
                    up_min + v * (up_max - up_min), depth))
    rotation = camera.matrix_world.to_3x3()
    origin = camera.matrix_world.translation
    ray = (rotation @ local).normalized()
    projected = world_to_camera_view(scene, camera, origin + ray * .15)
    assert abs(projected.x - u) < .00001 and abs(projected.y - v) < .00001
    contact = origin + ray * ((-.075 - origin.y) / ray.y)
    points, triangles, owners, _, tree = sample
    hit, _, index, _ = tree.ray_cast(origin, ray, .55)
    result = {'pixel_xy': [x, y], 'x_at_contact_depth_mm': round(contact.x * 1000, 5)}
    if hit is None:
        result['surface'] = None
    else:
        ids = triangles[index]
        result['surface'] = {'point_mm': [round(v * 1000, 5) for v in hit], 'polygon': owners[index],
                             'triangle': ids,
                             'triangle_vertices_mm': [[round(v * 1000, 5) for v in points[i]] for i in ids]}
    return result


body = scene.objects['SM_BaseBody']
assert bc.evaluated_mesh_fingerprint(body) == expected_head
mesh = measure_mesh(body)
image = bpy.data.images.load(seam_render_record['path'], check_existing=False)
camera_data = bpy.data.cameras.new('Seam attribution witness optics')
camera = bpy.data.objects.new('Seam attribution witness camera', camera_data)
scene.collection.objects.link(camera)
previous_resolution = (scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage)
try:
    width, height = image.size
    assert [width, height] == seam_render_record['resolution'] == [960, 720]
    scene.render.resolution_x, scene.render.resolution_y = width, height
    scene.render.resolution_percentage = 100
    camera_data.lens = seam_camera['lens']
    target = Vector(seam_camera['target'])
    camera.location = target + Vector(seam_camera['offset'])
    camera.rotation_euler = (target - camera.location).to_track_quat('-Z', 'Y').to_euler()
    bpy.context.view_layer.update()
    cone = camera_data.view_frame(scene=scene)
    frame = (min(p.x for p in cone), max(p.x for p in cone), min(p.y for p in cone),
             max(p.y for p in cone), cone[0].z)
    buffer = array('f', [0.]) * len(image.pixels)
    image.pixels.foreach_get(buffer)

    def luminance(x, y):
        i = (x + (height - 1 - y) * width) * 4
        assert buffer[i+3] > .99
        return .2126 * buffer[i] + .7152 * buffer[i+1] + .0722 * buffer[i+2]

    regions = {}
    width_by_name = {'left_outer_notch': (245, 307), 'left_inner_seam': (350, 400),
                     'midline': (452, 508), 'right_inner_seam': (560, 610), 'right_outer_notch': (661, 723)}
    for name, (left, right) in width_by_name.items():
        samples = []
        for x in range(left, right + 1, 3):
            y = min(range(339, 397), key=lambda row: luminance(x, row))
            point = trace_render_point(camera, frame, mesh, x, y, width, height)
            samples.append(point | {'relative_luminance': round(luminance(x, y), 7)})
        regions[name] = samples
    output = {'render': seam_render_record, 'camera': seam_camera, 'screen_regions': regions,
              'pixel_origin': 'top-left', 'witness_ray_extent_m': .55}
    with open(report_path, 'x') as stream:
        json.dump(output, stream, separators=(',', ':'))
    print('__ORCH_JSON__:' + json.dumps({'sample_count': sum(map(len, regions.values())), 'regions': len(regions)}))
finally:
    scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = previous_resolution
    bpy.data.objects.remove(camera, do_unlink=True)
    bpy.data.cameras.remove(camera_data)
    bpy.data.images.remove(image)
