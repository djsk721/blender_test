from mathutils.bvhtree import BVHTree


head = scene.objects['SM_BaseBody']
assert bc.evaluated_mesh_fingerprint(head) == expected_head
body_points, body_triangles, body_owners, _, body = measure_mesh(head)


def in_visible_chin(point):
    return 1.541 <= point.z <= 1.575 and point.y < -.047 and abs(point.x) < .056


chin_triangles = {}
for index, triangle in enumerate(body_triangles):
    a,b,c = (body_points[i] for i in triangle)
    if in_visible_chin((a+b+c)/3):
        chin_triangles[index] = (a,b,c)

sample_grid = ((0.,0.),(0.,.5),(0.,1.),(.5,0.),(.5,.5),(1.,0.),(1/3,1/3))
chin_samples = [(index,a+(b-a)*u+(c-a)*v)
                for index,(a,b,c) in chin_triangles.items() for u,v in sample_grid]
neck_limit_m = 1.48
garments = {}
for name in ('SM_Collar_Stand','SM_Collar_Lapel_L','SM_Collar_Lapel_R','SM_Top_WoolShirt'):
    obj = scene.objects[name]
    _, _, garment_owners, _, garment = measure_mesh(obj)
    intersection_pairs = body.overlap(garment)
    chin_pairs = sorted({(body_owners[h],garment_owners[g])
                         for h,g in intersection_pairs if h in chin_triangles})
    nearby_pairs = sorted({(body_owners[h],garment_owners[g]) for h,g in intersection_pairs
                           if any(body_points[i].z >= neck_limit_m for i in body_triangles[h])})
    measured = [(garment.find_nearest(position),index,position) for index,position in chin_samples]
    nearest, index, chin_point = min(measured, key=lambda row:row[0][3])
    on_garment, _, tri, distance = nearest
    garments[name] = {
        'sampled_clearance_mm':distance*1000.,
        'nearest_chin_point_world_mm':list(chin_point*1000.),
        'nearest_garment_point_world_mm':list(on_garment*1000.),
        'nearest_chin_face':body_owners[index],
        'nearest_garment_face':garment_owners[tri],
        'intersecting_visible_chin_face_pairs':chin_pairs,
        'intersecting_pairs_at_or_above_base_of_neck':len(nearby_pairs),
    }

with open(report_path,'x') as stream:
    json.dump({
        'garments':garments,'chin_triangle_count':len(chin_triangles),
        'chin_sample_count':len(chin_samples),
        'region':{'z_m':[1.541,1.575],'abs_x_max_m':.056,'y_max_m':-.047},
        'method':'BVH triangle overlap on evaluated meshes and sampled nearest garment distances on chin triangles.',
    },stream)
print('__ORCH_JSON__:'+json.dumps({'measured_garments':len(garments),'chin_triangle_count':len(chin_triangles)}))
