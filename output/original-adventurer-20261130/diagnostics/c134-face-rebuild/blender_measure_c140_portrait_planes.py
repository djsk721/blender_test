from math import cos, radians, sin

from mathutils import Vector
from mathutils.bvhtree import BVHTree


def portrait_sections(mesh):
    _, _, owners, _, tree = mesh
    charts = {}
    for yaw in (0, 42, -42, 88, -88):
        angle = radians(yaw)
        look = Vector((sin(angle), -cos(angle), 0.))
        right = Vector((cos(angle), sin(angle), 0.))
        table = {}
        for z in range(1546, 1680, 3):
            for u in range(-70, 71, 4):
                origin = look*.22 + right*(u*.001) + Vector((0., 0., z*.001))
                hit, normal, triangle, depth = tree.ray_cast(origin, -look, .28)
                if hit is not None:
                    table[f'{u},{z}'] = {
                        'point_mm': [round(v*1000., 5) for v in hit],
                        'normal': [round(v, 6) for v in normal],
                        'depth_mm': round(220.-depth*1000., 5),
                        'polygon': owners[triangle],
                    }
        charts[yaw] = table
    return charts


def portrait_witnesses(tree):
    front = Vector((0., 1., 0.))
    sites = {
        'cheekbone_L': (47, 1626), 'cheekbone_R': (-47, 1626),
        'side_cheek_L': (46, 1608), 'side_cheek_R': (-46, 1608),
        'lower_orbit_L': (34, 1643), 'lower_orbit_R': (-34, 1643),
        'alar_L': (15, 1624), 'alar_R': (-15, 1624),
        'bridge': (0, 1648), 'nasal_tip': (0, 1626),
        'philtrum': (0, 1596), 'upper_lip': (5, 1588), 'lower_lip': (4, 1577),
        'sub_lip': (0, 1570), 'central_chin': (0, 1555),
    }
    readings = {}
    for name, (x, z) in sites.items():
        hit = tree.ray_cast(Vector((x*.001, -.235, z*.001)), front, .28)[0]
        assert hit is not None, name
        readings[name] = round(hit.y*1000., 5)
    spread = {}
    for side, sign in (('L', 1.), ('R', -1.)):
        spread[side] = {}
        for y,z in ((-32, 1580), (-32, 1570), (-38, 1558), (-29, 1600), (-38, 1625)):
            hit = tree.ray_cast(Vector((sign*.16, y*.001, z*.001)), Vector((-sign,0.,0.)), .24)[0]
            if hit is not None:
                spread[side][f'{y},{z}'] = round(sign*hit.x*1000., 5)
    return {'frontal_depth_mm': readings, 'lateral_width_from_center_mm': spread}


body = scene.objects['SM_BaseBody']
assert bc.evaluated_mesh_fingerprint(body) == expected_head
mesh = measure_mesh(body)
points = mesh[0]
guard_key = body.data.shape_keys.key_blocks['Tarin Vey neutral lip contact']
guard = {i: [round(q*1000., 5) for q in points[i]] for i,v in enumerate(guard_key.data)
         if (v.co-guard_key.relative_key.data[i].co).length > 3e-7}
assert len(guard) == 15
charts = portrait_sections(mesh)
markers = {}
for side, rows in orbits.items():
    reverse = points[rows[16][7]].z < points[rows[48][7]].z
    markers[side] = {
        c: {r: {'id': row[r], 'point_mm': [round(q*1000.,5) for q in points[row[r]]]} for r in range(2,9)}
        for c in range(0,64,4) for row in (rows[(-c if reverse else c)%64],)
    }
result = {'charts': charts, 'oral_contact': guard, 'orbital_markers': markers,
          'witnesses': portrait_witnesses(mesh[-1])}
with open(report_path, 'x') as stream:
    json.dump(result, stream, separators=(',', ':'))
print('__ORCH_JSON__:' + json.dumps({'rays': sum(len(c) for c in charts.values()),
                                     'oral_contact_vertices': len(guard)}))
