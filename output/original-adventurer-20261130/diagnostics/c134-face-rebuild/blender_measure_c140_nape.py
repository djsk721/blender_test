from mathutils import Vector
from mathutils.bvhtree import BVHTree


body = scene.objects['SM_BaseBody']
assert bc.evaluated_mesh_fingerprint(body) == expected['body_evaluated_geometry']
names = ['SM_BaseBody', 'SM_Hair_CroppedScalp', 'SM_Hair_CrownRoll', 'SM_Hair_BrowRoll', 'SM_Hair_NapeRoll']
meshes = {name: measure_mesh(scene.objects[name]) for name in names}
for name in names[1:]:
    assert bc.evaluated_mesh_fingerprint(scene.objects[name]) == expected['other_meshes'][name]

rear = Vector((0., -1., 0.))
profiles = {}
for x in range(-76, 77, 4):
    stations = []
    for z in range(1550, 1760, 2):
        origin = Vector((x*.001, .21, z*.001))
        hits = {}
        for name, (_, _, _, _, tree) in meshes.items():
            hit = tree.ray_cast(origin, rear, .25)[0]
            if hit is not None:
                hits[name] = round(hit.y*1000., 3)
        if hits:
            winner = max(hits, key=hits.__getitem__)
            stations.append({'z_mm': z, 'visible': winner, 'surface_y_mm': hits})
    if any(row['visible'].startswith('SM_Hair_') for row in stations):
        profiles[x] = stations

body_tree = meshes['SM_BaseBody'][-1]
vertices = {}
for name in ('SM_Hair_CroppedScalp', 'SM_Hair_NapeRoll'):
    coords, _, _, faces, tree = meshes[name]
    neighbors = {i: set() for i in range(len(coords))}
    for face in faces:
        for a, b in zip(face, (*face[1:], face[0])):
            neighbors[a].add(b)
            neighbors[b].add(a)
    local = {}
    for i, point in enumerate(coords):
        if point.y < .018 or point.z > 1.720:
            continue
        nearest, normal, _, _ = body_tree.find_nearest(point)
        on_rear = tree.ray_cast(point-rear*.12, rear, .16)[0]
        distance = (point-nearest).dot(normal)*1000.
        local[i] = {
            'world_mm': [round(a*1000., 3) for a in point],
            'nearest_skin_mm': [round(a*1000., 3) for a in nearest],
            'signed_skin_distance_mm': round(distance, 3),
            'exposed_to_rear': on_rear is not None and (point-on_rear).length < .0006,
            'neighbors': sorted(neighbors[i]),
        }
    vertices[name] = local
    assert local

assert bc.evaluated_mesh_fingerprint(body) == expected['body_evaluated_geometry']
assert all(bc.evaluated_mesh_fingerprint(scene.objects[name]) == expected['other_meshes'][name] for name in names[1:])
with open(report_path, 'x') as output:
    json.dump({'rear_profiles': profiles, 'nape_vertices': vertices}, output)
print('__ORCH_JSON__:' + json.dumps({
    'shape_keys': len(body.data.shape_keys.key_blocks), 'profile_columns': len(profiles),
    'nape_vertices': {name: len(local) for name, local in vertices.items()},
}))
