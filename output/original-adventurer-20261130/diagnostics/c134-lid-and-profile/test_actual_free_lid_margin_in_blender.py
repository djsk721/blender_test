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
def shift_table(optic,upper,lower,profile):
    result={};delta={}
    # The front boundary remains stable. Only the actual free edge and its wet inner return are broadened.
    up_y=(0.,0.,-.036,-.14,-.19,.59,1.,.47,.055,0,0,0,0)
    lo_y=(0.,0.,.095,.20,.36,.87,1.,.45,.07,0,0,0,0)
    move_eye=(0.,0.,0.,0.,0.,.04,.12,.37,.74,1.,.91,.67,.29)
    overlap=(0.,0.,.12,.30,.54,.77,1.0,1.,.46,.12,0.,0.,0.)
    for e,(side,sgn) in enumerate(S.items()):
        base=cut+832*e
        measures={'upper_rim_front_mm':[],'lower_rim_front_mm':[],'upper_wet_lip_width_change_mm':[],'medial_corner_relief_mm':[]}
        for col in range(64):
            rim=p[base+13*col+6]
            tx=(sgn*rim.x-.03192)/.01293
            height=(rim.z-1.65489-.00077*tx)/.0050
            u=smooth((height-.10)/.84);l=smooth((-height-.08)/.81)
            m=smooth((-tx-.50)/.44);w=smooth((tx-.55)/.43)
            for r in range(13):
                i=base+13*col+r
                dy=optic*move_eye[r]-upper*u*up_y[r]-lower*l*lo_y[r]-(.56*m+.44*w)*overlap[r]
                dz=-profile*u*(.27*overlap[r]+(.18 if r==7 else .0))+.081*l*overlap[r]
                dx=sgn*(.31*m-.26*w)*overlap[r]
                v=Vector(tuple(round(v*1000)*.000001 for v in (dx,dy,dz)))
                if v.length>5e-7:delta[i]=v
                if r==6 and u>.8:measures['upper_rim_front_mm'].append(-1000*v.y)
                if r==6 and l>.8:measures['lower_rim_front_mm'].append(-1000*v.y)
                if r==7 and u>.8:measures['upper_wet_lip_width_change_mm'].append(-1000*v.z)
                if r==6 and m>.8:measures['medial_corner_relief_mm'].append(-1000*v.y)
        result[side]={k:mean(v) for k,v in measures.items()}
    return delta,result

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

choices=[('sculpted_free_lid_edge',.66,.96,.64,1.),('wider_hooded_margin',.84,1.16,.72,1.15),
         ('defined_inner_and_outer_turn',.63,.83,.78,.85),('full_upper_margin',.98,1.38,.69,1.22)]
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
with open(report_path,'x') as f:json.dump({'unchanged_mouth_surface_vertices':True,'source_optic_coverage':before,'variants':results},f,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'rendered':sum('clay' in r for r in results)}))
