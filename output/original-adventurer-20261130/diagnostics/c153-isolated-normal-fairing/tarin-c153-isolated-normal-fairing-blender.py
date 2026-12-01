from math import exp, hypot, acos, pi

source=json.load(open(attribution))['ckpt_149']['form']
regions={}
for label,section in source.items():
    examples=sorted(section['surfaces'].values(),key=lambda v:-v['count'])[:3]
    total=sum(v['count'] for v in examples)
    center=sum((Vector(v['ray_hit_world_mm'])*v['count']/total for v in examples),Vector())*.001
    regions[label]=center
mesh=body.data
assert hasattr(mesh,'normals_split_custom_set')
graph=bpy.context.evaluated_depsgraph_get()
obj=body.evaluated_get(graph)
evaluated=obj.to_mesh()
try:
    assert len(mesh.loops)==len(evaluated.loops)
    current=[v.vector.copy() for v in evaluated.corner_normals]
finally:
    obj.to_mesh_clear()

normal_to_world=body.matrix_world.to_3x3().inverted().transposed()
normal_to_local=normal_to_world.inverted()
support={}
for label,center in regions.items():
    nearby=[]
    for i,j,k in tri:
        a,b,c=p[i],p[j],p[k]
        face_center=(a+b+c)/3
        w=hypot(face_center.x-center.x,face_center.z-center.z)
        if not .0054<w<.013 or abs(face_center.y-center.y)>.013:continue
        n=(b-a).cross(c-a)
        if n.length>1e-11 and n.y<0:
            nearby.append(n*exp(-.5*(w/.009)**2))
    assert len(nearby)>3
    n=sum(nearby,Vector()).normalized()
    support[label]=(center,(normal_to_local@n).normalized(),len(nearby))
local={}
for loop in mesh.loops:
    q=p[loop.vertex_index]
    candidates=[(label,hypot(q.x-v.x,q.z-v.z),n) for label,(v,n,_) in support.items() if abs(q.y-v.y)<.011]
    if not candidates:continue
    label,r,n=min(candidates,key=lambda a:a[1])
    if r>=.00625:continue
    amount=max(0.,min(1.,(.00625-r)/.005))
    local[loop.index]=(n,amount*amount*(3.-2.*amount))
assert 16<len(local)<1500
focus={
    'eyes_front_detail': {'target':[0,-.054,1.655], 'offset':[0,-.29,.008], 'lens':78.},
    'eyes_left_front_detail': {'target':[0,-.054,1.655], 'offset':[.145,-.265,.012], 'lens':78.},
    'eyes_right_front_detail': {'target':[0,-.054,1.655], 'offset':[-.145,-.265,.012], 'lens':78.},
}
frame={'min':[-.537,-.2685,0],'max':[.537,.2685,1.79],'center':[0,0,.895],'size':[1.074,.537,1.79]}
record=[]
try:
    for title,strength in (('original_normals',0.),('gentle_transition_normal_blend',.60),('continuous_transition_normal_blend',.85)):
        changes={i:current[i].lerp(n,strength*weight).normalized() for i,(n,weight) in local.items() if strength}
        if changes:
            final=[Vector((0.,0.,0.)) for loop in mesh.loops]
            for i,n in changes.items():final[i]=n
            mesh.normals_split_custom_set(final)
            mesh.update()
            body.update_tag(refresh={'DATA'})
            bpy.context.view_layer.update()
        vertices=mesh_eval(body)[0]
        drift=max((a-b).length for a,b in zip(vertices,p,strict=True))
        assert drift<1e-8
        images=[]
        for tone in ('clay','lookdev'):
            images+=bt.render_standard_views(scene,diagnostic_render_dir,title+'_'+tone,
                views=list(focus),res=(768,672),samples=16,focus_boxes=focus,use_gpu=True,
                mode=tone,verify_framing=True,comparison_bounds=frame)['renders']
        record.append({'label':title,'strength':strength,'corner_normals_changed':len(changes),
                      'maximum_requested_angle_deg':max([0.]+[acos(max(-1.,min(1.,current[i].dot(n))))*180/pi for i,n in changes.items()]),
                      'maximum_edited_vertex_position_change_m':drift,
                      'new_loop_normals':{i:list(n) for i,n in changes.items()},'detail_renders':images})
    with open(report_path,'x') as f:
        json.dump({'source_region_support':{s:{'world_center':list(v),'local_normal':list(n),'support_triangle_count':count} for s,(v,n,count) in support.items()},
                   'variants':record},f,separators=(',',':'))
finally:
    mesh.normals_split_custom_set([Vector((0.,0.,0.)) for loop in mesh.loops])
    mesh.update()
    bpy.context.view_layer.update()
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'variants':len(record)}))
