from pathlib import Path

from mathutils import Vector
from mathutils.bvhtree import BVHTree


def globe_geometry(obj):
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    try:
        points = [evaluated.matrix_world @ v.co for v in mesh.vertices]
        mesh.calc_loop_triangles()
        return points, [tuple(t.vertices) for t in mesh.loop_triangles]
    finally:
        evaluated.to_mesh_clear()


def bounds(points):
    return Vector(tuple(min(p[i] for p in points) for i in range(3))), Vector(tuple(max(p[i] for p in points) for i in range(3)))


def read_clearance(surface, point):
    near, normal, _, _ = surface.find_nearest(point)
    return (point - near).dot(normal), normal


def fit_contact(surface, old_surface, point, x, z):
    front = Vector((0., 1., 0.))
    reference = old_surface.ray_cast(Vector((point.x, -.25, point.z)), front, .25)[0]
    target = surface.ray_cast(Vector((x, -.25, z)), front, .25)[0]
    if reference is None or target is None:
        return None
    wanted, _ = read_clearance(old_surface, point)
    fit = Vector((x, target.y + point.y - reference.y, z))
    for _ in range(9):
        signed, normal = read_clearance(surface, fit)
        if abs(signed - wanted) <= 1.5e-6:
            return fit, signed - wanted
        if normal.y > -.25:
            return None
        fit.y += max(-.001, min(.001, (wanted - signed) / normal.y))
    return None


def rescale(points, center, scales, recess):
    return [Vector(tuple(center[i] + scales[i] * (p[i] - center[i]) for i in range(3)))
            + Vector((0., recess, 0.)) for p in points]


def vector_mm(point):
    return [round(x * 1000., 5) for x in point]


body = scene.objects['SM_BaseBody']
body_points, _ = globe_geometry(body)
trials = [
    {'name': 'reference', 'margin_scale': [1., 1.], 'globe_scale': [1., 1., 1.], 'posterior_m': 0.},
    {'name': 'taller_recessed', 'margin_scale': [1.02, 1.15], 'globe_scale': [1.02, 1.00, 1.075], 'posterior_m': .00080},
    {'name': 'strong_taller_recessed', 'margin_scale': [1.03, 1.22], 'globe_scale': [1.03, 1.00, 1.105], 'posterior_m': .00120},
]
eyes = {}
for side, sign in (('L', 1), ('R', -1)):
    globe = scene.objects['SM_Eye_Seated_' + side]
    globe_points, triangulation = globe_geometry(globe)
    lo, hi = bounds(globe_points)
    center = (lo + hi) * .5
    anterior = min(globe_points, key=lambda p: p.y)
    source_bvh = BVHTree.FromPolygons(globe_points, triangulation, all_triangles=True)
    orbit = orbital_ids[side]
    rim = [body_points[col[7]] for col in orbit]
    a = min(rim, key=lambda q: sign*q.x)
    b = max(rim, key=lambda q: sign*q.x)
    rim_center = (a + b) * .5
    slope = (b.z - a.z) / (b.x - a.x)
    results = []
    for variant in trials:
        scale_x, scale_z = variant['margin_scale']
        geometry = rescale(globe_points, center, variant['globe_scale'], variant['posterior_m'])
        globe_bvh = BVHTree.FromPolygons(geometry, triangulation, all_triangles=True)
        offset_by_row = {}
        projected = []
        failures = []
        worst_residual = 0.
        for column, ids in enumerate(orbit):
            for rail in (7, 8):
                vertex = ids[rail]
                p = body_points[vertex]
                x = rim_center.x + (p.x - rim_center.x) * scale_x
                old_line = rim_center.z + slope * (p.x - rim_center.x)
                new_line = rim_center.z + slope * (x - rim_center.x)
                z = new_line + (p.z - old_line) * scale_z
                fitted = fit_contact(globe_bvh, source_bvh, p, x, z)
                if fitted is None:
                    failures.append([column, rail])
                    continue
                q, error = fitted
                worst_residual = max(worst_residual, abs(error))
                offset_by_row[vertex] = vector_mm(q - p)
                if rail == 7:
                    projected.append(q)
        extent = [round((max(v[i] for v in projected) - min(v[i] for v in projected)) * 1000., 5)
                  for i in (0, 2)] if projected else []
        results.append({
            **variant, 'feasible_orbital_vertices': len(offset_by_row), 'failed_column_and_rail': failures,
            'largest_contact_translation_mm': max((Vector(v).length for v in offset_by_row.values()), default=0.),
            'max_signed_residual_mm': worst_residual * 1000., 'projected_aperture_width_and_height_mm': extent,
            'offset_from_source_mm_by_vertex': offset_by_row,
        })
    eyes[side] = {
        'globe_bounds_min_mm': vector_mm(lo), 'globe_bounds_max_mm': vector_mm(hi),
        'reproportion_center_mm': vector_mm(center), 'anterior_apex_mm': vector_mm(anterior),
        'neutral_aperture_center_mm': vector_mm(rim_center), 'neutral_canthus_slope': slope,
        'results': results,
    }
with Path(report_path).open('x') as out:
    json.dump({'eyes': eyes, 'source_restored': True,
               'study_scope': 'Projected aperture support and exact signed contact feasibility only'}, out, separators=(',', ':'))
print('__ORCH_JSON__:' + json.dumps({'eyes': len(eyes), 'trials': len(trials)}))
