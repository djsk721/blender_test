from hashlib import sha256
from pathlib import Path
from mathutils import Vector
from mathutils.bvhtree import BVHTree


MOUTH_DETAIL_CAMERAS = {
    'muzzle_frontal': {'target': [0., -.073, 1.581], 'offset': [0., -.270, .015], 'lens': 83.},
    'muzzle_oblique': {'target': [0., -.070, 1.581], 'offset': [.159, -.220, .018], 'lens': 83.},
    'muzzle_profile': {'target': [0., -.070, 1.581], 'offset': [.265, -.019, .012], 'lens': 83.},
}


def sample_lip_depths(tree):
    x_values = list(range(-28, 29, 2))
    z_values = [1569. + .5 * i for i in range(60)]
    forward = Vector((0., 1., 0.))
    return {
        'x_mm': x_values,
        'z_mm': z_values,
        'y_mm_by_x': [
            [None if (p := tree.ray_cast(Vector((x * .001, -.22, z * .001)), forward, .25)[0]) is None
             else round(p.y * 1000., 4) for z in z_values]
            for x in x_values
        ],
    }


body = scene.objects['SM_BaseBody']
assert bc.evaluated_mesh_fingerprint(body) == expected_head
points, _, _, polygons, surface = measure_mesh(body)
assert len(points) == len(body.data.vertices) == 13099
lip_key = body.data.shape_keys.key_blocks['Tarin Vey neutral lip contact']
guard = {i: list(points[i] * 1000.) for i, vertex in enumerate(lip_key.data)
         if (vertex.co - lip_key.relative_key.data[i].co).length > 3e-7}
assert len(guard) == 15
oral_surface = {
    i: list(p * 1000.) for i, p in enumerate(points)
    if abs(p.x) <= .029 and 1.570 < p.z < 1.596 and -.101 < p.y < -.043
}
profiles = sample_lip_depths(surface)
frame = {'min': [-.537, -.2685, 0.], 'max': [.537, .2685, 1.79],
         'center': [0., 0., .895], 'size': [1.074, .537, 1.79]}
renders = bt.render_standard_views(
    scene, output_renders, 'source', views=list(MOUTH_DETAIL_CAMERAS), res=(672, 624), samples=12,
    focus_boxes=MOUTH_DETAIL_CAMERAS, use_gpu=False, mode='clay', verify_framing=True, comparison_bounds=frame,
)['renders']
for render in renders:
    render['sha256'] = sha256(Path(render['path']).read_bytes()).hexdigest()
with open(report_path, 'x') as output:
    json.dump({'profiles': profiles, 'lip_contact_reference_vertices_mm': guard, 'surrounding_vertices_mm': oral_surface,
               'renders': renders}, output)
print('__ORCH_JSON__:' + json.dumps({
    'profile_samples': sum(v is not None for row in profiles['y_mm_by_x'] for v in row),
    'guard_vertices': len(guard), 'details': len(renders),
}))
