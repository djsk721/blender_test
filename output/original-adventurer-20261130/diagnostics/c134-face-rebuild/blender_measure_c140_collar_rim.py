from collections import Counter, defaultdict
from math import atan2, degrees
from statistics import mean

from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def open_boundaries(mesh):
    usage = Counter()
    for face in mesh.polygons:
        cycle = tuple(face.vertices)
        for a,b in zip(cycle, cycle[1:]+cycle[:1], strict=True):
            usage[tuple(sorted((a,b)))] += 1
    links = defaultdict(set)
    for (a,b), n in usage.items():
        if n == 1:
            links[a].add(b)
            links[b].add(a)
    assert all(len(neighbors) == 2 for neighbors in links.values())
    loops = []
    unseen = set(links)
    while unseen:
        first = min(unseen)
        row = [first]
        at = min(links[first])
        while at != first:
            row.append(at)
            previous = row[-2]
            at, = links[at] - {previous}
        unseen.difference_update(row)
        loops.append(row)
    return loops


def project_rim(points, ids, scene, focus):
    lens = bpy.data.cameras.new('Temporary collar rim measurement lens')
    camera = bpy.data.objects.new('Temporary collar rim measurement camera',lens)
    scene.collection.objects.link(camera)
    mobile_modes = scene.render.resolution_x,scene.render.resolution_y,scene.render.resolution_percentage
    scene.render.resolution_x,scene.render.resolution_y,scene.render.resolution_percentage = 480,600,100
    result = {}
    try:
        for name,spec in focus.items():
            center = Vector(spec['target'])
            camera.location = center+Vector(spec['offset'])
            camera.rotation_euler = (center-camera.location).to_track_quat('-Z','Y').to_euler()
            lens.lens = spec['lens']
            bpy.context.view_layer.update()
            coords = {i:world_to_camera_view(scene,camera,points[i]) for i in ids}
            result[name] = {i:[round(q.x*480.,5),round(q.y*600.,5),round(q.z,6)] for i,q in coords.items()}
    finally:
        scene.render.resolution_x,scene.render.resolution_y,scene.render.resolution_percentage = mobile_modes
        bpy.data.objects.remove(camera,do_unlink=True)
        bpy.data.cameras.remove(lens)
    return result


head = scene.objects['SM_BaseBody']
stand = scene.objects['SM_Collar_Stand']
assert bc.evaluated_mesh_fingerprint(head) == expected_head
assert bc.evaluated_mesh_fingerprint(stand) == expected_stand
basis = stand.data.shape_keys.reference_key
prior = stand.data.shape_keys.key_blocks['Tarin Vey open the front collar at the jaw']
assert prior.relative_key == basis and prior.value == 1. and not prior.mute
original = [stand.matrix_world @ v.co for v in basis.data]
study = [stand.matrix_world @ v.co for v in prior.data]
lower,upper = sorted(open_boundaries(stand.data),key=lambda row:mean(study[i].z for i in row))
assert len(lower)==len(upper)==32
center = [mean(original[i][k] for i in upper) for k in (0,1,2)]
angles = {i:degrees(atan2(original[i].x-center[0],center[1]-original[i].y)) for i in upper}
focus = bc.face_focus_boxes(scene)
source_views = project_rim(original,upper,scene,focus)
study_views = project_rim(study,upper,scene,focus)
original_graph = measure_mesh(stand)
data = {
    'native_controls':{i:{'source_mm':list(a*1000.),'study_mm':list(b*1000.)}
                       for i,(a,b) in enumerate(zip(original,study,strict=True))},
    'base_and_top_rim':{'lower':lower,'upper':upper},
    'top_rim_angle_degrees':angles,
    'true_center_mm':[q*1000. for q in center],
    'fixed_portrait_camera_xy_px':{'source':source_views,'study':study_views},
    'evaluated_counts':[len(original_graph[0]),len(original_graph[3])],
}
with open(report_path,'x') as stream:
    json.dump(data,stream,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'native_vertices':len(study),'top_rim_edges':len(upper),
                                    'camera_sections':len(study_views)}))
