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

src=json.load(open(tested_margins))['ckpt_134']['form']['variants']
base_row=next(r for r in src if r['tag']=='defined_inner_and_outer_turn')
assert not base_row['new_body_face_triangle_pairs'] and not any(r['new_openings'] for r in base_row['tested_mouth'])
base_offsets={int(i):Vector(v)*.000001 for i,v in base_row['native_offsets_world_um'].items()}

def gaussian(x,w):return exp(-.5*(x/w)**2)
def shift_table(optic,nasal,cheek,lip):
    delta=base_offsets.copy()
    for i,(x,y,z) in enumerate(p):
        if not (-.111<y<-.016 and abs(x)<.071 and 1.582<z<1.657):continue
        u=abs(x)
        gain=smooth((y+.111)/.022)*(1-smooth((y+.046)/.030))
        upper_break=nasal*1.55*gaussian(z-1.6298,.00302)*(1-smooth((u-.0042)/.0095))
        bridge=-nasal*.58*gaussian(z-1.6436,.00430)*(1-smooth((u-.0039)/.0102))
        malar=-cheek*.57*gaussian(u-.048,.00702)*gaussian(z-1.625,.0068)*smooth((u-.030)/.012)*(1-smooth((z-1.634)/.009))
        upper_lip=-lip*.74*gaussian(z-1.5890,.00234)*gaussian(u-.0058,.0076)*smooth((z-1.584)/.0034)
        dy=round((upper_break+bridge+malar+upper_lip)*gain*1000)
        if abs(dy)>1:delta[i]=delta.get(i,Vector())+Vector((0,dy*.000001,0))
    return delta,base_row['physical_profile_mm']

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

choices=[('contoured_bridge_and_precise_lids',.63,1.,.86,.72),('contoured_bridge_with_closed_lips',.63,.94,.68,0.),
         ('defined_lid_ends_keep_face',.63,0.,0.,0.)]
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
        probes={}
        for x,z in ((0,1.621),(0,1.629),(0,1.644),(.048,1.625),(.006,1.589)):
            o=Vector((x,-.23,z));d=Vector((0,1,0))
            a=origin.ray_cast(o,d,.36)[0];b=T.ray_cast(o,d,.36)[0]
            if a is not None and b is not None:probes[str(x)+'/'+str(z)]=(b.y-a.y)*1000
        rec={'fixed_facial_station_y_shift_mm':probes,'tag':tag,'eye_recess_mm':recess,'nose_face_profile_gain':upper,'cheek_plane_gain':lower,'upper_lip_projection_gain':amount,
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
with open(report_path,'x') as f:json.dump({'source_optic_coverage':before,'variants':results},f,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'rendered':sum('clay' in r for r in results)}))
