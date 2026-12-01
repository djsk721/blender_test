from hashlib import sha256
from pathlib import Path

from mathutils import Vector
from mathutils.bvhtree import BVHTree


head = scene.objects['SM_BaseBody']
assert bc.evaluated_mesh_fingerprint(head) == expected_head
skin, _, owners, faces, tree = measure_mesh(head)

def reading(point, direction, axis):
    hit, normal, triangle, _ = tree.ray_cast(point, direction, .30)
    if hit is None:
        return None
    return {'mm': round(hit[axis]*1000., 3), 'normal': [round(a, 5) for a in normal],
            'face': owners[triangle]}

front, lateral = {}, {}
for z in (1549,1554,1559,1564,1569,1574,1578,1581,1584,1587,1590,1593,1597,1602,1607,
          1612,1617,1622,1627,1632,1637,1642,1647,1652,1657,1662):
    front[z] = {}
    for x in (-55,-48,-42,-36,-30,-24,-18,-12,-8,-4,0,4,8,12,18,24,30,36,42,48,55):
        q = reading(Vector((x*.001, -.245, z*.001)), Vector((0., 1., 0.)), 1)
        if q:
            front[z][x] = q
for side, sign in (('L', 1.),('R', -1.)):
    lateral[side] = {}
    heights = tuple(range(1538, 1651, 4)) if temple_source else (1549,1560,1571,1582,1593,1604,1615,1626,1637,1648)
    depths = tuple(range(-72, 29, 4)) if temple_source else (-68,-60,-52,-44,-36,-28,-20,-12)
    for z in heights:
        lateral[side][z] = {}
        for y in depths:
            q = reading(Vector((sign*.15, y*.001, z*.001)), Vector((-sign, 0., 0.)), 0)
            if q:
                lateral[side][z][y] = q

locks = {}
for name in ('Tarin Vey neutral lip contact', 'Tarin Vey rounded eyelid wrap', 'Tarin Vey shaped midface and seated canthi'):
    key = head.data.shape_keys.key_blocks[name]
    locks[name] = [i for i, vertex in enumerate(key.data) if (vertex.co-key.relative_key.data[i].co).length > 3e-7]

views = {
    'muzzle_frontal': {'target': [0.,-.070,1.593], 'offset': [0.,-.330,.012], 'lens': 75.},
    'muzzle_oblique': {'target': [0.,-.064,1.593], 'offset': [.186,-.270,.015], 'lens': 75.},
    'muzzle_profile': {'target': [0.,-.068,1.603], 'offset': [.327,-.025,.012], 'lens': 75.},
}
frame = {'min': [-.537,-.2685,0.], 'max': [.537,.2685,1.79],
         'center': [0.,0.,.895], 'size': [1.074,.537,1.79]}
renders = bt.render_standard_views(
    scene, output_renders, 'source', views=list(views), res=(672,624), samples=12,
    focus_boxes=views, use_gpu=False, mode='clay', verify_framing=True, comparison_bounds=frame,
)['renders']
for row in renders:
    row['sha256'] = sha256(Path(row['path']).read_bytes()).hexdigest()
with open(report_path,'x') as output:
    json.dump({'front_y_by_z_and_x_mm': front, 'lateral_x_by_y_and_z_mm': lateral,
               'previous_shape_key_vertices': locks, 'renders': renders}, output)
print('__ORCH_JSON__:' + json.dumps({'recovered_face_rays': sum(len(row) for row in front.values()),
                                     'details': len(renders)}))
