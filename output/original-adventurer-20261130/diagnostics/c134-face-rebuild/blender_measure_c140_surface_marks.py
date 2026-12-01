from collections import Counter
from math import degrees

from mathutils import Vector
from mathutils.bvhtree import BVHTree


head = scene.objects['SM_BaseBody']
assert bc.evaluated_mesh_fingerprint(head) == expected['body_evaluated_geometry']
region_views = {
    'temple': {
        'view': bc.face_focus_boxes(scene)['face_three_quarter'],
        'dimensions': (480, 600),
        'pixel_rect': (259, 227, 283, 252),
        'source_image': 'native-contacting-lids-renders/source_lookdev_face_three_quarter.png',
    },
    'lower_outer_orbit': {
        'view': {'target': [0., -.054, 1.655], 'offset': [.145, -.265, .012], 'lens': 78.},
        'dimensions': (672, 624),
        'pixel_rect': (526, 380, 556, 407),
        'source_image': 'native-contacting-lids-renders/source_detail_eyes_three_quarter.png',
    },
}
if reblock_marks:
    near_camera = {'target': [0., -.054, 1.655], 'offset': [.145, -.265, .012], 'lens': 78.}
    far_camera = {'target': [0., -.053, 1.655], 'offset': [-.178, -.231, .008], 'lens': 78.}
    region_views = {
        name: {'view': camera, 'dimensions': (672, 624), 'pixel_rect': box,
               'source_image': f'native-canthal-overlap-renders/source_detail_{view}.png'}
        for name, camera, box, view in (
            ('outer_lower_left', near_camera, (527, 378, 564, 403), 'eyes_three_quarter'),
            ('outer_upper_right', far_camera, (41, 270, 88, 299), 'eyes_far_quarter'),
            ('nasal_right', far_camera, (300, 352, 374, 382), 'eyes_far_quarter'),
        )
    }
objects = {head.name: head}
objects.update({m.name: m for m in scene.objects if m.type == 'MESH'
                and m.name.startswith(('SM_Brow_', 'SM_Hair_', 'SM_Ear_', 'SM_Eye_Seated_'))})
assert all(bc.evaluated_mesh_fingerprint(o) == expected['other_meshes'][n]
           for n, o in objects.items() if o != head)
surfaces = {name: measure_mesh(obj) for name, obj in objects.items()}
body_pts, _, _, body_faces, _ = surfaces[head.name]
report = {}
camera = bpy.data.cameras.new('Temporary surface mark ray measurements')
dimensions = (scene.render.resolution_x, scene.render.resolution_y)
try:
    for kind, parameters in region_views.items():
        spec = parameters['view']
        target = Vector(spec['target'])
        origin = target+Vector(spec['offset'])
        rotation = (target-origin).to_track_quat('-Z', 'Y')
        camera.lens = spec['lens']
        width, height = parameters['dimensions']
        scene.render.resolution_x, scene.render.resolution_y = width, height
        frame = camera.view_frame(scene=scene)
        x_min, x_max = min(v.x for v in frame), max(v.x for v in frame)
        y_min, y_max = min(v.y for v in frame), max(v.y for v in frame)
        traced = {}
        x0, y0, x1, y1 = parameters['pixel_rect']
        for py in range(y0, y1+1):
            y = y_max-(py+.5)*(y_max-y_min)/height
            for px in range(x0, x1+1):
                x = x_min+(px+.5)*(x_max-x_min)/width
                direction = (rotation @ Vector((x, y, frame[0].z))).normalized()
                contacts = []
                for name, (_, _, owners, _, tree) in surfaces.items():
                    pos, normal, triangle, distance = tree.ray_cast(origin, direction, 2.)
                    if pos is not None:
                        contacts.append((distance, name, pos, normal, owners[triangle]))
                if not contacts:
                    continue
                contacts.sort(key=lambda r: r[0])
                distance, name, pos, normal, polygon = contacts[0]
                traced[px, py] = (name, polygon, pos, normal,
                                   1000.*(contacts[1][0]-distance) if len(contacts) > 1 else None)
        keys = sorted(traced)
        assert len(traced) > 200, (kind, len(traced))
        counts = Counter(hit[0] for hit in traced.values())
        jumps = []
        for x, y in keys:
            first = traced[x, y]
            for neighbor in ((x+1,y),(x,y+1)):
                if neighbor not in traced:
                    continue
                second = traced[neighbor]
                if first[0] == second[0] and first[1] == second[1]:
                    continue
                change = degrees(first[3].angle(second[3]))
                jumps.append((change, [x, y], list(neighbor), first[0], first[1], second[0], second[1]))
        report[kind] = parameters | {
            'hit_by_object': counts,
            'sharpest_pixel_boundary_turns': sorted(jumps, reverse=True)[:25],
            'pointwise': {f'{x},{y}': [name, face, *[round(a*1000., 4) for a in pos], under]
                          for (x, y), (name, face, pos, _, under) in traced.items()},
        }
        selected = {f for _, _, _, first, a, second, b in jumps
                    for name, f in ((first, a), (second, b)) if name == head.name}
        report[kind]['body_face_coordinates_mm'] = {
            f: {i: [round(x*1000., 4) for x in body_pts[i]] for i in body_faces[f]} for f in selected
        }
finally:
    scene.render.resolution_x, scene.render.resolution_y = dimensions
    bpy.data.cameras.remove(camera)

with open(report_path, 'x') as output:
    json.dump({'inspected_regions': report}, output)
print('__ORCH_JSON__:' + json.dumps({
    'shape_keys': len(head.data.shape_keys.key_blocks), 'camera_regions': len(report),
    'pixels': {region: len(rows['pointwise']) for region, rows in report.items()},
}))
