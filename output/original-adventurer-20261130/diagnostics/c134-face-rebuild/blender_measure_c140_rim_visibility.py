from mathutils import Vector
from mathutils.bvhtree import BVHTree


def camera_surface_visibility(point, camera, tree, globe, tolerance=.00008):
    delta = point - camera
    distance = delta.length
    direction = delta / distance
    hit, _, triangle, depth = tree.ray_cast(camera, direction, distance + tolerance)
    if hit is None or depth < distance - tolerance:
        return False, ('skin' if hit is not None else 'missing'), triangle
    eye_depth = globe.ray_cast(camera, direction, distance + tolerance)[3]
    if eye_depth is not None and eye_depth < distance - tolerance:
        return False, 'globe', None
    return True, 'exposed', triangle


def project_width(rim, dry_corner, camera):
    mid = (rim + dry_corner) * .5
    relative = dry_corner - rim
    sight = (mid - camera).normalized()
    return (relative - sight * relative.dot(sight)).length * 1000.


def measure_rim_visibility(mesh, globe_trees, rails, focus, shape_keys):
    points, triangles, owners, faces, surface = mesh
    triangles_by_polygon = {}
    for index, polygon in enumerate(owners):
        triangles_by_polygon.setdefault(polygon, []).append(index)
    polygons_by_mesh_vertex = {}
    for index, face in enumerate(faces):
        for i in face:
            polygons_by_mesh_vertex.setdefault(i, []).append(index)
    front = Vector(focus['face_front']['target']) + Vector(focus['face_front']['offset'])
    q_target = Vector(focus['face_three_quarter']['target'])
    q_vector = Vector(focus['face_three_quarter']['offset'])
    s_target = Vector(focus['face_side']['target'])
    s_vector = Vector(focus['face_side']['offset'])
    report = {}
    all_strip_triangles = set()
    camera_sample_count = 0
    for side, rows in rails.items():
        globe = globe_trees[side]
        sign = 1. if side == 'L' else -1.
        reverse = points[rows[16][7]].z < points[rows[48][7]].z
        ordered = [rows[(-c if reverse else c) % 64] for c in range(64)]
        cameras = {
            'front': front,
            'near_quarter': q_target + Vector((sign*abs(q_vector.x), q_vector.y, q_vector.z)),
            'far_quarter': q_target + Vector((-sign*abs(q_vector.x), q_vector.y, q_vector.z)),
            'side': s_target + Vector((sign*abs(s_vector.x), s_vector.y, s_vector.z)),
        }
        columns = {}
        for c, row in enumerate(ordered):
            following = ordered[(c+1) % 64]
            strip = {row[6], row[7], following[6], following[7]}
            indices = {f for i in strip for f in polygons_by_mesh_vertex[i] if set(faces[f]) <= strip}
            patch = sorted(t for f in indices for t in triangles_by_polygon[f])
            assert patch, (side, c, strip)
            all_strip_triangles.update(patch)
            observations = {}
            for view, camera in cameras.items():
                visible, owner_ids = 0, set()
                occluded = {'skin': 0, 'globe': 0, 'missing': 0}
                for triangle in patch:
                    a, b, c_point = (points[i] for i in triangles[triangle])
                    for wa, wb, wc in ((.6,.2,.2), (.2,.6,.2), (.2,.2,.6), (1./3.,1./3.,1./3.)):
                        p = a * wa + b * wb + c_point * wc
                        seen, reason, occluder = camera_surface_visibility(p, camera, surface, globe)
                        camera_sample_count += 1
                        if seen:
                            visible += 1
                        else:
                            occluded[reason] += 1
                            if occluder is not None:
                                owner_ids.add(owners[occluder])
                observations[view] = {
                    'dry_rim_projected_width_mm': project_width(points[row[7]], points[row[6]], camera),
                    'visible_skin_strip_samples': visible, 'occluded': occluded,
                    'blocking_polygons': {i: faces[i] for i in sorted(owner_ids)},
                }
            columns[c] = {
                'native_vertices': {r: {'id': row[r], 'world_mm': list(points[row[r]] * 1000.)} for r in range(3, 9)},
                'strip_polygons': {i: faces[i] for i in sorted(indices)},
                'views': observations,
            }
        report[side] = columns
    counts = {
        'columns': sum(map(len, report.values())), 'shape_keys': shape_keys,
        'registered_dry_strip_triangles': len(all_strip_triangles), 'camera_sample_count': camera_sample_count,
    }
    return report, counts


body = scene.objects['SM_BaseBody']
assert bc.evaluated_mesh_fingerprint(body) == expected['body_evaluated_geometry']
mesh = measure_mesh(body)
assert len(mesh[0]) == 13099
globe_trees = {side: measure_mesh(scene.objects['SM_Eye_Seated_' + side])[-1] for side in rails}
report, counts = measure_rim_visibility(mesh, globe_trees, rails, bc.face_focus_boxes(scene),
                                        len(body.data.shape_keys.key_blocks))
with open(report_path, 'x') as stream:
    json.dump({'eyelid_strip': report, 'summary': counts}, stream, separators=(',', ':'))
print('__ORCH_JSON__:' + json.dumps(counts))
