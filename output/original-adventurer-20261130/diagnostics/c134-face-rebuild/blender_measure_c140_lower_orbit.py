from math import degrees

from mathutils import Vector
from mathutils.bvhtree import BVHTree


def lower_orbit_sections(scene, body_sample, rails):
    points, _, owners, faces, skin = body_sample
    look = Vector((0., 1., 0.))
    sections = {}
    for side, sign in (('L', 1.), ('R', -1.)):
        eye = scene.objects['SM_Eye_Seated_' + side]
        globe = measure_mesh(eye)[-1]
        wet = [points[row[7]] for row in rails[side]]
        labels = {i: (c, r) for c, row in enumerate(rails[side]) for r, i in enumerate(row)}
        side_rows = []
        for x in range(21, 47, 2):
            hit_stations = []
            for z in range(1614, 1665):
                origin = Vector((sign*x*.001, -.21, z*.001))
                body_hit, normal, triangle, depth = skin.ray_cast(origin, look, .27)
                _, _, _, eye_depth = globe.ray_cast(origin, look, .27)
                if body_hit is None or (eye_depth is not None and eye_depth+.00002 < depth):
                    break
                face = owners[triangle]
                normal_angle = (degrees(previous.angle(normal)) if hit_stations else None)
                hit_stations.append({
                    'z_mm': z, 'surface_y_mm': round(body_hit.y*1000., 5), 'normal': list(normal),
                    'change_from_previous_normal_degrees': normal_angle, 'body_face': face,
                    'registered_rail_vertices': {i: list(labels[i]) for i in faces[face] if i in labels},
                })
                previous = normal
            if 20 < len(hit_stations) < 51:
                low, high = min(wet, key=lambda p: sign*p.x), max(wet, key=lambda p: sign*p.x)
                side_rows.append({'x_mm': sign*x, 'first_visible_globe_z_mm': hit_stations[-1]['z_mm']+1,
                                  'horizontal_aperture_fraction': (sign*x*.001-low.x)/(high.x-low.x),
                                  'profile': hit_stations})
        sections[side] = side_rows
    return sections


head = scene.objects['SM_BaseBody']
assert bc.evaluated_mesh_fingerprint(head) == expected['body_evaluated_geometry']
for side in rails:
    eye = scene.objects['SM_Eye_Seated_' + side]
    assert bc.evaluated_mesh_fingerprint(eye) == expected['other_meshes'][eye.name]
sections = lower_orbit_sections(scene, measure_mesh(head), rails)
with open(report_path, 'x') as output:
    json.dump({'surface_sections': sections}, output)
print('__ORCH_JSON__:' + json.dumps({
    'shape_keys': len(head.data.shape_keys.key_blocks),
    'connected_sections': sum(len(values) for values in sections.values()),
}))
