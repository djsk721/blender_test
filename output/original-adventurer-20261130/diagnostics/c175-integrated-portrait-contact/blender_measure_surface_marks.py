from collections import defaultdict, Counter
from math import degrees, hypot
from pathlib import Path

from mathutils import Vector
from mathutils.bvhtree import BVHTree

trial = json.loads(Path(trial_path).read_text())
body = scene.objects['SM_BaseBody']
basis = body.data.shape_keys.reference_key
before_keys = tuple(body.data.shape_keys.key_blocks.keys())
key = body.shape_key_add(name='Temporary surface mark replay', from_mix=False)
key.value = 1.
inverse = body.matrix_world.to_3x3().inverted()
views = {
    'eyes_three_quarter': ((0., -.054, 1.655), (.145, -.265, .012), {
        'far_under_eye': (210, 346, 13, 22),
        'near_under_eye': (493, 356, 16, 21),
        'near_alar': (389, 501, 16, 27),
    }),
    'eyes_far_quarter': ((0., -.053, 1.655), (-.178, -.231, .008), {
        'near_under_eye': (214, 365, 13, 26),
        'far_under_eye': (457, 352, 13, 20),
        'near_alar': (316, 550, 18, 14),
    }),
}
scene.render.resolution_x = 672
scene.render.resolution_y = 624
scene.render.resolution_percentage = 100
cameras = {}
for view, (target, offset, marks) in views.items():
    camera_data = bpy.data.cameras.new('Temporary ' + view)
    camera = bpy.data.objects.new(camera_data.name, camera_data)
    scene.collection.objects.link(camera)
    shift = Vector(offset)
    camera.location = Vector(target) + shift
    camera.rotation_euler = (-shift).to_track_quat('-Z', 'Y').to_euler()
    camera_data.lens = 78.
    cameras[view] = camera

def mesh_surface():
    evaluated = body.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    try:
        mesh.calc_loop_triangles()
        positions = [evaluated.matrix_world @ v.co for v in mesh.vertices]
        triangles = [tuple(t.vertices) for t in mesh.loop_triangles]
        polygon_ids = [t.polygon_index for t in mesh.loop_triangles]
        faces = [tuple(p.vertices) for p in mesh.polygons]
        normals = [(evaluated.matrix_world.to_3x3() @ p.normal).normalized() for p in mesh.polygons]
        return positions, triangles, polygon_ids, faces, normals
    finally:
        evaluated.to_mesh_clear()

def sample_regions(tree, polygon_ids):
    regions = {}
    for view, (_, _, marks) in views.items():
        camera = cameras[view]
        camera_frame = camera.data.view_frame(scene=scene)
        xmin, xmax = min(v.x for v in camera_frame), max(v.x for v in camera_frame)
        ymin, ymax = min(v.y for v in camera_frame), max(v.y for v in camera_frame)
        transform = camera.matrix_world.to_3x3()
        origin = camera.matrix_world.translation
        for mark, (cx, cy, dx, dy) in marks.items():
            samples = {}
            for y in range(cy - dy, cy + dy + 1, 2):
                for x in range(cx - dx, cx + dx + 1, 2):
                    ray = (transform @ Vector((xmin+(x+.5)*(xmax-xmin)/672,
                                               ymax-(y+.5)*(ymax-ymin)/624,
                                               camera_frame[0].z))).normalized()
                    hit, normal, triangle, depth = tree.ray_cast(origin, ray, 1.)
                    if hit is not None:
                        samples[x, y] = (polygon_ids[triangle], hit, normal, depth)
            regions[view + '/' + mark] = samples
    return regions

def vector_mm(vector):
    return [round(i * 1000, 4) for i in vector]

replayed = {}
topology = None
for variant in trial['form']['variants']:
    offsets = {int(i): tuple(components) for i, components in variant['offsets_world_um'].items()}
    zero = (0, 0, 0)
    for vertex, rest in enumerate(basis.data):
        key.data[vertex].co = rest.co + inverse @ (Vector(offsets.get(vertex, zero)) / 1e6)
    body.update_tag(refresh={'DATA'})
    bpy.context.view_layer.update()
    points, triangles, owners, faces, normals = mesh_surface()
    assert len(points) == 13102 and len(faces) == 14398
    if topology is None:
        topology = faces
    assert topology == faces
    tree = BVHTree.FromPolygons(points, triangles, all_triangles=True)
    replayed[variant['label']] = (points, normals, sample_regions(tree, owners), offsets)
body.shape_key_remove(key)
assert tuple(body.data.shape_keys.key_blocks.keys()) == before_keys

edges = defaultdict(list)
for face_idx, face in enumerate(topology):
    for i, start in enumerate(face):
        edges[tuple(sorted((start, face[i-1])))].append(face_idx)
old_positions, old_normals, old_marks, _ = replayed['source']
report = {}
for name, (new_positions, new_normals, new_marks, offsets) in replayed.items():
    if name == 'source':
        continue
    changes = {}
    for label, samples in new_marks.items():
        original = old_marks[label]
        shared_pixels = set(samples) & set(original)
        visible_faces = {samples[px][0] for px in shared_pixels} | {original[px][0] for px in shared_pixels}
        sharp_edges = []
        for edge, adjoining in edges.items():
            if len(adjoining) != 2 or visible_faces.isdisjoint(adjoining):
                continue
            front, back = adjoining
            previous = degrees(old_normals[front].angle(old_normals[back], 0.))
            current = degrees(new_normals[front].angle(new_normals[back], 0.))
            if current > previous:
                sharp_edges.append({
                    'vertices': edge, 'faces': adjoining, 'prior_angle_deg': round(previous, 2),
                    'trial_angle_deg': round(current, 2), 'increase_deg': round(current-previous, 2),
                    'source_edge_midpoint_mm': vector_mm((old_positions[edge[0]]+old_positions[edge[1]])/2),
                    'trial_polygon_vertices': {face_id: {j: offsets.get(j, (0, 0, 0)) for j in topology[face_id]}
                                               for face_id in adjoining},
                })
        largest_turn = max(shared_pixels, key=lambda px: samples[px][2].angle(original[px][2], 0.))
        current = samples[largest_turn]
        previous = original[largest_turn]
        changes[label] = {
            'matched_pixels': len(shared_pixels),
            'source_faces_by_pixel_count': dict(Counter(original[px][0] for px in shared_pixels).most_common(8)),
            'trial_faces_by_pixel_count': dict(Counter(samples[px][0] for px in shared_pixels).most_common(8)),
            'largest_edge_sharpening': sorted(sharp_edges, key=lambda row: row['increase_deg'], reverse=True)[:5],
            'max_ray_normal_change': {
                'pixel': largest_turn, 'source_face': previous[0], 'trial_face': current[0],
                'source_world_mm': vector_mm(previous[1]), 'trial_world_mm': vector_mm(current[1]),
                'turn_deg': round(degrees(current[2].angle(previous[2], 0.)), 2),
                'ray_depth_delta_mm': round((current[3] - previous[3]) * 1000, 4),
            },
        }
    report[name] = changes
with open(report_path, 'x') as output:
    json.dump({'markup': views, 'changes': report, 'resolution': [672, 624]}, output)
print('__ORCH_JSON__:' + json.dumps({'variants': list(replayed), 'sample_regions': 6}))
