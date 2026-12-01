from array import array
from statistics import median
from pathlib import Path

cam_data=bpy.data.cameras.new('TMP_Tarin_MouthCornerRayCamera')
cam=bpy.data.objects.new('TMP_Tarin_MouthCornerRayCamera',cam_data)
scene.collection.objects.link(cam)
t=Vector((0.,-.076,1.584))
offset=Vector((.142,-.279,.012))
cam.location=t+offset
cam.rotation_euler=(-offset).to_track_quat('-Z','Y').to_euler()
cam_data.lens=79.
img=bpy.data.images.load(rendered_study,check_existing=False)
w,h=img.size
pixels=array('f',[0.]*(w*h*4))
img.pixels.foreach_get(pixels)
scene.render.resolution_x=w
scene.render.resolution_y=h
scene.render.resolution_percentage=100
bpy.context.view_layer.update()
view=cam_data.view_frame(scene=scene)
lo_x,hi_x=min(v.x for v in view),max(v.x for v in view)
lo_y,hi_y=min(v.y for v in view),max(v.y for v in view)
orientation=cam.matrix_world.to_3x3()
pos=cam.matrix_world.translation
data={}
try:
    for name,px,py in (('viewer_left_corner',318,339),('viewer_right_corner',527,348),('center_closure',430,343)):
        entries=[]
        for x in range(px-11,px+12):
            for y in range(py-10,py+11):
                j=4*((h-y-1)*w+x)
                r,g,b,a=pixels[j:j+4]
                start=Vector((lo_x+(x+.5)*(hi_x-lo_x)/w,lo_y+(h-y-.5)*(hi_y-lo_y)/h,view[0].z))
                direction=(orientation@start).normalized()
                focus,normal,idx,depth=origin.ray_cast(pos,direction,.7)
                if focus is not None:
                    entries.append({'x_y_top_origin':[x,y],'luminance':.2126*r+.7152*g+.0722*b,
                            'depth_mm':depth*1000.,'face_id':tri_ids[idx],'triangle_native_vertices':tri[idx],
                            'world_mm':list(focus*1000),'normal_dot_perspective':-normal.dot(direction)})
        assert len(entries)>200
        dark=sorted(entries,key=lambda q:q['luminance'])[:30]
        bright=sorted(entries,key=lambda q:-q['luminance'])[:45]
        data[name]={'measured_body_hits':len(entries),'median_depth_mm':median(q['depth_mm'] for q in entries),
                    'darkest_depth_mm':median(q['depth_mm'] for q in dark),
                    'brightest_depth_mm':median(q['depth_mm'] for q in bright),
                    'darkest_skins':dark}
    with open(report_path,'x') as f:json.dump({'actual_source_blender_render':rendered_study,'regions':data},f,indent=2)
finally:
    bpy.data.objects.remove(cam,do_unlink=True)
    bpy.data.cameras.remove(cam_data)
    bpy.data.images.remove(img)
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'regions':len(data)}))
