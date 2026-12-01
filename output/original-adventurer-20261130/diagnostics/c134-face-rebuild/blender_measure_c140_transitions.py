from math import degrees
from mathutils import Vector
from mathutils.bvhtree import BVHTree


head = scene.objects['SM_BaseBody']
assert bc.evaluated_mesh_fingerprint(head) == expected['body_evaluated_geometry']
points, _, owners, faces, surface = measure_mesh(head)
assert len(points) == 13099
sections = {}
assert all(sum(row[0] is None for row in rows) <= 2 for rows in rails.values())
for side, rows in rails.items():
    eye = scene.objects['SM_Eye_Seated_'+side]
    assert bc.evaluated_mesh_fingerprint(eye) == expected['other_meshes'][eye.name]
    tags = {i:(column,rail) for column,row in enumerate(rows) for rail,i in enumerate(row) if i is not None}
    columns = []
    for column in range(0,len(rows),4):
        ids = rows[column]
        rim = points[ids[7]]
        outward = points[ids[2]] - rim
        outward.y = 0
        outward.normalize()
        distances = {
            rail: round((points[index]-rim).dot(outward)*1000., 5)
            for rail,index in enumerate(ids[:8]) if index is not None
        }
        outside = distances.get(0, max(distances.values())+1.)
        extent = int(2*(outside+12.))
        positions = []
        for tick in range(1,extent+1):
            distance = tick*.0005
            axis = rim+distance*outward
            hit, normal, tri, _ = surface.ray_cast(Vector((axis.x,-.23,axis.z)),Vector((0.,1.,0.)), .29)
            if hit is None:
                continue
            face = owners[tri]
            positions.append({
                'distance_mm':tick*.5,'y_mm':round(hit.y*1000.,5),
                'normal':list(normal),'face':face,'vertex_ids':list(faces[face]),
                'normal_turn_degrees':degrees(previous.angle(normal)) if positions else None,
                'native_rails':{i:tags[i] for i in faces[face] if i in tags},
            })
            previous = normal
        assert len(positions) >= 35
        columns.append({
            'column':column, 'anchor_world_mm':list(rim*1000.), 'outward_xz':list(outward),
            'rail_projected_distances_mm':distances,'outer_boundary_projected_mm':outside,
            'rail_points_world_mm':{i:list(points[i]*1000.) for i in ids[:8] if i is not None},
            'registered_native_ids':ids[:8], 'profile':positions,
        })
    sections[side] = columns
count = sum(len(col['profile']) for cols in sections.values() for col in cols)
outside = sum(row['distance_mm'] > col['outer_boundary_projected_mm']
              for cols in sections.values() for col in cols for row in col['profile'])
malar = {}
if broad_cheek:
    ray = Vector((0.,1.,0.))
    for side,sign in (('L',1),('R',-1)):
        stations = []
        for z in range(1576,1665,4):
            for x in range(12,65,4):
                origin = Vector((sign*x*.001,-.24,z*.001))
                point,normal,index,_ = surface.ray_cast(origin,ray,.29)
                if point is None or point.y >= -.021:
                    continue
                face = owners[index]
                stations.append({'world_mm':[round(v*1000.,5) for v in point],
                                 'normal':list(normal),'face':face,'vertex_ids':list(faces[face])})
        malar[side] = stations
with open(report_path,'x') as stream:
    data = {'sections':sections,'sample_step_mm':.5}
    if broad_cheek:
        data['malar_grid'] = malar
    json.dump(data,stream)
summary = {'shape_keys':len(head.data.shape_keys.key_blocks),
           'sections':sum(len(cols) for cols in sections.values()),
           'signed_surface_samples':count,'outside_boundary_samples':outside}
if broad_cheek:
    summary['malar_surface_samples'] = sum(len(stations) for stations in malar.values())
print('__ORCH_JSON__:'+json.dumps(summary))
