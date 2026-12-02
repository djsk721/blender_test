from hashlib import sha256
from math import cos, radians, sin
from pathlib import Path

from mathutils import Vector
from mathutils.bvhtree import BVHTree


MIDFACE_CAMERAS = {
    'nose_front': {'target': [0., -.067, 1.635], 'offset': [0., -.335, .005], 'lens': 89.},
    'nose_profile': {'target': [0., -.067, 1.635], 'offset': [.338, -.007, .006], 'lens': 89.},
    'nose_left_quarter': {'target': [0., -.061, 1.631], 'offset': [.231, -.245, .014], 'lens': 86.},
    'nose_right_quarter': {'target': [0., -.061, 1.631], 'offset': [-.231, -.245, .014], 'lens': 86.},
}


def midface_profile(mesh):
    points, triangles, owners, _, _ = mesh
    edges = {}
    for index, triangle in enumerate(triangles):
        if not any(abs(points[i].x) <= .021 and points[i].y < -.045 and 1.605 < points[i].z < 1.675
                   for i in triangle):
            continue
        a, b, c = triangle
        for i, j in ((a, b), (b, c), (c, a)):
            edges[tuple(sorted((i, j)))] = index
    result = {}
    for step in range(3230, 3341):
        z = step * .0005
        nearest = None
        for (a, b), index in edges.items():
            p, q = points[a], points[b]
            if p.z == q.z or not min(p.z, q.z) <= z <= max(p.z, q.z):
                continue
            hit = p.lerp(q, (z - p.z) / (q.z - p.z))
            if nearest is None or hit.y < nearest[0].y:
                nearest = (hit, (a, b), index)
        if nearest is not None:
            point, edge, index = nearest
            result[step / 2] = {'xyz_mm': [round(value * 1000, 5) for value in point],
                                'edge': edge, 'triangle': triangles[index], 'polygon': owners[index]}
    return result


def midface_charts(mesh):
    _, triangles, owners, _, tree = mesh
    tables = {}
    for yaw in (0, 42, -42):
        angle = radians(yaw)
        anterior = Vector((sin(angle), -cos(angle), 0.))
        horizontal = Vector((cos(angle), sin(angle), 0.))
        chart = {}
        for z in range(1600, 1670, 2):
            for u in range(-66, 67, 3):
                origin = anterior * .24 + horizontal * (u * .001) + Vector((0., 0., z * .001))
                point, normal, index, _ = tree.ray_cast(origin, -anterior, .32)
                if point is not None:
                    chart[f'{u},{z}'] = {'xyz_mm': [round(q * 1000, 5) for q in point],
                                         'normal': [round(q, 6) for q in normal],
                                         'polygon': owners[index], 'triangle': triangles[index]}
        tables[yaw] = chart
    return tables


body = scene.objects['SM_BaseBody']
assert bc.evaluated_mesh_fingerprint(body) == expected_head
mesh = measure_mesh(body)
points = mesh[0]
registered = {i for rows in orbits.values() for row in rows for i in row if i is not None}
patch = {i for i, (x, y, z) in enumerate(points) if abs(x) < .068 and y < -.018 and 1.598 < z < 1.675}
adjacent = {i: [] for i in patch}
for edge in body.data.edges:
    first, second = edge.vertices
    if first in patch:
        adjacent[first].append(second)
    if second in patch:
        adjacent[second].append(first)
records = {i: {'xyz_mm': [round(q * 1000, 5) for q in points[i]],
              'neighbors': sorted(adjacent[i]), 'orbital_row': i in registered} for i in sorted(patch)}
profile = midface_profile(mesh)
charts = midface_charts(mesh)
frame = {'min': [-.537, -.2685, 0.], 'max': [.537, .2685, 1.79], 'center': [0., 0., .895],
         'size': [1.074, .537, 1.79]}
renders = bt.render_standard_views(
    scene, output_renders, 'source', views=list(MIDFACE_CAMERAS), res=(672, 624), samples=16,
    focus_boxes=MIDFACE_CAMERAS, use_gpu=True, mode='clay', verify_framing=True, comparison_bounds=frame,
)['renders']
assert len(renders) == len(MIDFACE_CAMERAS)
for r in renders:
    r['sha256'] = sha256(Path(r['path']).read_bytes()).hexdigest()
with open(report_path, 'x') as stream:
    json.dump({'native_vertices': records, 'nasal_sagittal_profile_by_z_mm': profile,
               'view_sections': charts, 'renders': renders}, stream, separators=(',', ':'))
print('__ORCH_JSON__:' + json.dumps({'sections': len(charts), 'native_controls': len(records),
                                     'profile_slices': len(profile)}))
