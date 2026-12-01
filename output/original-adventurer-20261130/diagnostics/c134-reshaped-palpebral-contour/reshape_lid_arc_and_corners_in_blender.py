from math import hypot
from statistics import mean,median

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


from math import exp

def norm_gaussian(v,sigma):return exp(-.5*(v/sigma)**2)

def xz_front(x,z):
    return origin.ray_cast(Vector((x,-.247,z)),Vector((0,1,0)),.35)[0]

pitch=.00075
lattice=[]
for i in range(-42,43):
    rows=[(q.y,z) for j in range(56) if (q:=xz_front(i*pitch,z:=1.5780+j*.000153)) is not None]
    lattice.append(max(rows)[1])
seam=[median(lattice[max(0,k-3):min(len(lattice),k+4)]) for k in range(len(lattice))]

def seam_at(x):
    t=max(0.,min(83.9,x/pitch+42))
    a=int(t);f=t-a
    return max(1.5790,min(1.5850,seam[a]*(1-f)+seam[a+1]*f))

from math import atan2,cos,sin

def shift_table(recess,lower_roll,corner_relief,muzzle_scale,lip_strength):
    shifts={}; results={}
    shape_strength=corner_relief
    for index,(side,sign) in enumerate(S.items()):
        root=cut+832*index
        optical=source_eyes[side]
        frame=[]
        contact=[]; face_width=[]; crease=[]; peripheral=[]
        for column in range(64):
            src=p[root+13*column:root+13*column+13]
            q=src[6]; u=(sign*q.x-.0320)/.01275; rise=(q.z-1.6553-.0014*u)/.00485
            th=atan2(rise,u)
            frame.append((th,src))
        for column,(th,src) in enumerate(frame):
            c=cos(th);v=sin(th)
            up=max(0.,v);down=max(0.,-v)
            # A single continuous angular curve ties both rims to the canthi.
            # The outer end sits higher, and the lower margin is flatter near the temple.
            ideal=Vector((sign*(.0320+(.01248+.00049*max(0.,-c))*c),0,
                    1.65485+.00145*c+(.00560*up**1.32-.00358*down**1.29)*(1.-.12*c)))
            contour=Vector((ideal.x-src[6].x,0,ideal.z-src[6].z))*shape_strength
            near_corner=abs(c)**5
            n=src[5]-src[6];n.y=0.
            n.normalize()
            pin=(0,.035,.175,.38,.61,.86,1.,1.,.94,.82,.61,.35,.09)
            translation=(0,.12,.27,.42,.59,.73,.89,1.,1.,1.,1.,.98,.93)
            ridge=(0,0,.0,.08,.35,.74,.36,0,0,0,0,0,0)
            depression=(0,.16,.75,1.0,.71,.16,0,0,0,0,0,0,0)
            spread=(0,0,.06,.14,.37,.46,.19,0,0,0,0,0,0)
            fit=[]
            for j,o in enumerate(src):
                q=o+contour*pin[j]+n*(spread[j]*.001*(.66*up+.55*down)*(1-near_corner*.8))
                q.y+=.001*(recess*translation[j]+depression[j]*(.53*up+.90*down)*lower_roll-ridge[j]*(1.05*up+1.32*down))
                fit.append(q)
            for j in (6,7,8):
                q=fit[j]
                h=section_height(optical,q)
                if h is None:
                    q.x=src[j].x
                    q.z=src[j].z
                    h=section_height(optical,q)
                if h is None:continue
                target=h+recess*.001
                if j==6:
                    wrap=(1.6+.51*up+.20*down-.68*near_corner)*.001
                    q.y=.87*(target-wrap)+.13*q.y
                if j==7:
                    q.y=target-(.105+.039*near_corner)*.001
                    contact.append((q.y-target)*1000)
                    if near_corner>.58:peripheral.append(q.z*1000)
                if j==8:q.y=target+(.79+.22*up+.12*down)*.001
            if abs(v)>.73:
                face_width.append(1000*hypot(fit[4].x-fit[7].x,fit[4].z-fit[7].z))
                crease.append((fit[3].y-fit[5].y)*1000)
            for j,q in enumerate(fit):
                mm=tuple(round(x*1e6) for x in q-src[j])
                if any(mm):shifts[root+13*column+j]=Vector(mm)*.000001
        results[side]={'wet_contact_mean_mm':mean(contact),'visible_ring_width_mm':mean(face_width),'fold_crease_mm':mean(crease),
                       'corner_vertical_range_mm':[min(peripheral),max(peripheral)]}
    # The soft oral field is continuous across the closed seam, and vanishes on
    # the tip of the chin and both extremes of the original jaw.
    for i,(x,y,z) in enumerate(p[:cut]):
        u=abs(x)
        if not (-.131<y<-.022 and u<.076 and 1.550<z<1.657):continue
        visible=smooth((y+.131)/.032)*(1-smooth((y+.045)/.023))
        height=z-seam_at(x)
        lip_mask=(1-smooth((u-.022)/.015))*smooth(abs(height)/.0022)
        upper=1.47*norm_gaussian(height-.0039,.00259)
        lower=1.34*norm_gaussian(height+.0041,.00262)
        bow=-.45*norm_gaussian(height-.0060,.00212)*norm_gaussian(u-.0051,.0044)
        fold=-.49*norm_gaussian(height+.0123,.00382)*norm_gaussian(u,.0147)
        lip=lip_strength*lip_mask*(upper+lower+bow+fold)
        bridge=-1.54*muzzle_scale*norm_gaussian(z-1.642,.0068)*(1-smooth((u-.004)/.010))
        alar=.86*muzzle_scale*norm_gaussian(z-1.6115,.0054)*norm_gaussian(u-.0162,.0050)
        buccal=.94*muzzle_scale*norm_gaussian(z-1.593,.0134)*norm_gaussian(u-.0385,.0143)
        malar=-.42*muzzle_scale*norm_gaussian(z-1.621,.0102)*norm_gaussian(u-.0510,.0080)
        dy=round(1000*visible*(lip+bridge+alar+buccal*(.42+.58*smooth(abs(height)/.004))+malar))
        if dy:shifts[i]=shifts.get(i,Vector())+Vector((0,dy*.000001,0))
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
            _,_,face,dep=origin.ray_cast(q,d,.24)
            if dep is not None and dep<.16:rays.append((q,dep,face))
    mouth_rays.append((d,rays))

def oral(T):
    data=[];guard_vertices=set()
    for d,rays in mouth_rays:
        depth=[T.ray_cast(o,d,.24)[3] for o,dp,fi in rays]
        row=[abs(a-dp) for a,(o,dp,fi) in zip(depth,rays) if a is not None]
        dropped=[fi for a,(o,dp,fi) in zip(depth,rays) if a is None or a>dp+.017]
        for j in dropped:guard_vertices.update(tri[j])
        data.append({'sampled_rays':len(rays),'new_openings':len(dropped),'max_surface_depth_shift_mm':max(row,default=0.)*1000})
    return data,guard_vertices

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

choices=[('confident_aligned_almond_lids',.95,1.22,.83,1.,.94),
         ('bridged_inner_canthus_with_tapered_lids',.85,1.44,.69,.92,.84),
         ('sculpted_almond_tarsal_folds',1.22,1.18,1.0,1.,1.03),
         ('fuller_lower_lids_and_a_closer_globe',.68,1.52,.57,.90,.96)]
frame={'min':[-.537,-.2685,0],'max':[.537,.2685,1.79],'center':[0,0,.895],'size':[1.074,.537,1.79]}
try:
    for tag,recess,upper,lower,amount,lip in choices:
        offsets,seating=shift_table(recess,upper,lower,amount,lip)
        original_keys=set(offsets)
        history=[]
        guards=set()
        for step in range(10):
            set_shape(offsets,recess)
            world,ts,ids,ff,T=mesh_eval(body)
            mouth,frozen=oral(T)
            moves=(frozen&offsets.keys())-guards
            history.append({'iteration':step,'misses':sum(q['new_openings'] for q in mouth),'guarded_vertices':len(moves)})
            if not moves or step==9:break
            for i in moves:offsets.pop(i)
            guards.update(moves)
        optic={s:mesh_eval(o)[-1] for s,o in eyes.items()}
        if any(abs(eyes[s].matrix_world.translation.y-orig_pos[s].translation.y-recess*.001)>8e-8 for s in eyes):raise RuntimeError('matrix did not replay')
        collision=sorted(crossings(T,ids)-body_before)
        detected=coverage(T,optic)
        ratio={k:round(detected[k]/n,4) if n else None for k,n in before.items()}
        stations={}
        for xx,zz in ((0,1.574),(0,1.582),(0,1.593),(0,1.642),(.015,1.611),(.038,1.594),(.051,1.621),(.006,1.585),(.007,1.579),(.010,1.587),(.012,1.578)):
            a=Vector((xx,-.232,zz));d=Vector((0,1,0))
            old=origin.ray_cast(a,d,.4)[0];new=T.ray_cast(a,d,.4)[0]
            if old is not None and new is not None:stations[str(xx)+'/'+str(zz)]=(new.y-old.y)*1000
        rec={'tag':tag,'eye_recess_mm':recess,'lower_lid_relief_mm':upper,'corner_turn_scale':lower,'muzzle_and_bridge_correction_scale':amount,
             'anterior_profile_y_change_mm':stations,'closure_guard_history':history,'closure_guard_vertex_ids':sorted(guards),'physical_profile_mm':seating,'tested_mouth':mouth,'new_body_face_triangle_pairs':collision,'eye_visibility_ratios':ratio}
        if not collision and not any(r['new_openings'] for r in mouth) and all((v or 0)>(.70 if k.endswith('face_far_quarter') else .82) for k,v in ratio.items() if not k.endswith('face_side')):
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
with open(report_path,'x') as f:json.dump({'mouth_source_ray_lattice_preserved':True,'globe_changes_limited_to_matching_y_translation':True,'source_optic_coverage':before,'variants':results},f,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'rendered':sum('clay' in r for r in results)}))
