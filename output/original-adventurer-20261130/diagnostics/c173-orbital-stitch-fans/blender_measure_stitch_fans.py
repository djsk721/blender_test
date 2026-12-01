from hashlib import sha256
from pathlib import Path

study_file = Path(fit_study_path)
study = json.loads(study_file.read_text())['ckpt_173']['form']
locked = set(study['variants'][0]['locked_mouth_and_eye_ids'])
stitch_polygons = {
    'near_brow_step': 10396,
    'near_outer_cheek_mark': 10448,
    'outer_orbit_mark': 11405,
    'nasal_cheek_mark': 11353,
}

def edge_ids(face):
    return [tuple(sorted(pair)) for pair in zip(face, (*face[1:], face[0]))]

edge_owners = defaultdict(list)
vertex_owners = defaultdict(set)
for face_id, face in enumerate(faces):
    for edge in edge_ids(face):
        edge_owners[edge].append(face_id)
    for index in face:
        vertex_owners[index].add(face_id)

def newell_area(ids):
    first = p[ids[0]]
    vectors = ((p[a] - first).cross(p[b] - first) for a, b in zip(ids[1:], ids[2:]))
    return sum(vectors, Vector()) * .5

def compact_vector(v, multiplier=1.):
    return [round(float(a) * multiplier, 6) for a in v]

fans = {}
for label, face_id in stitch_polygons.items():
    central = faces[face_id]
    assert len(central) == 3
    edge_neighbors = {f for edge in edge_ids(central) for f in edge_owners[edge]} - {face_id}
    assert len(edge_neighbors) == 3
    ring_ids = set().union(*(vertex_owners[i] for i in central))
    support_faces = ring_ids - {face_id} - edge_neighbors
    reference_normal = sum((newell_area(faces[fid]) for fid in edge_neighbors), Vector()).normalized()
    assert reference_normal.length > .99
    measured = []
    for edge in edge_ids(central):
        neighbor = next(fid for fid in edge_owners[edge] if fid != face_id)
        apex = next(i for i in central if i not in edge)
        other = [i for i in faces[neighbor] if i not in edge]
        tangent = p[edge[1]] - p[edge[0]]
        outward = tangent.normalized().cross(reference_normal).normalized()
        center = (p[edge[0]] + p[edge[1]]) * .5
        apex_side = float((p[apex] - center).dot(outward))
        opposite_side = sum(float((p[i] - center).dot(outward)) for i in other) / len(other)
        altitude = (p[apex] - p[edge[0]]).cross(tangent).length / tangent.length
        measured.append({
            'edge': edge, 'neighbor': neighbor, 'apex': apex, 'apex_locked': apex in locked,
            'edge_length_mm': round(tangent.length * 1000., 5),
            'true_triangle_altitude_mm': round(altitude * 1000., 5),
            'tangent_apex_signed_offset_mm': round(apex_side * 1000., 5),
            'tangent_neighbor_signed_offset_mm': round(opposite_side * 1000., 5),
            'triangle_and_neighbor_same_side': apex_side * opposite_side > 0.,
            'normal_angle_degrees': round(math.degrees(newell_area(central).angle(newell_area(faces[neighbor]), 0.)), 4),
        })
    vertex_ids = sorted({i for fid in ring_ids for i in faces[fid]})
    fans[label] = {
        'central_face': face_id, 'central_vertices': central, 'area_mm2': round(newell_area(central).length * 1e6, 6),
        'neighbor_area_weighted_normal': compact_vector(reference_normal),
        'normal_departure_degrees': round(math.degrees(newell_area(central).angle(reference_normal, 0.)), 4),
        'shared_edges': measured,
        'local_faces': {fid: faces[fid] for fid in sorted(ring_ids)},
        'faces_outside_stitch': sorted(support_faces),
        'vertices': {i: {'world_mm': compact_vector(p[i], 1000.), 'locked': i in locked} for i in vertex_ids},
    }
with open(report_path, 'x') as output:
    json.dump({'fit_study_sha256': sha256(study_file.read_bytes()).hexdigest(),
               'body_vertices': len(p), 'body_faces': len(faces), 'stitch_fans': fans}, output, separators=(',', ':'))
print('__ORCH_JSON__:' + json.dumps({'vertices':len(p),'faces':len(faces),'stitch_fans':len(fans)}))
