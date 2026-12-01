from collections import defaultdict
from hashlib import sha256
from pathlib import Path
from struct import pack

from mathutils import Vector
from mathutils.bvhtree import BVHTree


def mesh_geometry(obj):
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    try:
        points = [evaluated.matrix_world @ v.co for v in mesh.vertices]
        mesh.calc_loop_triangles()
        triangles = [tuple(tri.vertices) for tri in mesh.loop_triangles]
        faces = [tuple(f.vertices) for f in mesh.polygons]
        return points, faces, BVHTree.FromPolygons(points, triangles, all_triangles=True)
    finally:
        evaluated.to_mesh_clear()


def vec_mm(point):
    return [round(v * 1000., 5) for v in point]


def angular(a, b):
    if a.length == 0. or b.length == 0.:
        return None
    return round(math.degrees(a.angle(b)), 5)


def clearance(globe, point):
    hit, normal, _, distance = globe.find_nearest(point)
    return round((point - hit).dot(normal) * 1000., 5), round(distance * 1000., 5)


def positioned_mesh_digest(obj, coords, faces):
    value = sha256()
    for point in coords:
        value.update(pack('<fff', *point))
    for face in faces:
        value.update(pack('<' + 'I' * (1 + len(face)), len(face), *face))
    return value.hexdigest()


body = scene.objects['SM_BaseBody']
native = body.data
points, faces, tree = mesh_geometry(body)
assert len(native.vertices) == len(points) and len(native.polygons) == len(faces)
owners = defaultdict(list)
for face_id, face in enumerate(faces):
    for edge in zip(face, (*face[1:], face[0])):
        owners[tuple(sorted(edge))].append(face_id)
all_coordinates = {}
eye_reports = {}
for side, sign in (('L', 1), ('R', -1)):
    eye = scene.objects['SM_Eye_Seated_' + side]
    eye_points, eye_faces, globe = mesh_geometry(eye)
    ids = orbital_ids[side]
    loop_points = [points[col[7]] for col in ids]
    flagged = {i for col in ids for i in col}
    assert len(ids) == 64 and len(flagged) == 64 * 13
    inner = min(range(64), key=lambda c: sign * loop_points[c].x)
    outer = max(range(64), key=lambda c: sign * loop_points[c].x)
    assert inner != outer
    width = sign * (loop_points[outer].x - loop_points[inner].x)
    height = max(p.z for p in loop_points) - min(p.z for p in loop_points)
    rise = loop_points[outer].z - loop_points[inner].z
    normal_xz = Vector((-rise, 0., sign * width)).normalized()
    if normal_xz.z < 0:
        normal_xz.negate()
    columns = []
    for c, col in enumerate(ids):
        point = loop_points[c]
        u = sign * (point.x - loop_points[inner].x) / width
        top = (point - loop_points[inner]).dot(normal_xz)
        radial = [(points[i] - point) for i in col]
        dry_to_wet = [round((a - b).length * 1000., 5) for a, b in zip(radial, radial[1:])]
        bend = [angular(b - a, c - b) for a, b, c in zip(radial, radial[1:], radial[2:])]
        signed = [clearance(globe, points[i])[0] for i in col]
        next_col = ids[(c + 1) % 64]
        matched = []
        for rail in range(12):
            direction = (col[rail], next_col[rail])
            following = (col[rail + 1], next_col[rail + 1])
            both = set(owners[tuple(sorted(direction))]) & set(owners[tuple(sorted(following))])
            matched.append(sorted(both))
        columns.append({'fraction_inside_to_outside': round(u, 6),
                        'upper_offset_from_canthal_line_mm': round(top * 1000., 5),
                        'vertex_ids': col, 'relative_rim_mm': [vec_mm(p) for p in radial],
                        'rail_link_mm': dry_to_wet, 'cross_section_bends_degrees': bend,
                        'signed_height_above_globe_mm': signed, 'band_quad_polygon': matched})
    patch_polygons = {fid for data in columns for band in data['band_quad_polygon'] for fid in band}
    boundary = [i for col in ids for i in (col[0], col[12])]
    key_support = {}
    basis = native.shape_keys.reference_key
    for key in native.shape_keys.key_blocks:
        if key == basis:
            continue
        area = [i for i in flagged if (key.data[i].co - key.relative_key.data[i].co).length >= 1e-7]
        if area:
            key_support[key.name] = {'value': key.value, 'local_vertices_changed': len(area), 'relative_to': key.relative_key.name}
    eye_reports[side] = {
        'projected_width_mm': width * 1000., 'projected_height_mm': height * 1000.,
        'inner_column': inner, 'outer_column': outer, 'canthal_tilt_degrees': math.degrees(math.atan2(rise, width)),
        'globe_transform': [list(row) for row in eye.matrix_world],
        'globe_geometry_sha256': positioned_mesh_digest(eye, eye_points, eye_faces),
        'outer_and_return_boundary_ids': boundary,
        'quads_confirmed': sum(bool(band) for data in columns for band in data['band_quad_polygon']),
        'patch_polygon_count': len(patch_polygons), 'columns': columns, 'existing_shape_key_support': key_support,
    }
    all_coordinates.update({i: {'world_mm': vec_mm(points[i]), 'basis_local_m': list(basis.data[i].co),
                                'weight_groups': [[native.vertices[i].index, w.group, round(w.weight, 8)]
                                                  for w in native.vertices[i].groups]}
                            for i in flagged})
with Path(report_path).open('x') as output:
    json.dump({'vertex_count': len(points), 'polygon_count': len(faces),
               'scale_length': scene.unit_settings.scale_length, 'eyes': eye_reports,
               'orbital_vertex_coordinates_and_weights': all_coordinates,
               'shape_key_inventory': [key.name for key in native.shape_keys.key_blocks]}, output, separators=(',', ':'))
print('__ORCH_JSON__:' + json.dumps({'vertices': len(points), 'eyes': len(eye_reports)}))
