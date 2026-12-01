from pathlib import Path

from mathutils import Vector
from mathutils.bvhtree import BVHTree


body = scene.objects['SM_BaseBody']
coords, face_ids, surface = evaluated_tree(body)
front_stations = tuple(sorted(set(range(1539, 1686, 3)) | {1581, 1584, 1588, 1592, 1646, 1654, 1661, 1670}))
front_widths = (0, 3, 6, 10, 14, 18, 22, 26, 30, 34, 38, 42, 46, 50, 54, 58, 62)
front = {
    side: {
        z: {x: sample((s*x, -250, z), (0, 1, 0)) for x in front_widths}
        for z in front_stations
    } for side, s in (('L', 1), ('R', -1))
}
profile = {
    z: [sample((x, -250, z), (0, 1, 0)) for x in (0, -3, 3, -7, 7, -12, 12)]
    for z in range(1570, 1668, 2)
}
samples = {
    'dorsum_blend': ((0., 13.), (-101., -63.), (1616., 1654.)),
    'upper_muzzle_skin': ((3., 35.), (-101., -58.), (1587., 1614.)),
    'lower_lip_support': ((3., 31.), (-104., -63.), (1569., 1583.)),
    'zygomatic_to_lower_lid': ((22., 55.), (-70., -40.), (1637., 1655.)),
    'upper_tarsal_support': ((16., 51.), (-64., -38.), (1658., 1669.)),
    'medial_canthus_turn': ((14., 23.), (-74., -46.), (1646., 1663.)),
}
visible_vertices = {}
for name, (xr, yr, zr) in samples.items():
    found = []
    for index, p in enumerate(coords):
        x, y, z = p * 1000.
        if not xr[0] <= abs(x) <= xr[1] or not yr[0] <= y <= yr[1] or not zr[0] <= z <= zr[1]:
            continue
        front_hit = sample((x, -250, z), (0, 1, 0))
        if front_hit is not None and abs(front_hit[1] - y) <= 2.5:
            found.append([index, round(x, 5), round(y, 5), round(z, 5)])
    visible_vertices[name] = found
assert all(visible_vertices.values())
with Path(report_path).open('x') as out:
    json.dump({'vertex_count': len(coords), 'front_sections': front, 'nose_and_mouth_profile': profile,
               'face_visible_vertices': visible_vertices, 'profile_x_indices_mm': [0, -3, 3, -7, 7, -12, 12],
               'world_mm_axes': {'forward': '-Y', 'up': '+Z', 'left': '+X'}}, out, separators=(',', ':'))
print('__ORCH_JSON__:' + json.dumps({'front_sections': len(front_stations), 'profile_sections': len(profile)}))
