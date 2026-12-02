from hashlib import sha256
from itertools import groupby

from mathutils import Vector
from mathutils.bvhtree import BVHTree


def ray_witness(hit, triangles, owners):
    location, normal, triangle_id, _ = hit
    if location is None:
        return None
    return {
        'position_mm': [round(value * 1000, 5) for value in location],
        'normal': [round(value, 6) for value in normal],
        'polygon': owners[triangle_id], 'triangle': triangles[triangle_id],
    }


def trace_mouth_seam(mesh, direction, expected=None):
    _, triangles, owners, _, surface = mesh
    heights = tuple(range(158090, 158410, 5))
    groups = []
    openings = []
    passed_through_locally = 0
    for x in range(-135, 136):
        column = {}
        for z in heights:
            origin = Vector((x * .0001, -.077, z * 1e-5)) - direction * .145
            hit = surface.ray_cast(origin, direction, .24)
            column[z] = hit
            if hit[0] is None or hit[0].y > -.044:
                openings.append((x, z))
        depths = lambda z: column[z][0] is None or column[z][0].y > -.044
        for is_open, group in groupby(heights, key=depths):
            if not is_open:
                continue
            zs = list(group)
            below = column.get(zs[0] - 5)
            above = column.get(zs[-1] + 5)
            deeper = column[zs[len(zs) // 2]]
            missed = sum(column[z][0] is None for z in zs)
            passed_through_locally += missed
            groups.append({
                'x_mm': round(x * .1, 5), 'sampled_z_mm': [round(z * .01, 5) for z in zs],
                'sampling_thickness_mm': round(len(zs) * .05, 5),
                'lower_front_boundary': ray_witness(below, triangles, owners) if below else None,
                'upper_front_boundary': ray_witness(above, triangles, owners) if above else None,
                'middle_ray_deeper_hit': ray_witness(deeper, triangles, owners),
                'missed_within_ray_length': missed,
            })
    signature = sha256(repr(openings).encode()).hexdigest()
    if expected is not None:
        assert expected['sample_signature'] == signature and expected['gap_samples'] == len(openings)
    return {
        'gap_samples': len(openings), 'gap_area_mm2': len(openings) * .005, 'sample_signature': signature,
        'misses_within_240mm_ray_length': passed_through_locally,
        'scan_direction': list(direction), 'opening_columns': groups,
    }


body = scene.objects['SM_BaseBody']
assert bc.evaluated_mesh_fingerprint(body) == expected_head
mesh = measure_mesh(body)
views = {
    name: trace_mouth_seam(mesh, Vector((angle, 1., 0.)).normalized(), expected_aperture[name])
    for name, angle in (('front', 0.), ('right', .25), ('left', -.25))
}
witness_ids = set()
for view in views.values():
    for opening in view['opening_columns']:
        for key in ('lower_front_boundary', 'upper_front_boundary', 'middle_ray_deeper_hit'):
            if opening[key] is not None:
                witness_ids.update(opening[key]['triangle'])
positions = {i: [round(value * 1000., 5) for value in mesh[0][i]] for i in sorted(witness_ids)}
with open(report_path, 'x') as stream:
    json.dump({'views': views, 'witness_vertices_mm': positions}, stream, separators=(',', ':'))
print('__ORCH_JSON__:' + json.dumps({'views': len(views), 'front_gap_samples': views['front']['gap_samples']}))
