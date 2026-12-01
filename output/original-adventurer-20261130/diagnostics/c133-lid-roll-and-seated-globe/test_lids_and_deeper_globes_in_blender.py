from math import hypot
from statistics import mean

package=json.load(open(orbital_transfer))['mesh']
old_ids=package['retained_source_vertex_ids'];cut=len(old_ids)
assert len(p)==cut+1664 and len(faces)==12677
keep={old:j for j,old in enumerate(old_ids)}
lips=json.load(open(lip_study))['ckpt_132']['form']['trials']
lip=next(r for r in lips if 'clay' in r)
assert not lip['new_triangle_overlap_pairs']
lip_controls={keep[int(i)]:Vector(v)*.000001 for i,v in lip['native_world_offsets_um'].items()}
assert all(p[i].z<1.606 for i in lip_controls)

S={'L':1,'R':-1}
eyes={side:scene.objects['SM_Eye_Seated_'+side] for side in S}
orig_pos={side:eye.matrix_world.copy() for side,eye in eyes.items()}
source_eyes={side:mesh_eval(eye)[-1] for side,eye in eyes.items()}
focus=bc.face_focus_boxes(scene)

def smooth(v):
    t=max(0.,min(1.,v));return t*t*(3-2*t)
def shift_table(optic,upper,lower,lip_strength):
    target={i:Vector([round(x*lip_strength*1e6)*.000001 for x in v]) for i,v in lip_controls.items()}
    results={}
    for e,(side,sgn) in enumerate(S.items()):
        lev_upper=(0.,0.,.10,.45,.95,1.,.62,.05,0.,0.,0.,0.,0.)
        lev_lower=(0.,0.,.04,.31,.80,1.,.58,.02,0.,0.,0.,0.,0.)
        # Rim and inner return follow the globe while the outer skin develops a fuller crest.
        support=(0.,0.,0.,0.,.08,.21,.36,.67,.93,1.,.92,.68,.26)
        wing=(0.,0.,.16,.35,.57,.52,.23,.05,0.,0.,0.,0.,0.)
        results[side]={'front_rim':[],'upper_crest':[],'lower_crest':[]}
        base=cut+832*e
        for col in range(64):
            rim=p[base+13*col+6]
            x,z=rim.x,rim.z
            tx=(sgn*x-.03192)/.01293
            zz=(z-1.65489-.00077*tx)/.0050
            u=smooth((zz-.09)/.85)
            l=smooth((-zz-.09)/.80)
            corner=(abs(tx))**2.25
            med=smooth((-tx-.52)/.45)
            outer=smooth((tx-.51)/.46)
            for r in range(13):
                j=base+13*col+r
                dy=optic*support[r]-u*upper*lev_upper[r]-l*lower*lev_lower[r]
                dy-=wing[r]*(.79*med+.54*outer)
                # A narrow upper tarsal fold turns down over the visible part of the globe.
                dz=(.15*l-.30*u)*wing[r] + .1*corner*wing[r]
                dx=sgn*(.14*outer-.09*med)*wing[r]
                vec=Vector(tuple(round(v*1000)*.000001 for v in (dx,dy,dz)))
                if vec.length>5e-7:target[j]=vec
                if r==6:results[side]['front_rim'].append(vec.y*1000)
                if r==5 and u>.8:results[side]['upper_crest'].append(vec.y*1000)
                if r==5 and l>.8:results[side]['lower_crest'].append(vec.y*1000)
    return target,{side:{k:mean(v) for k,v in m.items()} for side,m in results.items()}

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

choices=[('soft_anatomical_roll',1.05,1.42,.96,1.),('full_defined_lids',1.44,1.85,1.16,1.),
         ('strong_upper_wrap',1.65,2.13,1.08,1.),('more_neutral_lid_overlap',.78,1.77,.95,1.)]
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
        rec={'tag':tag,'eye_recess_mm':recess,'outer_upper_roll_strength_mm':upper,'outer_lower_roll_strength_mm':lower,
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
with open(report_path,'x') as f:json.dump({'protected_lip_controls_count':len(lip_controls),'source_optic_coverage':before,'variants':results},f,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'rendered':sum('clay' in r for r in results)}))
