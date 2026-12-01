from pathlib import Path

from mathutils import Vector
from mathutils.bvhtree import BVHTree


body = scene.objects['SM_BaseBody']
assert body.data.shape_keys.key_blocks['Tarin dry eyelid and cheek contour'].value == 1.
evaluated = body.evaluated_get(bpy.context.evaluated_depsgraph_get())
mesh = evaluated.to_mesh()
try:
    points = [evaluated.matrix_world @ v.co for v in mesh.vertices]
    mesh.calc_loop_triangles()
    triangles = [tuple(t.vertices) for t in mesh.loop_triangles]
    owners = [t.polygon_index for t in mesh.loop_triangles]
finally:
    evaluated.to_mesh_clear()
assert len(points) == 13102
body_tree = BVHTree.FromPolygons(points, triangles, all_triangles=True)
study = json.loads(Path(study_path).read_text())['form']
part = next(v for v in study['variants'] if v['label'] == 'moderate')
protected = study['locked_vertices'] + [int(i) for i in part['offsets_world_um']]

def sample(x_m, z_m):
    point, normal, index, _ = body_tree.ray_cast(Vector((x_m, -.25, z_m)), Vector((0., 1., 0.)), .24)
    if point is None:
        return None
    return {'y_mm': round(point.y * 1000., 4), 'normal': [round(v, 5) for v in normal],
            'polygon_id': owners[index], 'vertex_ids': triangles[index]}


def depth_section(sign, z_mm, widths):
    return {x_mm: sample(sign * x_mm * .001, z_mm * .001) for x_mm in widths}


rows = [1618, 1622, 1626, 1630, 1634, 1638, 1642, 1646, 1650, 1656, 1660, 1665, 1670, 1675, 1680]
cols = [8, 12, 16, 20, 24, 28, 32, 36, 40, 44, 48, 52, 56, 60, 64, 68]
sections = {
    side: {z: depth_section(sign, z, cols) for z in rows}
    for side, sign in (('L', 1), ('R', -1))
}
regions = {
    'brow': ((16., 48.), (1661., 1681.)),
    'temple_turn': ((48., 66.), (1647., 1681.)),
    'malar_support': ((31., 57.), (1634., 1649.)),
    'midcheek_recovery': ((28., 59.), (1618., 1637.)),
}
preserve = set(protected)
candidates = {}
for side, sign in (('L', 1), ('R', -1)):
    candidates[side] = {}
    for name, ((xmin, xmax), (zmin, zmax)) in regions.items():
        pts = []
        for i, p in enumerate(points):
            x, y, z = p * 1000.
            if not (xmin <= sign * x <= xmax and zmin <= z <= zmax and y < -20.):
                continue
            hit = sample(p.x, p.z)
            if hit is not None and abs(hit['y_mm'] - y) <= 2.5:
                pts.append({'id': i, 'world_mm': [round(x, 4), round(y, 4), round(z, 4)], 'protected': i in preserve})
        summary = {'count': len(pts), 'protected': sum(p['protected'] for p in pts),
                   'visible_candidates': pts}
        candidates[side][name] = summary
assert all(len(row) == len(cols) and any(val is not None for val in row.values())
           for side in sections.values() for row in side.values())
with Path(report_path).open('x') as result:
    json.dump({'hemisphere_sections': sections, 'adjacent_visible_surface': candidates,
               'source_preserve_ids': sorted(preserve),
               'units': 'World millimetres. Positive Z is superior. More negative Y is anterior.'}, result, separators=(',', ':'))
print('__ORCH_JSON__:' + json.dumps({'valid_rows': sum(len(side) for side in sections.values())}))
