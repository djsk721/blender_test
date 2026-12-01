from math import sin,cos,pi
from mathutils.kdtree import KDTree

def hull2(samples):
    data=sorted(set((round(v[0],7),round(v[1],7)) for v in samples))
    def side(a,b,c):
        return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    def border(rows):
        hull=[]
        for q in rows:
            while len(hull)>1 and side(hull[-2],hull[-1],q)<=1e-12:hull.pop()
            hull.append(q)
        return hull[:-1]
    return border(data)+border(reversed(data))

def section_center(hull):
    turn=[a[0]*b[1]-a[1]*b[0] for a,b in zip(hull,hull[1:]+hull[:1])]
    scale=3*sum(turn)
    assert scale>1e-12
    return tuple(sum(w*(a[i]+b[i]) for a,b,w in zip(hull,hull[1:]+hull[:1],turn))/scale for i in (0,1))

def ray_radius(hull,center,d):
    def cross(a,b):return a[0]*b[1]-a[1]*b[0]
    best=0.
    for a,b in zip(hull,hull[1:]+hull[:1]):
        e=(b[0]-a[0],b[1]-a[1])
        p=(a[0]-center[0],a[1]-center[1])
        fact=cross(d,e)
        if abs(fact)<1e-11:continue
        t=cross(p,e)/fact
        u=cross(p,d)/fact
        if t>best and -1e-8<=u<=1+1e-8:best=t
    assert best>0,(hull,d)
    return best

def native_sweep(name,source,axes):
    points,triangles,_,_,tree=source
    origin=Vector(axes['axis_origin_world_m'])
    along,u,v=[Vector(q) for q in axes['orthogonal_axes']]
    distance=[along.dot(q-origin) for q in points]
    lo,hi=min(distance),max(distance)
    limit=52
    slices=39
    dirs=[(cos(a*2*pi/limit),sin(a*2*pi/limit)) for a in range(limit)]
    loops=[];faces=[]
    ring_values=[]
    for j in range(1,slices+1):
        f=j/(slices+1)
        sample=lo+(hi-lo)*f
        sections=[]
        for face in triangles:
            t=[distance[i] for i in face]
            if not min(t)<sample<max(t):continue
            for a,b in ((0,1),(1,2),(2,0)):
                if min(t[a],t[b])<sample<max(t[a],t[b]):
                    line=points[face[a]].lerp(points[face[b]],(sample-t[a])/(t[b]-t[a]))
                    sections.append((u.dot(line-origin),v.dot(line-origin)))
        hull=hull2(sections)
        assert len(hull)>=3
        cn=section_center(hull)
        rad=[ray_radius(hull,cn,d) for d in dirs]
        ring_values.append((sample,cn,rad))
    for j,(s,q,rad) in enumerate(ring_values):
        for a,(x,y) in enumerate(dirs):
            smooth=(.83*rad[a]+.085*(rad[a-1]+rad[(a+1)%limit]))
            if 0<j<len(ring_values)-1:
                smooth=.90*smooth+.05*(ring_values[j-1][2][a]+ring_values[j+1][2][a])
            # A shallow directional roll reads as hair on the existing glossy
            # material. At this scale the outer silhouette still dominates.
            strand=(.00022*sin(4*a*2*pi/limit+.22*j)+.00012*cos(7*a*2*pi/limit+.34*j))*sin(pi*j/len(ring_values))**2
            radius=smooth+strand
            loops.append(origin+along*s+u*(q[0]+radius*x)+v*(q[1]+radius*y))
    left=len(loops)
    right=left+1
    loops.extend([points[distance.index(lo)],points[distance.index(hi)]])
    tex=[]
    for j in range(slices-1):
        for i in range(limit):
            n=(i+1)%limit
            faces.append([j*limit+i,j*limit+n,(j+1)*limit+n,(j+1)*limit+i])
            tex.append([(i/limit,(j+1)/(slices+1)),((i+1)/limit,(j+1)/(slices+1)),((i+1)/limit,(j+2)/(slices+1)),(i/limit,(j+2)/(slices+1))])
    for i in range(limit):
        n=(i+1)%limit
        at=(slices-1)*limit
        faces.extend([[i,left,n],[at+i,at+n,right]])
        tex.extend([[(i/limit,1/(slices+1)),((i+.5)/limit,0),((i+1)/limit,1/(slices+1))],
                    [(i/limit,slices/(slices+1)),((i+1)/limit,slices/(slices+1)),((i+.5)/limit,1)]])
    # Affine axis alignment protects the old extent including crown height.
    src_min=[min(v[i] for v in points) for i in range(3)]
    src_max=[max(v[i] for v in points) for i in range(3)]
    now_min=[min(v[i] for v in loops) for i in range(3)]
    now_max=[max(v[i] for v in loops) for i in range(3)]
    ratio=[(src_max[i]-src_min[i])/(now_max[i]-now_min[i]) for i in range(3)]
    assert all(.85<r<1.18 for r in ratio),(name,ratio)
    fitted=[Vector(tuple(src_min[i]+(q[i]-now_min[i])*ratio[i] for i in range(3))) for q in loops]
    return fitted,faces,tex

def mesh_self_pairs(row):
    points,ts,ids,faces,tree=row
    sets=[set(f) for f in faces]
    return {tuple(sorted((ids[i],ids[j]))) for i,j in tree.overlap(tree)
            if ids[i]!=ids[j] and sets[ids[i]].isdisjoint(sets[ids[j]])}
source_check=json.load(open(section_source))['ckpt_127']['form']
saved={k:scene.objects[k].data for k in source_check}
diagnostic={}
modifier_states={n:[(m,m.show_viewport,m.show_render) for m in scene.objects[n].modifiers] for n in source_check}
replaces={}
frame={'min':[-.537,-.2685,0],'max':[.537,.2685,1.79],'center':[0,0,.895],'size':[1.074,.537,1.79]}
try:
    for name,axes in source_check.items():
        ob=scene.objects[name]
        old=mesh_eval(ob)
        fitted,faces,tex=native_sweep(name,old,axes)
        inv=ob.matrix_world.inverted()
        next=bpy.data.meshes.new('TMP_'+name)
        replaces[name]=next
        next.from_pydata([inv@q for q in fitted],[],faces)
        next.update()
        assert not next.validate()
        bm=bmesh.new()
        try:
            bm.from_mesh(next)
            assert not any(not e.is_manifold for e in bm.edges)
            bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
            assert bm.calc_volume(signed=True)>0
            bm.to_mesh(next)
        finally:bm.free()
        for slot in saved[name].materials:next.materials.append(slot)
        layer=next.uv_layers.new(name=axes['primary_uv_name'] or 'UV_Hair')
        mapping={tuple(sorted(f)):dict(zip(f,uv)) for f,uv in zip(faces,tex)}
        for face in next.polygons:
            route=mapping[tuple(sorted(face.vertices))]
            for idx,pt in zip(face.loop_indices,face.vertices):layer.data[idx].uv=route[pt]
            face.use_smooth=True
        native_original=[ob.matrix_world@v.co for v in saved[name].vertices]
        modifier_audit=[{'name':m.name,'type':m.type,'source_viewport':wv,'source_render':wr}
                        for m,wv,wr in modifier_states[name]]
        for m,_,_ in modifier_states[name]:m.show_viewport=False;m.show_render=False
        ob.data=next
        bpy.context.view_layer.update()
        real=mesh_eval(ob)
        prior_count=len(mesh_self_pairs(old))
        after_count=len(mesh_self_pairs(real))
        kdt=KDTree(len(native_original))
        for i,q in enumerate(native_original):kdt.insert(q,i)
        kdt.balance()
        diagnostic[name]={'ready_to_review':after_count==0,'previous_native_self_pairs':prior_count,'new_native_self_pairs':after_count,
            'baked_rebuild_uses_legacy_modifiers_dormant':modifier_audit,'new_vertex_count':len(real[0]),'new_polygon_count':len(real[3]),
            'new_top_world_mm':1000*max(v.z for v in real[0]),'old_top_world_mm':1000*max(v.z for v in old[0]),
            'vertices_local_m':[[round(a,8) for a in q.co] for q in next.vertices],
            'polygons':[list(f.vertices) for f in next.polygons],'loop_uv':[list(u.uv) for u in layer.data],
            'nearest_previous_vertices':[kdt.find(q)[1] for q in real[0]]}
    good=all(v['ready_to_review'] for v in diagnostic.values())
    views=[]
    if good:
        for mode,label,setups in (('clay','closed_rolls',['face_front','face_side','face_three_quarter']),
            ('lookdev','closed_rolls_material',['face_front','face_side','face_three_quarter'])):
            render=bt.render_standard_views(scene,diagnostic_render_dir,label,views=setups,
                res=(480,600),samples=8,focus_boxes=bc.face_focus_boxes(scene),use_gpu=True,mode=mode,
                verify_framing=True,comparison_bounds=frame)['renders']
            views.extend(render)
    with open(report_path,'x') as f:json.dump({'meshes':diagnostic,'renders':views},f,separators=(',',':'))
finally:
    for k,obj in saved.items():
        scene.objects[k].data=obj
        for m,wv,wr in modifier_states[k]:m.show_viewport=wv;m.show_render=wr
    bpy.context.view_layer.update()
    for data in replaces.values():
        if data.users==0:bpy.data.meshes.remove(data)
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'all_three_closed':good}))
