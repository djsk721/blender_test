from array import array
from statistics import median
from bpy_extras.object_utils import world_to_camera_view

report=json.load(open(prototype_report))['ckpt_132']['form']['trials']
row=next(r for r in report if r['config']['name']==candidate_name)
D=row['transfer']
old_ids=D['retained_source_vertex_ids'];retained=D['retained_source_polygon_ids']
map_old={i:j for j,i in enumerate(old_ids)}
vertices=[p[i] for i in old_ids]+[Vector(q) for q in D['added_world_vertices_m']]
polys=[tuple(map_old[i] for i in faces[k]) for k in retained]+[tuple(f) for f in D['added_mesh_faces']]
mesh=bpy.data.meshes.new('TMP_OrbitalReviewTrace')
mesh.from_pydata(vertices,[],polys)
mesh.calc_loop_triangles()
P=BVHTree.FromPolygons(vertices,[tuple(t.vertices) for t in mesh.loop_triangles],all_triangles=True)
face_indices=[t.polygon_index for t in mesh.loop_triangles]
T={o.name:mesh_eval(o)[-1] for o in scene.objects if o.type=='MESH' and not o.hide_render and o.name!='SM_BaseBody' and o.name.startswith(('SM_Eye','SM_Brow','SM_Hair','SM_Ear'))}
T['skin']=P
stages=scene.render.resolution_x,scene.render.resolution_y,scene.render.resolution_percentage
camera_data=bpy.data.cameras.new('TMP_OrbitalJunctionEvidence')
camera=bpy.data.objects.new('TMP_OrbitalJunctionEvidence',camera_data)
scene.collection.objects.link(camera)
focus=bc.face_focus_boxes(scene)
all_reports={}
try:
    for record in row['clay']:
        view=record['view']; target=Vector(focus[view]['target']); offset=Vector(focus[view]['offset'])
        camera.location=target+offset
        camera.rotation_euler=(-offset).to_track_quat('-Z','Y').to_euler()
        camera_data.lens=float(focus[view]['lens'])
        src=bpy.data.images.load(record['path'],check_existing=False)
        w,h=src.size[:]
        pixels=array('f',[0])*(w*h*4);src.pixels.foreach_get(pixels)
        scene.render.resolution_x=w;scene.render.resolution_y=h;scene.render.resolution_percentage=100
        bpy.context.view_layer.update()
        frame=camera_data.view_frame(scene=scene)
        x0,x1=min(q.x for q in frame),max(q.x for q in frame)
        y0,y1=min(q.y for q in frame),max(q.y for q in frame)
        zf=frame[0].z
        cam=camera.matrix_world.translation
        R=camera.matrix_world.to_3x3()
        def pixel(x,y):
            j=4*(y*w+x)
            return .2126*pixels[j]+.7152*pixels[j+1]+.0722*pixels[j+2]
        out={}
        for side in (1,-1):
            region=[world_to_camera_view(scene,camera,Vector((side*x,-.058,z))) for x in (.011,.059) for z in (1.637,1.675)]
            xx=[max(8,int(min(v.x for v in region)*w)-7),min(w-9,int(max(v.x for v in region)*w)+7)]
            yy=[max(8,int(min(v.y for v in region)*h)-7),min(h-9,int(max(v.y for v in region)*h)+7)]
            peaks=[]
            for x in range(xx[0],xx[1]+1):
                for y in range(yy[0],yy[1]+1):
                    now=pixel(x,y)
                    bg=median(pixel(x+i,y+j) for i,j in ((-4,0),(4,0),(0,4),(0,-4),(-3,-3),(-3,3),(3,-3),(3,3)))
                    score=bg-now
                    if score<.10 or now>.67:continue
                    ray=(R@Vector((x0+(x+.5)*(x1-x0)/w,y0+(y+.5)*(y1-y0)/h,zf))).normalized()
                    seen=[]
                    for name,tree in T.items():
                        v,n,j,d=tree.ray_cast(cam,ray,1.40)
                        if v is not None:seen.append((d,name,v,n,j))
                    if not seen:continue
                    depth,name,v,n,i=min(seen,key=lambda d:d[0])
                    if name!='skin':continue
                    before,bn,bi,bd=origin.ray_cast(cam,ray,1.40)
                    face=face_indices[i]
                    polygon=polys[face]
                    k=next((a-len(old_ids) for a in polygon if a>=len(old_ids)),None)
                    zone='retained' if k is None else ('inner_return' if k%row['parts']['L']['rings']>=8 else 'new_front')
                    rings=[(a-len(old_ids))%row['parts']['L']['rings'] for a in polygon if a>=len(old_ids)]
                    impact=abs(n.dot(ray))
                    part={'point_mm':list(v*1000),'screen_lower_left':[x,y],'surface_zone':zone,'patch_rings':rings,'face_index':face,
                        'current_luminance':now,'contrast':score,'normal_incidence':impact,'source_incidence':abs(bn.dot(ray)) if bn is not None else None,
                        'surface_shift_mm':(bd-depth)*1000 if bd is not None else None,'mesh_points_mm':[list(vertices[a]*1000) for a in polygon]}
                    peaks.append(part)
            peaks.sort(key=lambda r:r['contrast'],reverse=True)
            kept=[]
            for v in peaks:
                x,y=v['screen_lower_left']
                if all((x-r['screen_lower_left'][0])**2+(y-r['screen_lower_left'][1])**2>13 for r in kept):kept.append(v)
                if len(kept)>=22:break
            out[str(side)]=kept
        all_reports[view]=out
        bpy.data.images.remove(src)
finally:
    bpy.data.objects.remove(camera,do_unlink=True)
    bpy.data.cameras.remove(camera_data)
    bpy.data.meshes.remove(mesh)
    scene.render.resolution_x,scene.render.resolution_y,scene.render.resolution_percentage=stages
with open(report_path,'x') as f:json.dump({'native_body_modifiers':[(q.name,q.type,q.show_viewport,q.show_render) for q in body.modifiers],
       'body_surface_attributes':[(x.name,x.domain,x.data_type) for x in body.data.attributes],
       'has_custom_normals':body.data.has_custom_normals,'candidate_name':candidate_name,'views':all_reports},f,indent=2)
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'views':len(all_reports)}))
