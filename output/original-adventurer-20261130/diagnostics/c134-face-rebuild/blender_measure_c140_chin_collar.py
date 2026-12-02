from math import atan2, degrees

from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def profile_depths(tree):
    tables = {}
    for x in (-20,-14,-8,-4,0,4,8,14,20):
        points = {}
        for z in range(1551,1595):
            p, normal, _, _ = tree.ray_cast(Vector((x*.001,-.23,z*.001)), Vector((0.,1.,0.)), .26)
            if p is not None:
                points[z] = {'y_mm':round(p.y*1000.,5),'normal_z':round(normal.z,5)}
        tables[x] = points
    return tables


def projected_clearance(chin, garment, scene, focus):
    data = bpy.data.cameras.new('Temporary portrait clearance camera data')
    camera = bpy.data.objects.new('Temporary portrait clearance camera',data)
    scene.collection.objects.link(camera)
    saved = (scene.render.resolution_x,scene.render.resolution_y,scene.render.resolution_percentage)
    scene.render.resolution_x,scene.render.resolution_y,scene.render.resolution_percentage = 480,600,100
    records = {}
    try:
        for view, spec in focus.items():
            target = Vector(spec['target'])
            camera.location = target + Vector(spec['offset'])
            camera.rotation_euler = (target-camera.location).to_track_quat('-Z','Y').to_euler()
            data.lens = spec['lens']
            bpy.context.view_layer.update()

            def project(points):
                table = {}
                for p in points:
                    q = world_to_camera_view(scene,camera,p)
                    if q.z > 0.:
                        table.setdefault(round(q.x*480./6.),[]).append((q.y*600.,p))
                return table

            jaw, collar = project(chin), project(garment)
            delineation = {}
            for i in sorted(jaw.keys() & collar.keys()):
                j_y,j = min(jaw[i],key=lambda row:row[0])
                c_y,c = max(collar[i],key=lambda row:row[0])
                delineation[i*6] = {
                    'vertical_gap_px':round(j_y-c_y,4),
                    'chin_mm':[round(v*1000.,4) for v in j],
                    'collar_mm':[round(v*1000.,4) for v in c],
                }
            records[view] = delineation
    finally:
        scene.render.resolution_x,scene.render.resolution_y,scene.render.resolution_percentage = saved
        bpy.data.objects.remove(camera,do_unlink=True)
        bpy.data.cameras.remove(data)
    return records


body = scene.objects['SM_BaseBody']
assert bc.evaluated_mesh_fingerprint(body) == expected_head
points, triangles, owners, _, surface = measure_mesh(body)
chin_faces = {index for index, tri in enumerate(triangles)
              if (center := sum((points[i] for i in tri),Vector())/3.).y < -.047
              and 1.541 <= center.z <= 1.575 and abs(center.x)<.056}
chin = []
for index in chin_faces:
    a,b,c = (points[i] for i in triangles[index])
    chin.extend((a,b,c,(a+b)*.5,(b+c)*.5,(a+c)*.5,(a+b+c)/3.))
sections = {}
collar = []
for name in ('SM_Collar_Stand','SM_Collar_Lapel_L','SM_Collar_Lapel_R','SM_Top_WoolShirt'):
    gp, _, go, _, garment = measure_mesh(scene.objects[name])
    front_edge = {i: p for i,p in enumerate(gp) if p.y < -.027 and abs(p.x)<.086 and p.z>1.493}
    if name.startswith('SM_Collar_'):
        collar.extend(front_edge.values())
    nearest, chin_point = min(((garment.find_nearest(q),q) for q in chin),key=lambda row:row[0][3])
    hits = sorted({(owners[h],go[g]) for h,g in surface.overlap(garment) if h in chin_faces})
    arc = {}
    for i,p in front_edge.items():
        segment = round(degrees(atan2(p.x,-p.y))/6.)*6
        arc.setdefault(segment,[]).append((p.z,i))
    sections[name] = {
        'nearest_chin_distance_mm':nearest[3]*1000.,
        'nearest_chin_and_garment_mm':[list(chin_point*1000.),list(nearest[0]*1000.)],
        'visible_chin_triangle_contacts':hits,
        'front_upper_edge_by_azimuth_degrees': {
            k:{'id':i,'point_mm':[round(v*1000.,5) for v in gp[i]]} for k,rows in arc.items() for _,i in (max(rows),)
        },
    }
profiles = profile_depths(surface)
screen = projected_clearance(chin,collar,scene,bc.face_focus_boxes(scene))
outcome = {'muzzle_projection':profiles,'garments':sections,'camera_sections':screen,
           'camera_method':'Current fixed portrait camera projection of visible-region chin samples and the front collar region.'}
with open(report_path,'x') as stream:
    json.dump(outcome,stream,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'profile_samples':sum(map(len,profiles.values())),
                                    'measured_garments':len(sections),'camera_sections':len(screen)}))
