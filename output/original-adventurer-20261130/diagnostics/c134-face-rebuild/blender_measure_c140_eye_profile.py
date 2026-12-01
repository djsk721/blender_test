from mathutils import Vector
from mathutils.bvhtree import BVHTree


def eye_frontal_section(skin, globe, bounds, step=.00075):
    x_min, x_max, z_min, z_max = bounds
    stride_x = round((x_max-x_min)/step)
    stride_z = round((z_max-z_min)/step)
    front = Vector((0., 1., 0.))
    result = []
    for ix in range(stride_x+1):
        x = x_min+(x_max-x_min)*ix/stride_x
        for iz in range(stride_z+1):
            z = z_min+(z_max-z_min)*iz/stride_z
            ray = Vector((x, -.21, z))
            optical, normal, _, depth = globe.ray_cast(ray, front, .27)
            if optical is None:
                continue
            skin_hit, _, _, head_depth = skin.ray_cast(ray, front, .27)
            exposed = skin_hit is None or depth+.00002 < head_depth
            result.append({'ix': ix, 'iz': iz, 'x_mm': round(x*1000., 5), 'z_mm': round(z*1000., 5),
                           'eye_y_mm': round(optical.y*1000., 5), 'eye_normal': list(normal),
                           'skin_y_mm': None if skin_hit is None else round(skin_hit.y*1000., 5),
                           'exposed': exposed})
    return result


def eye_outline_bounds(points, rows):
    contact = [points[row[7]] for row in rows]
    return (min(v.x for v in contact), max(v.x for v in contact),
            min(v.z for v in contact), max(v.z for v in contact))


head = scene.objects['SM_BaseBody']
assert bc.evaluated_mesh_fingerprint(head) == expected['body_evaluated_geometry']
points, _, _, _, skin = measure_mesh(head)
measurements = {}
for side in ('L', 'R'):
    eye = scene.objects['SM_Eye_Seated_' + side]
    assert bc.evaluated_mesh_fingerprint(eye) == expected['other_meshes'][eye.name]
    vertices, _, _, polygons, globe = measure_mesh(eye)
    bounds = eye_outline_bounds(points, rails[side])
    sections = eye_frontal_section(skin, globe, bounds)
    contact = []
    for c, row in enumerate(rails[side]):
        sample = []
        for rail in (6, 7, 8, 9):
            position = points[row[rail]]
            closest, normal, _, distance = globe.find_nearest(position)
            sample.append({
                'head_mm': [round(v*1000., 5) for v in position],
                'globe_mm': [round(v*1000., 5) for v in closest],
                'globe_offset_mm': distance*1000.,
                'signed_globe_clearance_mm': (position-closest).dot(normal)*1000.,
            })
        contact.append({'column': c, 'rails_6_to_9': sample})
    blocks = eye.data.shape_keys.key_blocks if eye.data.shape_keys else ()
    exposed = [row for row in sections if row['exposed']]
    peak = min(exposed, key=lambda row: row['eye_y_mm'])
    measurements[side] = {
        'mesh_vertices': len(vertices), 'mesh_polygons': len(polygons),
        'material_slots': [slot.material.name if slot.material else None for slot in eye.material_slots],
        'shape_keys': [block.name for block in blocks],
        'aperture_bounds_mm': [v*1000. for v in bounds],
        'front_surface_grid': sections, 'front_exposed_samples': len(exposed), 'dome_peak': peak,
        'registered_contact': contact,
    }

with open(report_path, 'x') as output:
    json.dump({'eye_profile': measurements}, output)
print('__ORCH_JSON__:' + json.dumps({
    'shape_keys': len(head.data.shape_keys.key_blocks),
    'exposed': {side: value['front_exposed_samples'] for side, value in measurements.items()},
}))
