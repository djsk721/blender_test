from hashlib import sha256
from pathlib import Path

from mathutils import Vector
from mathutils.bvhtree import BVHTree


nasal_focus = {
    'nose_front': {'target': [0., -.072, 1.641], 'offset': [0., -.315, .004], 'lens': 96.},
    'nose_profile': {'target': [0., -.072, 1.641], 'offset': [.315, 0., .004], 'lens': 96.},
    'nose_left_quarter': {'target': [0., -.072, 1.641], 'offset': [.222, -.226, .004], 'lens': 96.},
    'nose_right_quarter': {'target': [0., -.072, 1.641], 'offset': [-.222, -.226, .004], 'lens': 96.},
}


def nasal_sections(tree, owners):
    front = Vector((0., 1., 0.))
    result = {}
    for z in range(1614, 1671):
        row = {}
        for x in range(-28, 29, 2):
            hit, normal, triangle, _ = tree.ray_cast(Vector((x*.001, -.23, z*.001)), front, .24)
            if hit is not None:
                row[x] = {'y_mm': round(hit.y*1000., 5),
                          'normal': [round(n, 5) for n in normal], 'face': owners[triangle]}
        result[z] = row
    return result


body = scene.objects['SM_BaseBody']
assert bc.evaluated_mesh_fingerprint(body) == expected_head
points, _, owners, faces, tree = measure_mesh(body)
sections = nasal_sections(tree, owners)
frame = {'min': [-.537,-.2685,0.], 'max': [.537,.2685,1.79],
         'center': [0.,0.,.895], 'size': [1.074,.537,1.79]}
renders = bt.render_standard_views(
    scene, output_renders, 'source', views=list(nasal_focus), res=(672,624), samples=12,
    focus_boxes=nasal_focus, use_gpu=True, mode='clay', verify_framing=True, comparison_bounds=frame,
)['renders']
for row in renders:
    row['sha256'] = sha256(Path(row['path']).read_bytes()).hexdigest()
nearby = {i: [round(q*1000., 4) for q in p] for i, p in enumerate(points)
          if abs(p.x) < .029 and p.y < -.048 and 1.617 < p.z < 1.669}
with open(report_path, 'x') as output:
    json.dump({'front_sections': sections, 'nasal_and_malar_vertices_world_mm': nearby,
               'renders': renders}, output)
print('__ORCH_JSON__:' + json.dumps({'frontal_rays': sum(map(len, sections.values())),
                                     'vertices_in_face_locus': len(nearby), 'details': len(renders)}))
