from collections import Counter
from itertools import product
from pathlib import Path
from statistics import median

trial=json.load(open(integrated_preview))['ckpt_134']['form']['trials'][1];op=trial['operations']
retained=op['retained_source_vertex_ids'];old_faces=op['retained_source_face_ids']
index={q:i for i,q in enumerate(retained)}
target=[p[i] for i in retained]+[Vector(v) for v in op['new_evaluated_world_points_m']]
patch=[tuple(x) for x in op['new_patch_faces']]
complete=[tuple(index[i] for i in faces[n]) for n in old_faces]+patch
tree=BVHTree.FromPolygons(target,complete)
focus=bc.face_focus_boxes(scene)
spec=focus['face_side']
goal,offset=Vector(spec['target']),Vector(spec['offset'])
scene.render.resolution_x=480;scene.render.resolution_y=600;scene.render.resolution_percentage=100
data=bpy.data.cameras.new('Native_Ear_Seat_Dimple_Diagnostic')
data.lens=spec['lens']
cam=bpy.data.objects.new(data.name,data)
scene.collection.objects.link(cam)
cam.location=goal+offset
cam.rotation_euler=(-offset).to_track_quat('-Z','Y').to_euler()
bpy.context.view_layer.update()
frame=data.view_frame(scene=scene)
x0,x1=min(a.x for a in frame),max(a.x for a in frame)
y0,y1=min(a.y for a in frame),max(a.y for a in frame)
rot=cam.matrix_world.to_3x3()
start=cam.matrix_world.translation
details={}
for x,y in product(range(242,268),range(222,256)):
    d=(rot@Vector((x0+(x+.5)*(x1-x0)/480,y0+(y+.5)*(y1-y0)/600,frame[0].z))).normalized()
    v,n,k,dep=tree.ray_cast(start,d,1.4)
    if v is None:continue
    q,qn,l,old=origin.ray_cast(start,d,1.4)
    side='patch' if k>=len(old_faces) else 'source_head'
    details[str(x)+','+str(y)]={'hit_world_mm':list(v*1000),'unit_normal':list(n),'head_owner':side,
        'candidate_face':k,'source_face_if_retained':old_faces[k] if side=='source_head' else None,
        'old_hit_face':tri_ids[l] if l is not None else None,'source_head_depth_change_mm':(dep-old)*1000 if old is not None else None}
center=[r for q,r in details.items() if 249<int(q.split(',')[0])<258 and 238<int(q.split(',')[1])<249]
summary={'cropped_pixels':len(details),'candidate_near_artifact_ownership':dict(Counter(r['head_owner'] for r in center)),
         'candidate_near_artifact_world_centroid_mm':[median(r['hit_world_mm'][i] for r in center) for i in range(3)]}
with open(report_path,'x') as f:json.dump({**summary,'side_camera_grid':details},f,separators=(',',':'))
bpy.data.objects.remove(cam,do_unlink=True)
bpy.data.cameras.remove(data)
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'classified_pixels':len(details)}))
