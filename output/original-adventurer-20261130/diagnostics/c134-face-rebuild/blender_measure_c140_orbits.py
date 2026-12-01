from collections import defaultdict
from mathutils import Vector
from mathutils.bvhtree import BVHTree


body = scene.objects['SM_BaseBody']
points, _, _, polygons, body_tree = measure_mesh(body)
assert len(points) == 13102 and len(polygons) == 14398
adjacent = defaultdict(set)
for face in polygons:
    for a, b in zip(face, (*face[1:], face[0])):
        adjacent[a].add(b)
        adjacent[b].add(a)
results = {}
report = {}
for side, sign in (('L', 1.), ('R', -1.)):
    globe = scene.objects['SM_Eye_Seated_' + side]
    eye_points, _, _, _, tree = measure_mesh(globe)
    ring = [points[row[7]] for row in rails[side]]
    center_x = (min(p.x for p in ring) + max(p.x for p in ring)) / 2
    center_z = (min(p.z for p in ring) + max(p.z for p in ring)) / 2
    assert all(sign*p.x > .012 and -.091 < p.y < -.043 and 1.640 < p.z < 1.676 for p in ring)
    result = []
    for c, row in enumerate(rails[side]):
        assert all(b in adjacent[a] for a, b in zip(row, row[1:]))
        assert rails[side][(c+1)%64][7] in adjacent[row[7]]
        hit = points[row[7]]
        heights = []
        for vertex in row:
            pos = points[vertex]
            nearest, normal, _, _ = tree.find_nearest(pos)
            heights.append({
                'id': vertex, 'relative_mm': [round(v*1000, 4) for v in pos-hit],
                'signed_globe_clearance_mm': round((pos-nearest).dot(normal)*1000, 4),
            })
        result.append({'column': c, 'anchor_mm': [round(v*1000, 4) for v in hit],
                       'upper': hit.z > center_z, 'use': 'medial' if sign*(hit.x-center_x) < 0 else 'lateral',
                       'rails': heights})
    results[side] = result
    report[side] = {
        'aperture_center_mm': [center_x*1000, center_z*1000],
        'aperture_width_mm': (max(p.x for p in ring)-min(p.x for p in ring))*1000,
        'aperture_height_mm': (max(p.z for p in ring)-min(p.z for p in ring))*1000,
        'globe_world_bounds_mm': [[min(p[k] for p in eye_points)*1000 for k in range(3)],
                                 [max(p[k] for p in eye_points)*1000 for k in range(3)]],
        'globe_world_matrix': [list(row) for row in globe.matrix_world],
    }
sections = {}
for side, sign in (('L', 1.), ('R', -1.)):
    sections[side] = {}
    for x_mm in (12, 17, 21, 26, 32, 37, 43, 48):
        for z_mm in (1638, 1647, 1655, 1663, 1670, 1681):
            hit, n, _, _ = body_tree.ray_cast(Vector((sign*x_mm/1000, -.23, z_mm/1000)), Vector((0,1,0)), .26)
            if hit is not None:
                sections[side][f'{x_mm},{z_mm}'] = {'y_mm': round(hit.y*1000, 4), 'normal': list(n)}
with open(report_path, 'x') as dst:
    json.dump({'eyes': report, 'registered_rails': results, 'skin_samples': sections}, dst)
print('__ORCH_JSON__:' + json.dumps({'registered_orbital_vertices': sum(len(r['rails']) for side in results.values() for r in side),
    'sections': sum(len(s) for s in sections.values()), 'shape_keys': len(body.data.shape_keys.key_blocks)}))
