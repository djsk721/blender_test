from pathlib import Path
from statistics import mean
from math import hypot

from math import atan2, cos, sin

layout=json.load(open(orbital_transfer))['mesh']
ear_layout=json.load(open(ear_transfer))['ckpt_134']['form']['mesh']['retained_source_vertex_ids']
remap={j:i for i,j in enumerate(ear_layout)}
old_start=len(layout['retained_source_vertex_ids'])
assert len(p)==13102
globes={a:mesh_eval(scene.objects['SM_Eye_Seated_'+a]) for a in ('L','R')}

def smooth(x):
    x=max(0.,min(1.,x))
    return x*x*(3.-2.*x)

def front(tree,q):
    point=tree.ray_cast(Vector((q.x,-.235,q.z)),Vector((0,1,0)),.3)[0]
    return point.y if point is not None else None

def summarize(rows):
    return {name:round(mean(values),4) for name,values in rows.items() if values}

def draft(skin_roll, corner_width, smoothing):
    shifts={}
    metrics={}
    fixed=[]
    for side,sign in (('L',1),('R',-1)):
        start=old_start+832*(sign<0)
        eye=globes[side][-1]
        sections=defaultdict(list)
        for col in range(64):
            row=start+13*col
            ids=[remap[j] for j in range(row,row+13)]
            v=[p[i].copy() for i in ids]
            wet=v[7]
            x=(sign*wet.x-.03192)/.01293
            z=(wet.z-1.65489-.00077*x)/.005
            angle=atan2(z,x)
            medial=max(0.,-cos(angle))
            lower=max(0.,-sin(angle))
            weight=smooth((medial-.58)/.42)
            if weight<.015:
                fixed.extend(ids)
                continue
            pos=[]
            for j in (5,6,7):
                curve=[p[remap[start+13*((col+k)%64)+j]] for k in (-2,-1,0,1,2)]
                vmean=(curve[0]+curve[1]*2+curve[2]*3+curve[3]*2+curve[4])/9.
                change=vmean-curve[2]
                change.y=0
                pos.append(change*smoothing*weight)
            corner=Vector((sign*.0005*corner_width,0,.00031*lower*skin_roll))*weight
            edit=v.copy()
            end=wet+corner+pos[2]
            y=front(eye,end)
            if y is None:
                fixed.extend(ids)
                continue
            new_wet_y=y-.000078
            contact_dy=new_wet_y-wet.y
            rates=(0,0,.05,.19,.36,.64,.88,1,.87,.37,.13,0,0)
            for j,f in enumerate(rates):
                if f==0:
                    fixed.append(ids[j])
                    continue
                q=v[j]+corner*f
                q.y+=contact_dy*f
                if j in (5,6,7):q+=pos[j-5]
                if j==7:q.y=new_wet_y
                if j==6:
                    front_y=front(eye,q)
                    target=new_wet_y-.00092*(1+.28*lower)
                    q.y+=(target-q.y)*weight*.84
                    if front_y is not None:q.y=min(q.y,front_y-.00043)
                if j==8:
                    behind=front(eye,q)
                    target=(behind+.00076) if behind is not None else (new_wet_y+.0009)
                    q.y+=(target-q.y)*weight*.82
                if j in (3,4,5):
                    # Round the front shoulder into a gentle orbital wall
                    # without raising the central upper rim.
                    q.y+=weight*skin_roll*{3:.27,4:.21,5:-.20}[j]*.001
                    front_y=front(eye,q)
                    if front_y is not None:q.y=min(q.y,front_y-.00055)
                d=[round(a*1e6) for a in q-v[j]]
                if any(d):shifts[ids[j]]=Vector(d)*1e-6
                edit[j]=q
            if weight>.87:
                sections['medial_wet_corner_x_adjustment_mm'].append(1000*sign*(edit[7].x-wet.x))
                sections['lower_wet_corner_lift_mm'].append(1000*(edit[7].z-wet.z))
                sections['wet_contact_clearance_mm'].append(1000*(y-edit[7].y))
                sections['skin_turn_to_wet_mm'].append(1000*(edit[7].y-edit[6].y))
        metrics[side]=summarize(sections)
    return shifts,metrics,fixed

before_fset=[set(f) for f in faces]
def intersections(q):
    v,t,i,f,T=q
    return {tuple(sorted((i[a],i[b]))) for a,b in T.overlap(T) if i[a]!=i[b] and before_fset[i[a]].isdisjoint(before_fset[i[b]])}
base_cross=intersections((p,tri,tri_ids,faces,origin))
focus=bc.face_focus_boxes(scene)
def eye_area(mesh):
    res={}
    for side,s in (('L',1),('R',-1)):
        opt=globes[side][-1]
        point=Vector((s*.032,-.055,1.6549))
        for n,spec in [*focus.items(),('face_far_three_quarter',focus['face_three_quarter'])]:
            off=Vector(spec['offset'])
            if side=='R':off.x=-off.x
            if 'far' in n:off.x=-off.x
            origin_eye=Vector(spec['target'])+off
            direction=-off.normalized()
            r=direction.cross(Vector((0,0,1))).normalized();u=r.cross(direction)
            count=0
            for i in range(-61,62):
                for j in range(-36,37):
                    ray=(point-origin_eye+(r*i+u*j)*.00035).normalized()
                    a=opt.ray_cast(origin_eye,ray,1.4)[3]
                    if a is not None:
                        b=mesh.ray_cast(origin_eye,ray,1.4)[3]
                        count+=b is None or a+.000020<b
            res[side+'/'+n]=count
    return res
src=eye_area(origin)
basis=body.data.shape_keys.reference_key
key=body.shape_key_add(name='TMP_Tarin_TaperedLowerLidMidsections',from_mix=False)
key.relative_key=basis
key.value=1.
inv=body.matrix_world.to_3x3().inverted()
frame={'min':[-.537,-.2685,0],'max':[.537,.2685,1.79],'center':[0,0,.895],'size':[1.074,.537,1.79]}
mouth={}
for k,angle in enumerate(((0,1,0),(0,.994,.109),(-.4,.902,.146),(.40,.902,.146),(-.48,.86,-.11),(.48,.86,-.11))):
    d=Vector(angle).normalized()
    h=d.cross(Vector((0,0,1))).normalized();u=h.cross(d).normalized()
    cam=Vector((0,-.076,1.5821))-d*.14
    rays=[]
    for i in range(-173,174):
        for j in range(-30,31):
            point=cam+(h*i+u*j)*.00016
            expected=origin.ray_cast(point,d,.24)[3]
            if expected is not None and expected<.16:rays.append((point,expected))
    mouth[str(k)]=(d,rays)
trials=[]
try:
    for tag,scale,crease,depth in (('rounded_medial_canthal_seat',1.09,1.,.68),
                                    ('soft_inner_corner_keeps_outer_gaze',.88,.78,.52),
                                    ('firmer_medial_lid_turn',1.24,1.19,.78)):
        moves,seating,holding=draft(scale,crease,depth)
        assert not any(i in moves for i in holding)
        for i,q in enumerate(basis.data):key.data[i].co=q.co+inv@moves.get(i,Vector())
        body.update_tag(refresh={'DATA'})
        bpy.context.view_layer.update()
        q=mesh_eval(body)
        assert max((a-b).length for i,(a,b) in enumerate(zip(p,q[0])) if i in holding)<7e-7
        exposed=eye_area(q[-1])
        relative={k:exposed[k]/v if v else None for k,v in src.items()}
        crosses=sorted(intersections(q)-base_cross)
        oral={}
        for k,(d,rays) in mouth.items():
            updated=[q[-1].ray_cast(v,d,.24)[3] for v,e in rays]
            oral[k]={'rays':len(rays),'new_deep_mouth_openings':sum(a is None or a>b+.017 for a,(_,b) in zip(updated,rays)),
                     'maximum_depth_change_mm':max((abs(a-b)*1000 for a,(_,b) in zip(updated,rays) if a is not None),default=0.)}
        row={'label':tag,'boundary_wet_margin_and_posterior_vertices_unchanged':len(set(holding)),
            'section_mm':seating,'eye_visibility_ratios':relative,'new_nonadjacent_triangle_overlaps':crosses,
            'exact_mouth_lattice':oral,'body_controls':len(moves)}
        if not crosses and not any(p['new_deep_mouth_openings'] or p['maximum_depth_change_mm']>.0005 for p in oral.values()) and min(v for v in relative.values() if v)>.91 and max(v for v in relative.values() if v)<1.08:
            row['fixed_renders']=[]
            for mode in ('clay','lookdev'):
                row['fixed_renders']+=bt.render_standard_views(scene,diagnostic_render_dir,tag if mode=='clay' else tag+'_material',
                    views=['face_front','face_side','face_three_quarter'],res=(480,600),samples=8,focus_boxes=focus,
                    use_gpu=True,mode=mode,verify_framing=True,comparison_bounds=frame)['renders']
            row['offsets_world_um']={i:[round(a*1e6) for a in v] for i,v in moves.items()}
        trials.append(row)
    with open(report_path,'x') as f:json.dump({'original_eyes_preserved':True,'variants':trials},f,separators=(',',':'))
finally:
    body.shape_key_remove(key)
    bpy.context.view_layer.update()
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'variants':len(trials)}))
