from hashlib import sha256
from pathlib import Path

from mathutils import Vector
from mathutils.bvhtree import BVHTree


head = scene.objects['SM_BaseBody']
_, _, _, _, head_tree = measure_mesh(head)
summary = {}
focus = {}
for side, sign in (('L', 1.), ('R', -1.)):
    name = 'SM_Ear_ConchaHelix_' + side
    mesh = scene.objects[name]
    assert bc.evaluated_mesh_fingerprint(mesh) == known_meshes[name]
    points, _, owners, faces, tree = measure_mesh(mesh)
    assert len(points) == 770 and len(faces) == 832
    attachment_faces = {owners[i] for i, _ in tree.overlap(head_tree)}
    locked = {i for face in attachment_faces for i in faces[face]}
    visible = {}
    stations = {}
    for i, pos in enumerate(points):
        ray = Vector((-sign, 0., 0.))
        source = Vector((sign*.14, pos.y, pos.z))
        hit, n, _, _ = tree.ray_cast(source, ray, .2)
        occ = head_tree.ray_cast(source, ray, .2)[0]
        if hit is not None and occ is not None and (hit-pos).length < .00015 and sign*(pos.x-occ.x) > .00015:
            visible[i] = {'position_mm': [round(v*1000, 5) for v in pos], 'normal': [round(v, 5) for v in n],
                          'clearance_to_head_mm': round(sign*(pos.x-occ.x)*1000, 5)}
    for y in range(16, 44, 2):
        for z in range(1628, 1673, 3):
            origin = Vector((sign*.14, y*.001, z*.001))
            ray = Vector((-sign, 0., 0.))
            hit, normal, triangle, _ = tree.ray_cast(origin, ray, .2)
            occ = head_tree.ray_cast(origin, ray, .2)[0]
            if hit is not None and occ is not None:
                stations[f'{y},{z}'] = [round(hit.x*sign*1000, 4), round(occ.x*sign*1000, 4),
                                          round(normal.x*sign, 4), owners[triangle]]
    summary[side] = {'object': name, 'immutable_root_vertices': sorted(locked), 'exterior_vertices': visible,
                     'sculptable_exterior_count': len(visible.keys()-locked), 'outward_mm_grid_at_y_z': stations}
    focus['ear_profile_' + side] = {'target': [sign*.074, .022, 1.651], 'offset': [sign*.23, -.015, .010], 'lens': 82.}
    focus['ear_oblique_' + side] = {'target': [sign*.074, .022, 1.651], 'offset': [sign*.21, -.109, .018], 'lens': 82.}
frame = {'min': [-.537, -.2685, 0.], 'max': [.537, .2685, 1.79],
         'center': [0., 0., .895], 'size': [1.074, .537, 1.79]}
renders = bt.render_standard_views(
    scene, render_dir, 'source', views=list(focus), res=(672, 624), samples=12,
    focus_boxes=focus, use_gpu=False, mode='clay', verify_framing=True, comparison_bounds=frame,
)['renders']
for image in renders:
    image['sha256'] = sha256(Path(image['path']).read_bytes()).hexdigest()
with open(report_path, 'x') as output:
    json.dump({'ears': summary, 'renders': renders}, output)
print('__ORCH_JSON__:' + json.dumps({'ear_count': len(summary), 'detail_views': len(renders),
                                     'sculptable': {side: data['sculptable_exterior_count'] for side, data in summary.items()}}))
