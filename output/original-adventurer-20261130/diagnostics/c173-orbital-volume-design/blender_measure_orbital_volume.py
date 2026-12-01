from pathlib import Path

from mathutils import Vector
from mathutils.bvhtree import BVHTree


atlas = json.loads(Path(atlas_path).read_text())['ckpt_170']['form']['orbital_ring_rows']
body = scene.objects['SM_BaseBody']
assert 'Tarin orbital stitch fan repair' in body.data.shape_keys.key_blocks
assert len(body.data.vertices) == 13102

def evaluated_mesh(obj):
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    try:
        points = [evaluated.matrix_world @ vert.co for vert in mesh.vertices]
        mesh.calc_loop_triangles()
        tree = BVHTree.FromPolygons(points, [tuple(t.vertices) for t in mesh.loop_triangles], all_triangles=True)
        return points, tree
    finally:
        evaluated.to_mesh_clear()

def mm(vector):
    return [round(float(x) * 1000., 5) for x in vector]

def front_hit(tree, x, z):
    return tree.ray_cast(Vector((x, -.24, z)), Vector((0, 1, 0)), .25)

def intersect_lid_loop(points, x):
    crossings = []
    for a, b in zip(points, points[1:] + points[:1]):
        if a.x == b.x or not min(a.x, b.x) <= x <= max(a.x, b.x):
            continue
        t = (x - a.x) / (b.x - a.x)
        crossings.append(a.lerp(b, t))
    crossings.sort(key=lambda p: p.z)
    return (crossings[0], crossings[-1]) if len(crossings) >= 2 else ()

def contact_summary(tree, center):
    hit, normal, _, d = tree.find_nearest(center)
    projected = front_hit(tree, center.x, center.z)[0]
    return {
        'signed_normal_clearance_mm': round((center - hit).dot(normal) * 1000., 5),
        'nearest_distance_mm': round(d * 1000., 5),
        'anterior_globe_intersection_world_mm': mm(projected) if projected is not None else None,
    }

body_points, body_tree = evaluated_mesh(body)
results = {}
for side, sign in (('L', 1), ('R', -1)):
    globe = scene.objects['SM_Eye_Seated_' + side]
    globe_points, globe_tree = evaluated_mesh(globe)
    orbit = [atlas[side][str(col)]['ids'] for col in range(64)]
    wet = [body_points[rail[7]] for rail in orbit]
    inner = min(range(64), key=lambda j: wet[j].x * sign)
    outer = max(range(64), key=lambda j: wet[j].x * sign)
    object_origin = globe.matrix_world.translation
    optical_apex = min(globe_points, key=lambda q: q.y)
    width = abs(wet[outer].x - wet[inner].x)
    rise = wet[outer].z - wet[inner].z
    assert .015 < width < .035
    heights = {}
    for name, x in [('quarter_from_inner', wet[inner].x + sign * width * .25),
                    ('aperture_midpoint_meridian', (wet[inner].x + wet[outer].x) * .5),
                    ('anterior_apex_meridian', optical_apex.x),
                    ('quarter_from_outer', wet[inner].x + sign * width * .75)]:
        cross = intersect_lid_loop(wet, x)
        if not cross:
            continue
        lower, upper = cross
        heights[name] = {'x_mm': round(x * 1000., 5), 'height_mm': round((upper.z - lower.z) * 1000., 5),
                         'lower_world_mm': mm(lower), 'upper_world_mm': mm(upper),
                         'lower_contact': contact_summary(globe_tree, lower), 'upper_contact': contact_summary(globe_tree, upper)}
    supported_travel = {}
    for name, column, direction in [('medial', inner, -sign), ('lateral', outer, sign)]:
        point = wet[column]
        trials = []
        for move in (0., .5, 1., 1.5, 2.):
            x = point.x + direction * move * .001
            hit, n, _, _ = front_hit(globe_tree, x, point.z)
            trials.append({'outward_in_frontal_plane_mm': move, 'anterior_hit_world_mm': mm(hit) if hit is not None else None,
                           'normal': list(n) if n is not None else None})
        supported_travel[name] = {'column': column, 'baseline_point_world_mm': mm(point),
                                  'baseline_contact': contact_summary(globe_tree, point), 'same_height_globe_support': trials}
    rails = {}
    for name, meridian in [('apex_meridian', optical_apex.x), ('lateral_third', wet[inner].x + sign * width * .67)]:
        gap = intersect_lid_loop(wet, meridian)
        if not gap:
            continue
        local = {}
        for ordinal, margin in enumerate(gap):
            j = min(range(64), key=lambda i: (wet[i] - margin).length)
            samples = {}
            for rail, vertex in enumerate(orbit[j]):
                point = body_points[vertex]
                samples[rail] = {'id': vertex, 'world_mm': mm(point), 'relative_to_wet_mm': mm(point - wet[j]),
                                 'globe_contact': contact_summary(globe_tree, point)}
            adjacent = {}
            out_z = 1 if ordinal else -1
            for vertical in (1., 2., 3., 4., 6., 8.):
                hit, normal, _, _ = front_hit(body_tree, meridian, margin.z + out_z * vertical * .001)
                adjacent[str(vertical)] = {'world_mm': mm(hit) if hit is not None else None,
                                           'surface_normal': list(normal) if normal is not None else None}
            local['upper' if ordinal else 'lower'] = {'column': j, 'rails': samples, 'surrounding_surface_sections': adjacent}
        rails[name] = local
    results[side] = {
        'aperture_frontal_width_mm': round(width * 1000., 5), 'canthal_tilt_degrees': math.degrees(math.atan2(rise, width)),
        'globe_object_origin_world_mm': mm(object_origin), 'geometric_apex_world_mm': mm(optical_apex),
        'opening_sections': heights, 'supported_canthal_travel': supported_travel, 'mid_and_lateral_cross_sections': rails,
    }
with Path(report_path).open('x') as report:
    json.dump({'eye_count': len(results), 'scene_unit_scale': scene.unit_settings.scale_length,
               'head_axes': 'Neutral scene world coordinates with front along -Y and up +Z',
               'center_proxy_note': 'The globe mesh object origin is recorded for provenance. The anterior geometric apex and aperture midpoint provide local geometric sections. Iris coverage has its separate visual check.',
               'eyes': results}, report, separators=(',', ':'))
print('__ORCH_JSON__:' + json.dumps({'eyes': len(results)}))
