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
def section_height(optics,point):
    h=optics.ray_cast(Vector((point.x,-.232,point.z)),Vector((0,1,0)),.36)[0]
    return None if h is None else h.y


def shift_table(unused, broadening, angle_definition, compliance):
    shifts={}; results={}
    for index,(side,sign) in enumerate(S.items()):
        root=cut+832*index
        optical=source_eyes[side]
        contact_deltas=[]; visible_widths=[]; lip_returns=[]
        for column in range(64):
            control=root+13*column
            rim=p[control+6]
            n=p[control+5]-rim
            n.y=0
            n.normalize()
            lateral=(sign*rim.x-.03192)/.01293
            level=(rim.z-1.65489-.00077*lateral)/.0050
            up=smooth((level-.075)/.83)
            down=smooth((-level-.065)/.82)
            medial=smooth((-lateral-.61)/.34)
            outer=smooth((lateral-.61)/.37)
            width=(.38+.21*up+.22*down-.22*(medial+outer))*broadening*.001
            outer_step=(0,0,.10,.24,.66,.68,.51,0,0,0,0,0,0)
            levels=[p[control+j]+n*(width*outer_step[j]) for j in range(13)]
            # Move the under-edge relative to the actual visible skin-contour direction.
            # Near a corner the width fades, and the deeper socket remains intact.
            roll_reach=(.00039+.00018*up+.00019*down)*broadening*(1-.35*(medial+outer))
            levels[7]=levels[6]-n*roll_reach
            levels[8]=levels[6]-n*(roll_reach+.00024+.00013*down)
            for j in (6,7,8):
                q=levels[j]
                if medial>.0:q.z-=angle_definition*.00028*medial*(.48 if j==6 else 1.)
                if outer>.0:q.z+=angle_definition*.00018*outer*(.49 if j==6 else 1.)
            for j in (4,5):
                q=levels[j]
                # Keep the crease behind the tarsal roll but blend the lower roll over the cheek.
                if j==5:q.y+=(.35*up+.48*down-.16*medial-.08*outer)*.001*compliance
                else:q.y+=(.62*up-.40*down+.10*outer)*.001*compliance
            for j in (6,7,8):
                q=levels[j]
                nearest=section_height(optical,q)
                if nearest is None:
                    q.x=p[control+j].x
                    q.z=p[control+j].z
                    nearest=section_height(optical,q)
                if nearest is None:continue
                if j==6:
                    match=nearest-(1.30+.45*up+.27*down-.25*medial-.10*outer)*.001
                    q.y=(1-compliance)*p[control+j].y+compliance*match
                elif j==7:q.y=nearest-(.095+.055*medial+.05*outer)*.001
                else:q.y=nearest+(.665+.195*up+.16*down)*.001
                if j==7:contact_deltas.append(1000*(q.y-nearest))
            if up>.72 or down>.72:
                a,b=levels[5],levels[7]
                visible_widths.append(1000*hypot(a.x-b.x,a.z-b.z))
                a,b=levels[6],levels[7]
                lip_returns.append(1000*hypot(a.x-b.x,a.z-b.z))
            for j,q in enumerate(levels[:9]):
                d=tuple(round(v*1e6) for v in q-p[control+j])
                if any(d):shifts[control+j]=Vector(d)*.000001
        results[side]={'wet_margin_mean_y_delta_from_sclera_mm':mean(contact_deltas),
                       'visible_band_mean_xz_width_mm':mean(visible_widths), 'wet_return_mean_xz_width_mm':mean(lip_returns)}
    return shifts,results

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

choices=[('contact_fit_rounded_lids',0.,1.02,1.,.65),('subtler_paired_lid_rolls',0.,.84,.82,.52),
         ('more_defined_contact_lids',0.,1.22,1.28,.76),('full_lower_contact_band',0.,1.45,.93,.70)]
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
        rec={'tag':tag,'eye_recess_mm':recess,'band_width_scale':upper,'corner_turn_scale':lower,'contour_blend':amount,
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
