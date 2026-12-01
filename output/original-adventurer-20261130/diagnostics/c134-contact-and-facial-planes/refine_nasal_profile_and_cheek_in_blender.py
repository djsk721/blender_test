from math import hypot
from statistics import mean

package=json.load(open(orbital_transfer))['mesh']
old_ids=package['retained_source_vertex_ids'];cut=len(old_ids)
assert len(p)==cut+1664 and len(faces)==12677
keep={old:j for j,old in enumerate(old_ids)}
S={'L':1,'R':-1}
eyes={side:scene.objects['SM_Eye_Seated_'+side] for side in S}
orig_pos={side:eye.matrix_world.copy() for side,eye in eyes.items()}
source_eyes={side:mesh_eval(eye)[-1] for side,eye in eyes.items()}
focus=bc.face_focus_boxes(scene)

def smooth(v):
    t=max(0.,min(1.,v));return t*t*(3-2*t)
from math import exp

previous=json.load(open(contact_study))['ckpt_134']['form']['variants']
base_shape=next(q for q in previous if q['tag']=='more_defined_contact_lids')
assert base_shape['unchanged_globe_positions'] if 'unchanged_globe_positions' in base_shape else base_shape['eye_recess_mm']==0
assert not base_shape['new_body_face_triangle_pairs']
exact={int(i):Vector(q)*.000001 for i,q in base_shape['native_offsets_world_um'].items()}

def g(q,w):return exp(-.5*(q/w)**2)
def shift_table(unused, tip_depth, cheek_depth, curve):
    changes=exact.copy()
    for i,(x,y,z) in enumerate(p):
        u=abs(x)
        if not (-.115<y<-.019 and .0<=u<.071 and 1.603<z<1.658):continue
        weight=smooth((y+.115)/.020)*(1-smooth((y+.045)/.026))
        early=smooth((z-1.603)/.010)
        late=1-smooth((z-1.648)/.010)
        nose_weight=(1-smooth((u-.0049)/.0108))
        # Leave the broad alae anchored. Use positive Y at the full tip and sub-tip,
        # then a gradual dorsal crest rather than a second bump on the supratip.
        tip=tip_depth*(.82*g(z-1.6205,.0050)+.33*g(z-1.629,.0040))*nose_weight
        bridge=-curve*.76*g(z-1.6430,.00505)*(1-smooth((u-.0048)/.0104))
        # Redistribute the cheek into its side plane, while retaining the cheekbone itself.
        cheek=cheek_depth*(.68*g(u-.039,.0069)-.62*g(u-.055,.0068))*g(z-1.6217,.0078)*(1-smooth((z-1.630)/.013))
        dy=round(1000*weight*early*late*(tip+bridge+cheek))
        if not dy:continue
        changes[i]=changes.get(i,Vector())+Vector((0,dy*.000001,0))
    return changes,base_shape['physical_profile_mm']

def coverage(T,optics):
    data={}
    for side,s in S.items():
        center=Vector((s*.032,-.055,1.6549))
        eye=optics[side]
        views=[(k,v) for k,v in focus.items()]
        views.append(('face_far_quarter',focus['face_three_quarter']))
        for name,q in views:
            d=Vector(q['offset'])
            if side=='R':d.x*=-1
            if name=='face_far_quarter':d.x*=-1
            cam=Vector(q['target'])+d
            n=-d.normalized();r=n.cross(Vector((0,0,1))).normalized();u=r.cross(n)
            sample=0
            for i in range(-61,62):
                for j in range(-36,37):
                    ray=(center-cam+(r*i+u*j)*.00035).normalized()
                    dark=eye.ray_cast(cam,ray,1.4)[3]
                    if dark is None:continue
                    dest=T.ray_cast(cam,ray,1.4)[3]
                    if dest is None or dark+.000020<dest:sample+=1
            data[side+'/'+name]=sample
    return data

finite=[]
for f in faces:finite.append(set(f))

def crossings(T,triangle_ids):
    return {tuple(sorted((triangle_ids[i],triangle_ids[j]))) for i,j in T.overlap(T) if triangle_ids[i]!=triangle_ids[j]
               and finite[triangle_ids[i]].isdisjoint(finite[triangle_ids[j]])}

mouth_rays=[]
for a in ((0,1,0),(0,.994,.109),(-.4,.902,.146),(.40,.902,.146),(-.48,.86,-.11),(.48,.86,-.11)):
    d=Vector(a).normalized();h=d.cross(Vector((0,0,1))).normalized();u=h.cross(d).normalized()
    center=Vector((0,-.076,1.5821))-d*.14
    rays=[]
    for i in range(-173,174):
        for j in range(-30,31):
            q=center+(h*i+u*j)*.00016
            dep=origin.ray_cast(q,d,.24)[3]
            if dep is not None and dep<.16:rays.append((q,dep))
    mouth_rays.append((d,rays))

def oral(T):
    data=[]
    for d,rays in mouth_rays:
        depth=[T.ray_cast(o,d,.24)[3] for o,dp in rays]
        row=[abs(a-dp) for a,(o,dp) in zip(depth,rays) if a is not None]
        dropped=sum(a is None or a>dp+.017 for a,(o,dp) in zip(depth,rays))
        data.append({'sampled_rays':len(rays),'new_openings':dropped,'max_surface_depth_shift_mm':max(row,default=0.)*1000})
    return data

before=coverage(origin,source_eyes)
body_before=crossings(origin,tri_ids)
basis=body.data.shape_keys.reference_key
inv=body.matrix_world.to_3x3().inverted()
key=body.shape_key_add(name='TMP_Tarin_Supra_Tarsal_and_Lower_Lid_Rolls',from_mix=False)
for i,b in enumerate(basis.data):key.data[i].co=b.co
key.relative_key=basis
key.value=1
last=set()
results=[];trials=[]

def set_shape(pts,back):
    global last
    for i in last|set(pts):key.data[i].co=basis.data[i].co+inv@pts.get(i,Vector())
    last=set(pts)
    for side,ob in eyes.items():
        mat=orig_pos[side].copy();mat.translation.y+=back*.001
        ob.matrix_world=mat
    body.update_tag(refresh={'DATA'})
    bpy.context.view_layer.update()

choices=[('contact_fit_with_shallower_tip',0.,3.18,.94,1.),('contact_fit_with_broad_subtle_tip',0.,2.28,.80,.72),
         ('contact_lid_geometry_only',0.,0.,0.,0.)]
frame={'min':[-.537,-.2685,0],'max':[.537,.2685,1.79],'center':[0,0,.895],'size':[1.074,.537,1.79]}
try:
    for tag,recess,upper,lower,amount in choices:
        offsets,seating=shift_table(recess,upper,lower,amount)
        set_shape(offsets,recess)
        world,ts,ids,ff,T=mesh_eval(body)
        optic={s:mesh_eval(o)[-1] for s,o in eyes.items()}
        if any(abs(eyes[s].matrix_world.translation.y-orig_pos[s].translation.y-recess*.001)>8e-8 for s in eyes):raise RuntimeError('matrix did not replay')
        collision=sorted(crossings(T,ids)-body_before)
        detected=coverage(T,optic)
        ratio={k:round(detected[k]/n,4) if n else None for k,n in before.items()}
        mouth=oral(T)
        stations={}
        for xx,zz in ((0,1.620),(0,1.627),(0,1.643),(.015,1.619),(.039,1.622),(.054,1.622)):
            ray=Vector((xx,-.232,zz));toward=Vector((0,1,0))
            a=origin.ray_cast(ray,toward,.4)[0]; b=T.ray_cast(ray,toward,.4)[0]
            if a is not None and b is not None:stations[str(xx)+'/'+str(zz)]=(b.y-a.y)*1000
        rec={'fixed_facial_station_y_delta_mm':stations,'tag':tag,'eye_recess_mm':recess,'tip_contour_strength_mm':upper,'side_plane_strength':lower,'dorsal_curve_strength':amount,
             'physical_profile_mm':seating,'tested_mouth':mouth,'new_body_face_triangle_pairs':collision,'eye_visibility_ratios':ratio}
        if not collision and not any(r['new_openings'] for r in mouth) and all((v or 0)>.83 for k,v in ratio.items() if not k.endswith('face_side')):
            trials.append((rec,offsets))
        results.append(rec)
    for rec,offsets in trials[:3]:
        set_shape(offsets,rec['eye_recess_mm'])
        for mode in ('clay','lookdev'):
            tag=rec['tag'] if mode=='clay' else rec['tag']+'_material'
            rec[mode]=bt.render_standard_views(scene,diagnostic_render_dir,tag,views=['face_front','face_side','face_three_quarter'],res=(480,600),samples=8,
                         focus_boxes=focus,use_gpu=True,mode=mode,verify_framing=True,comparison_bounds=frame)['renders']
        rec['native_offsets_world_um']={i:[round(a*1e6) for a in v] for i,v in offsets.items()}
        rec['eye_expected_world_matrices']={s:[list(row) for row in o.matrix_world] for s,o in eyes.items()}
finally:
    body.shape_key_remove(key)
    for side,ob in eyes.items():ob.matrix_world=orig_pos[side]
    bpy.context.view_layer.update()
with open(report_path,'x') as f:json.dump({'unchanged_mouth_surface_vertices':True,'unchanged_globe_positions':True,'source_optic_coverage':before,'variants':results},f,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'rendered':sum('clay' in r for r in results)}))
