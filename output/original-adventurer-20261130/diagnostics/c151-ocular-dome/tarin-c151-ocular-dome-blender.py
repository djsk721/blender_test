from math import cos, pi, hypot
from statistics import mean

eye_names=('SM_Eye_Seated_L','SM_Eye_Seated_R')
eyes={name:scene.objects[name] for name in eye_names}
source={name:mesh_eval(eye) for name,eye in eyes.items()}
keys={}
for name,eye in eyes.items():
    if eye.data.shape_keys is None:eye.shape_key_add(name='Basis',from_mix=False)
    basis=eye.data.shape_keys.reference_key
    key=eye.shape_key_add(name='TMP_Tarin_OcularDome',from_mix=False)
    key.relative_key=basis
    key.value=1.
    keys[name]=(basis,key,eye.matrix_world.to_3x3().inverted())

def form_offsets(points,amount,sign):
    dy_min=min(v.y for v in points)
    dy_max=max(v.y for v in points)
    front_mid=(dy_min+dy_max)*.5-.001
    controls={}
    for i,q in enumerate(points):
        if q.y>=front_mid:continue
        x=(sign*q.x-.03192)/.01292
        z=(q.z-1.65489-.00077*x)/.00518
        r=hypot(x,z)
        if r>=.94:continue
        away=cos(pi*.5*r/.94)**2
        number=round(1000*amount*away)
        if number:controls[i]=Vector((0.,number*1e-6,0.))
    return controls

def face_intersections(scene_mesh):
    verts,triangles,owners,polygons,tree=scene_mesh
    region=[set(p) for p in polygons]
    return {tuple(sorted((owners[a],owners[b]))) for a,b in tree.overlap(tree)
            if owners[a]!=owners[b] and region[owners[a]].isdisjoint(region[owners[b]])}

def oriented_quality(old,new,changed):
    a,base_triangles,_,_,_=old
    b,new_triangles,_,_,_=new
    downs=0
    normal_dots=[]
    ratios=[]
    for i,j,k in sorted(set(base_triangles)|set(new_triangles)):
        if not {i,j,k}&changed:continue
        u=(a[j]-a[i]).cross(a[k]-a[i])
        v=(b[j]-b[i]).cross(b[k]-b[i])
        if u.length<2e-12:continue
        ratios.append(v.length/u.length)
        if v.length<2e-12:
            downs+=1
        else:
            normal_dots.append(u.normalized().dot(v.normalized()))
    return {'minimum_triangle_area_ratio':min(ratios),'minimum_triangle_normal_dot':min(normal_dots),
            'newly_collapsed':downs,'newly_inverted':sum(d<=0 for d in normal_dots),'checked_triangles':len(ratios)}

focus=bc.face_focus_boxes(scene)
detail={
    'eyes_front_detail': {'target':[0,-.054,1.655], 'offset':[0,-.29,.008], 'lens':78.},
    'eyes_left_front_detail': {'target':[0,-.054,1.655], 'offset':[.145,-.265,.012], 'lens':78.},
    'eyes_right_front_detail': {'target':[0,-.054,1.655], 'offset':[-.145,-.265,.012], 'lens':78.},
    'eyes_profile_detail': {'target':[.028,-.065,1.653], 'offset':[.295,-.041,.007], 'lens':87.},
}
frame={'min':[-.537,-.2685,0],'max':[.537,.2685,1.79],'center':[0,0,.895],'size':[1.074,.537,1.79]}

def forward(tree,x,z):
    hit=tree.ray_cast(Vector((x,-.23,z)),Vector((0,1,0)),.35)[0]
    return hit.y if hit is not None else None

def visible_eye(tree, name):
    sign=1 if name.endswith('_L') else -1
    measured={}
    point=Vector((sign*.032,-.055,1.6549))
    for mode,spec in [*focus.items(),('face_far_three_quarter',focus['face_three_quarter'])]:
        off=Vector(spec['offset'])
        if sign==-1:off.x=-off.x
        if 'far' in mode:off.x=-off.x
        origin_eye=Vector(spec['target'])+off
        facing=-off.normalized()
        r=facing.cross(Vector((0,0,1))).normalized()
        t=r.cross(facing)
        display=0
        for i in range(-61,62):
            for j in range(-36,37):
                ray=(point-origin_eye+(r*i+t*j)*.00035).normalized()
                a=tree.ray_cast(origin_eye,ray,1.4)[3]
                b=origin.ray_cast(origin_eye,ray,1.4)[3]
                if a is not None and (b is None or a< b-.000020):display+=1
        measured[mode]=display
    return measured
baseline_visibility={name:visible_eye(old[-1],name) for name,old in source.items()}
baseline_self={name:face_intersections(old) for name,old in source.items()}
outside_lid=json.load(open(orbit_transfer))['mesh']
retained=json.load(open(ear_transfer))['ckpt_134']['form']['mesh']['retained_source_vertex_ids']
index={old:new for new,old in enumerate(retained)}
ring_start=len(outside_lid['retained_source_vertex_ids'])
tearline={name:[p[index[ring_start+832*i+13*j+7]] for j in range(64)] for i,name in enumerate(eye_names)}

records=[]
try:
    for label,amount in (('lightly_shallower_visible_dome',.85),('controlled_aspheric_front',1.40),
                          ('profile_relieved_with_held_wet_margin',1.82)):
        offsets={}
        for name,(basis,key,inv) in keys.items():
            offsets[name]=form_offsets(source[name][0],amount,1 if name.endswith('_L') else -1)
            for i,entry in enumerate(basis.data):key.data[i].co=entry.co+inv@offsets[name].get(i,Vector())
            eyes[name].update_tag(refresh={'DATA'})
        bpy.context.view_layer.update()
        outcome={name:mesh_eval(eye) for name,eye in eyes.items()}
        row={'label':label,'target_central_inset_mm':amount,'eyes':{}}
        passed=True
        for name,now in outcome.items():
            reference=source[name]
            assert reference[3]==now[3]
            original=reference[-1]
            result=now[-1]
            changed=offsets[name]
            error=max((b-a-changed.get(i,Vector())).length for i,(a,b) in enumerate(zip(reference[0],now[0],strict=True)))
            rim=[]
            for q in tearline[name]:
                old=forward(original,q.x,q.z)
                new=forward(result,q.x,q.z)
                if old is not None and new is not None:rim.append((new-old)*1000)
            counters=visible_eye(result,name)
            fractions={key:value/baseline_visibility[name][key] if baseline_visibility[name][key] else None for key,value in counters.items()}
            triangles=oriented_quality(reference,now,set(changed))
            intersection=sorted(face_intersections(now)-baseline_self[name])
            boundary=max(abs(d) for d in rim)
            row['eyes'][name]={'verified_transfer_error_m':error,'wet_margin_depth_change_largest_mm':boundary,
                 'eye_visibility_ratios':fractions,'triangles':triangles,'new_self_intersections':intersection,
                 'peak_measured_depression_mm':max((b.y-a.y)*1000 for a,b in zip(reference[0],now[0],strict=True)),
                 'edit_indices':len(changed)}
            passed=passed and bool(changed) and error<7e-7 and boundary<.10 and not triangles['newly_collapsed'] and not triangles['newly_inverted'] and not intersection
        row['physical_scope_passed']=passed
        if passed:
            row['offsets_world_um']={n:{str(i):[round(a*1e6) for a in v] for i,v in d.items()} for n,d in offsets.items()}
            row['detail_renders']=[]
            for mode in ('clay','lookdev'):
                row['detail_renders']+=bt.render_standard_views(scene,diagnostic_render_dir,label+'_'+mode,views=list(detail),
                    res=(768,672),samples=16,focus_boxes=detail,use_gpu=True,mode=mode,
                    verify_framing=True,comparison_bounds=frame)['renders']
        records.append(row)
    with open(report_path,'x') as f:json.dump({'variants':records,'source_globe_visibility':baseline_visibility,'body_geometry_unchanged':True},f,separators=(',',':'))
finally:
    for name,(_,key,_) in keys.items():eyes[name].shape_key_remove(key)
    bpy.context.view_layer.update()
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'variants':len(records)}))
