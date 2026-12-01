from collections import Counter, defaultdict
from pathlib import Path
from mathutils import Vector

focus=json.load(open(closeup_study))['ckpt_149']['form']['camera_specification']['eyes_front_detail']
center=Vector(focus['target'])
offset=Vector(focus['offset'])
data=bpy.data.cameras.new('TMP_Tarin_Facial_Crease_Attribution')
camera=bpy.data.objects.new('TMP_Tarin_Facial_Crease_Attribution',data)
scene.collection.objects.link(camera)
camera.location=center+offset
camera.rotation_euler=(-offset).to_track_quat('-Z','Y').to_euler()
data.type='PERSP'
data.lens=float(focus['lens'])
w,h=768,672
scene.render.resolution_x=w
scene.render.resolution_y=h
scene.render.resolution_percentage=100
bpy.context.view_layer.update()
frame=data.view_frame(scene=scene)
xmin,xmax=min(v.x for v in frame),max(v.x for v in frame)
ymin,ymax=min(v.y for v in frame),max(v.y for v in frame)
rot=camera.matrix_world.to_3x3()
eye_start=camera.matrix_world.translation
ear_snapshot=json.load(open(ear_study))['ckpt_134']['form']['mesh']
orbit_layout=json.load(open(orbit_study))['mesh']
kept_face_map=ear_snapshot['retained_source_polygon_ids']
orbit_end=len(orbit_layout['retained_source_polygon_ids'])
ring_face_start=len(kept_face_map)
regions={'left_cheek_mark':(644,418),'right_cheek_mark':(312,399),
         'left_brow_edge_mark':(520,243),'right_temple_mark':(81,302)}
rows={}
try:
    for label,(cx,cy) in regions.items():
        px=[]
        for y in range(cy-8,cy+9):
            for x in range(cx-8,cx+9):
                origin_dir=Vector((xmin+(x+.5)*(xmax-xmin)/w,ymin+(h-y-.5)*(ymax-ymin)/h,frame[0].z))
                hit,normal,triangle,distance=origin.ray_cast(eye_start,(rot@origin_dir).normalized(),1.2)
                if hit is None:continue
                face=tri_ids[triangle]
                px.append((face,list(hit*1000),list(normal),x,y))
        census=Counter(row[0] for row in px)
        evidence={}
        for face,count in census.most_common():
            corners=faces[face]
            snapshot=next(r for r in px if r[0]==face)
            if face>=ring_face_start:source='integrated_ear_region'
            elif kept_face_map[face]>=orbit_end:source='welded_orbital_region'
            else:source='retained_original_skin'
            evidence[face]={'count':count,'source':source,'native_vertices':corners,
                            'native_world_points_mm':[list(p[i]*1000) for i in corners],
                            'ray_hit_world_mm':snapshot[1],'world_normal':snapshot[2]}
        rows[label]={'top_origin_center_px':[cx,cy],'body_ray_hits':len(px),'surfaces':evidence}
finally:
    bpy.data.objects.remove(camera,do_unlink=True)
    bpy.data.cameras.remove(data)
with open(report_path,'x') as f:json.dump(rows,f,indent=2)
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'regions':len(rows)}))
