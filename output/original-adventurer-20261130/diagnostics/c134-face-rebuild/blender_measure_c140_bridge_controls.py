from mathutils.bvhtree import BVHTree


def edge_incidence(faces):
    incidences = {}
    for index, polygon in enumerate(faces):
        for a, b in zip(polygon, polygon[1:] + polygon[:1], strict=True):
            incidences.setdefault(tuple(sorted((a, b))), []).append(index)
    return incidences


def bridge_segment(points, edge, limit):
    a, b = (points[i] * 1000 for i in edge)
    assert 0 < b.z - a.z
    slope = (b.y - a.y) / (b.z - a.z)
    options = []
    for t in (.25, .375, .5, .625, .75):
        p = a.lerp(b, t)
        monotone_below = p.y - a.y
        slope_above = limit * (b.z - p.z) - (b.y - p.y)
        options.append({'edge_fraction': t, 'baseline_xyz_mm': list(p),
                        'maximum_forward_offset_mm': max(0., min(monotone_below, slope_above))})
    return {'vertices': edge, 'source_slope_mm_per_mm': slope, 'interior_control_samples': options}


body = scene.objects['SM_BaseBody']
assert bc.evaluated_mesh_fingerprint(body) == expected_head
points, triangles, owners, faces, _ = measure_mesh(body)
mesh = body.data
assert len(points) == len(mesh.vertices)
assert faces == [tuple(face.vertices) for face in mesh.polygons]
eye_vertices = {i for rows in orbits.values() for row in rows for i in row[3:] if i is not None}
main_edge = (10340, 10341)
upper_edge = (10341, 10380)
incidences = edge_incidence(faces)
primary = incidences[main_edge]
neighbor_edges = []
for i in primary:
    polygon = faces[i]
    assert len(polygon) == 4
    opposite = tuple(v for v in polygon if v not in main_edge)
    edge = tuple(sorted(opposite))
    assert i in incidences[edge]
    neighbor_edges.append(edge)
local_faces = set(primary) | {i for edge in neighbor_edges for i in incidences[edge]} | set(incidences[upper_edge])
triangulations = {i: [] for i in local_faces}
for index, owner in enumerate(owners):
    if owner in triangulations:
        triangulations[owner].append(triangles[index])
local_vertices = {v for i in local_faces for v in faces[i]}
segments = {'lower_main_edge': bridge_segment(points, main_edge, maximum_source_slope),
            'upper_sightline_edge': bridge_segment(points, upper_edge, maximum_source_slope)}
witnesses = {
    'measured_slope_limit': maximum_source_slope,
    'segments': segments,
    'lower_edge_face_ids': primary,
    'lateral_edge_pairs': [{'edge': edge, 'face_ids': incidences[edge]} for edge in neighbor_edges],
    'native_face_details': {
        i: {'vertices': faces[i], 'triangles': triangulations[i], 'material_index': mesh.polygons[i].material_index,
            'protected_orbit_ids': sorted(eye_vertices.intersection(faces[i]))}
        for i in sorted(local_faces)
    },
    'native_vertex_positions_mm': {i: list(points[i] * 1000) for i in sorted(local_vertices)},
    'shape_key_names': [key.name for key in mesh.shape_keys.key_blocks],
    'uv_names': [uv.name for uv in mesh.uv_layers],
}
with open(report_path, 'x') as stream:
    json.dump(witnesses, stream, separators=(',', ':'))
print('__ORCH_JSON__:' + json.dumps({
    'source_bridge_edge_faces': len(primary),
    'interior_bridge_candidates': sum(row['maximum_forward_offset_mm'] > .3
                                      for row in segments['lower_main_edge']['interior_control_samples']),
}))
