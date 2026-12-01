from pathlib import Path

from mathutils import Vector
from mathutils.bvhtree import BVHTree


def evaluated_tree(obj):
    ob = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ob.to_mesh()
    try:
        coords = [ob.matrix_world @ v.co for v in me.vertices]
        me.calc_loop_triangles()
        tris = [tuple(t.vertices) for t in me.loop_triangles]
        face_ids = [t.polygon_index for t in me.loop_triangles]
        return coords, face_ids, BVHTree.FromPolygons(coords, tris, all_triangles=True)
    finally:
        ob.to_mesh_clear()


body = scene.objects['SM_BaseBody']
coords, face_ids, surface = evaluated_tree(body)
collar_objects = [obj for obj in scene.objects if obj.type == 'MESH' and obj.name.startswith('SM_Collar_')]
collars = {obj.name: evaluated_tree(obj)[-1] for obj in collar_objects}
assert len(collars) == 3

def sample(base_mm, axis):
    direction = Vector(axis)
    q, normal, f, _ = surface.ray_cast(Vector(base_mm) * .001, direction, .35)
    if q is None:
        return None
    return [*[round(v * 1000., 4) for v in q], [round(v, 5) for v in normal], face_ids[f]]


front_z = sorted(set(range(1516, 1645, 6)) | {1538, 1545, 1552, 1564, 1570, 1576, 1581, 1584, 1588, 1592, 1598, 1604, 1620})
front_x = (0, 7, 14, 21, 28, 35, 42, 49, 56, 63, 70)
front = {z: {x: sample((x, -250, z), (0, 1, 0)) for x in front_x} for z in front_z}
side_z = tuple(range(1516, 1629, 4))
side_y = (-94, -84, -74, -64, -55, -46, -37, -28, -19, -10, -1, 8, 17)
lateral = {
    side: {
        z: {y: sample((side_sign * 180, y, z), (-side_sign, 0, 0)) for y in side_y}
        for z in side_z
    } for side, side_sign in (('L', 1), ('R', -1))
}
under_x = (0, 8, 16, 24, 32, 40, 48, 56)
under_y = (-98, -90, -82, -74, -66, -58, -50, -42, -34, -26, -18)
under = {y: {x: sample((x, y, 1450), (0, 0, 1)) for x in under_x} for y in under_y}
support = {}
ranges = {'under_chin': ((6., 36.), (-95., -56.), (1525., 1562.)),
          'mandible_turn': ((35., 64.), (-63., -27.), (1540., 1594.)),
          'face_to_muzzle': ((13., 43.), (-98., -62.), (1558., 1615.)),
          'side_neck': ((24., 67.), (-60., -12.), (1495., 1563.))}
for zone, (xr, yr, zr) in ranges.items():
    native = []
    for idx, p in enumerate(coords):
        x, y, z = p * 1000.
        if not xr[0] <= abs(x) <= xr[1] or not yr[0] <= y <= yr[1] or not zr[0] <= z <= zr[1]:
            continue
        hits = [tree.find_nearest(p) for tree in collars.values()]
        gap = min(float(hit[3]) for hit in hits if hit[0] is not None) * 1000.
        native.append([idx, round(x, 4), round(y, 4), round(z, 4), round(gap, 4)])
    support[zone] = native
assert len(support['mandible_turn']) and len(support['under_chin'])
with Path(report_path).open('x') as result:
    json.dump({
        'original_vertex_count': len(coords), 'front_sections': front, 'side_sections': lateral,
        'inferior_sections': under, 'annotated_world_vertices_and_collar_distance_mm': support,
        'columns': {'ray_hit': ['world_x_mm','world_y_mm','world_z_mm','normal','body_polygon'],
                    'support_vertex': ['id','x_mm','y_mm','z_mm','distance_to_collar_mm']},
        'axes': {'anterior': '-Y', 'up': '+Z', 'left': '+X'}, 'preserved_collar_meshes': sorted(collars),
    }, result, separators=(',', ':'))
print('__ORCH_JSON__:' + json.dumps({'side_sections': len(side_z), 'front_sections': len(front_z)}))
