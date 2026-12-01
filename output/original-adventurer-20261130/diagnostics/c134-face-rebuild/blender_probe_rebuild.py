from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

from mathutils import Vector
from mathutils.bvhtree import BVHTree


body = scene.objects['SM_BaseBody']
positions, triangles, owners, polygons, body_tree = measure_mesh(body)
interfaces = {}
details = {}
for side, sign in (('L', 1.), ('R', -1.)):
    name = 'SM_Ear_ConchaHelix_' + side
    obj = scene.objects[name]
    ep, _, ear_face_ids, ear_polys, ear_tree = measure_mesh(obj)
    overlapping = {(owners[i], ear_face_ids[j]) for i, j in body_tree.overlap(ear_tree)}
    xyz = {i: [round(v * 1000., 3) for v in q] for i, q in enumerate(ep)}
    outer = [round(min(row[k] for row in xyz.values()), 2) for k in range(3)]
    inner = [round(max(row[k] for row in xyz.values()), 2) for k in range(3)]
    counts = Counter()
    for poly in ear_polys:
        for a, b in zip(poly, (*poly[1:], poly[0])):
            counts[tuple(sorted((a, b)))] += 1

    side_sections = {}
    lower = int(outer[2]) - 5
    upper = int(inner[2]) + 5
    for z in range(lower, upper + 1, 4):
        rows = {}
        for y in range(int(outer[1]) - 4, int(inner[1]) + 5, 3):
            origin = Vector((sign*.16, y*.001, z*.001))
            ray = Vector((-sign, 0., 0.))
            skin = body_tree.ray_cast(origin, ray, .22)
            ear = ear_tree.ray_cast(origin, ray, .22)
            if ear[0] is not None and skin[0] is not None:
                rows[y] = [round(float(point[0].x) * 1000., 3) for point in (skin, ear)]
        if rows:
            side_sections[z] = rows
    interfaces[side] = {
        'name': name, 'vertices': len(ep), 'polygons': len(ear_polys), 'bounds_mm': [outer, inner],
        'mesh_edge_incidence': dict(Counter(counts.values())),
        'intersecting_body_faces': sorted({i for i, _ in overlapping}),
        'intersecting_ear_faces': sorted({j for _, j in overlapping}),
        'polygon_overlap_pairs': len(overlapping),
        'side_sections_body_and_ear_x_mm_by_z_and_y': side_sections,
        'world_matrix': [list(row) for row in obj.matrix_world],
        'fingerprint': bc.evaluated_mesh_fingerprint(obj),
    }
    details['ear_' + side] = {
        'target': [sign*.074, .019, 1.652], 'offset': [sign*.225, -.077, .012], 'lens': 77.,
    }

mouth_strip = defaultdict(dict)
for x in range(-22, 23, 2):
    for z in range(1578, 1592):
        point, normal, triangle, _ = body_tree.ray_cast(Vector((x*.001, -.24, z*.001)), Vector((0., 1., 0.)), .3)
        if point is not None:
            mouth_strip[z][x] = {
                'depth_y_mm': round(point.y * 1000., 3), 'polygon': owners[triangle],
                'normal': [round(i, 4) for i in normal],
            }
details['mouth_oblique'] = {'target': [0., -.069, 1.605], 'offset': [.159, -.267, .012], 'lens': 77.}
details['mouth_profile'] = {'target': [0., -.062, 1.596], 'offset': [.272, -.018, .012], 'lens': 77.}
frame = {'min': [-.537, -.2685, 0.], 'max': [.537, .2685, 1.79],
         'center': [0., 0., .895], 'size': [1.074, .537, 1.79]}
renders = bt.render_standard_views(scene, output_dir, 'sculpt', views=list(details), res=(672, 624),
            samples=12, focus_boxes=details, use_gpu=False, mode='clay', verify_framing=True,
            comparison_bounds=frame)['renders']
for image in renders:
    path = Path(image['path'])
    image['sha256'] = sha256(path.read_bytes()).hexdigest()
report = {'body_vertex_count': len(positions), 'body_polygon_count': len(polygons),
          'shape_key_count': len(body.data.shape_keys.key_blocks),
          'ear_interfaces': interfaces, 'oral_aperture': oral_counts(body_tree),
          'mouth_frontal_strip_mm': mouth_strip, 'camera_focus': details, 'renders': renders}
with open(report_path, 'x') as output:
    json.dump(report, output, separators=(',', ':'))
print('__ORCH_JSON__:' + json.dumps({'renders': len(renders)}))
