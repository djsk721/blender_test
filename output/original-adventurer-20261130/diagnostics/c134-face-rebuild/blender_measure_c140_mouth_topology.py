from mathutils import Vector
from mathutils.bvhtree import BVHTree


def millimetres(point):
    return [round(value * 1000.0, 5) for value in point]


def cross_at_height(start, end, height):
    if start.z == end.z or not min(start.z, end.z) <= height <= max(start.z, end.z):
        return None
    return start.lerp(end, (height - start.z) / (end.z - start.z))


body = scene.objects['SM_BaseBody']
assert bc.evaluated_mesh_fingerprint(body) == expected_head
points, triangles, owners, faces, surface = measure_mesh(body)
assert len(points) == len(body.data.vertices)
contact = body.data.shape_keys.key_blocks['Tarin Vey neutral lip contact']
guard = {i for i, point in enumerate(contact.data)
         if (point.co - contact.relative_key.data[i].co).length > 3e-7}
patch = {i for i, point in enumerate(points)
         if abs(point.x) <= .042 and point.y < -.043 and 1.542 <= point.z <= 1.604}
assert guard <= patch

native_edges = {tuple(sorted(edge.vertices)) for edge in body.data.edges if patch.intersection(edge.vertices)}
adjacency = {i: [] for i in patch}
for first, second in sorted(native_edges):
    if first in patch:
        adjacency[first].append(second)
    if second in patch:
        adjacency[second].append(first)
neighbors = {j for row in adjacency.values() for j in row} - patch
triangle_indices = [i for i, triangle in enumerate(triangles) if patch.intersection(triangle)]
normals = {i: Vector() for i in patch}
for triangle_index in triangle_indices:
    triangle = triangles[triangle_index]
    first, second, third = (points[i] for i in triangle)
    normal = (second - first).cross(third - first)
    for i in patch.intersection(triangle):
        normals[i] += normal

height_steps = range(3086, 3199)
profile = {}
front_ray = Vector((0, 1, 0))
for step in height_steps:
    height = step * .0005
    row = {}
    for x in range(-30, 31, 3):
        hit, normal, index, _ = surface.ray_cast(Vector((x * .001, -.22, height)), front_ray, .25)
        if hit is not None:
            row[x] = {'y_mm': millimetres(hit)[1], 'normal': [round(value, 6) for value in normal],
                      'polygon': owners[index], 'triangle': triangles[index]}
    profile[step / 2] = row

# The visible sagittal envelope may follow a vertex off the centerline.
# Keep the triangle and crossed edge so a later edit can target the real silhouette.
silhouette = {}
for step in height_steps:
    height = step * .0005
    best = None
    for triangle_index in triangle_indices:
        a, b, c = triangles[triangle_index]
        for first, second in ((a, b), (b, c), (c, a)):
            hit = cross_at_height(points[first], points[second], height)
            if hit is not None and (best is None or hit.y < best[0].y):
                best = (hit, triangle_index, first, second)
    assert best is not None, height
    hit, triangle_index, first, second = best
    silhouette[step / 2] = {'xyz_mm': millimetres(hit), 'polygon': owners[triangle_index],
                            'triangle': triangles[triangle_index], 'crossed_edge': [first, second]}

domains = {'lower_return_mm': (1567., 1577.), 'chin_outline_mm': (1545., 1567.)}
steepest = {}
for name, (start, end) in domains.items():
    heights = [step / 2 for step in height_steps if start <= step / 2 < end]
    pairs = ((abs(silhouette[z + .5]['xyz_mm'][1] - silhouette[z]['xyz_mm'][1]) / .5, z)
             for z in heights)
    slope, bottom = max(pairs)
    steepest[name] = {'slope_abs_mm_per_mm': round(slope, 5), 'z_interval_mm': [bottom, bottom + .5]}

result = {
    'protected_contact_vertices': sorted(guard),
    'patch': {i: {'xyz_mm': millimetres(points[i]), 'neighbors': adjacency[i],
                  'normal': [round(value, 6) for value in normals[i].normalized()]} for i in sorted(patch)},
    'boundary_neighbors_mm': {i: millimetres(points[i]) for i in sorted(neighbors)},
    'frontal_rays_by_z_and_x_mm': profile,
    'sagittal_envelope_by_z_mm': silhouette,
    'steepest_sagittal_steps': steepest,
}
with open(report_path, 'x') as output:
    json.dump(result, output, separators=(',', ':'))
print('__ORCH_JSON__:' + json.dumps({'guard_vertices': len(guard), 'graph_vertices': len(patch),
                                     'profile_samples': sum(map(len, profile.values()))}))
