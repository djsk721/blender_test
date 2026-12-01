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

def shift_table(unused,lip_shape,jaw_taper,muzzle_scale,seam_shape):
    shifts={}
    for i,(x,y,z) in enumerate(p[:cut]):
        u=abs(x)
        if not (-.132<y<.047 and u<.077 and 1.538<z<1.656):continue
        h=z-seam_at(x)
        anterior=smooth((y+.131)/.037)*(1-smooth((y+.049)/.040))
        mouth=(1-smooth((u-.0235)/.013))*norm_gaussian(h,.0096)
        # Displace both sides of the physical mouth together around a subtly
        # sculpted cupid's bow, with a tapered cheek transition.
        bow=.62*norm_gaussian(u-.0058,.00285)-.37*norm_gaussian(u,.0027)
        turn=.49*norm_gaussian(u-.0185,.0042)-.48*norm_gaussian(u-.024,.0042)
        z_relief=anterior*mouth*seam_shape*(bow+turn)
        mid_arch=1-smooth(u/.023)
        pinch=(1-smooth((u-.026)/.014))*smooth((u-.004)/.020)
        close_guard=smooth(abs(h)/.00195)
        upper= -.85*norm_gaussian(h-.0044,.0024)*norm_gaussian(u-.0062,.0048)
        lower=1.18*norm_gaussian(h+.0047,.0029)*norm_gaussian(u,.0195)
        minor=.60*norm_gaussian(u-.0185,.0046)*norm_gaussian(h-.0022,.0036)
        upper_support=.77*norm_gaussian(h-.010,.0046)*norm_gaussian(u,.0090)
        labiomental=.84*norm_gaussian(h+.0121,.0034)*norm_gaussian(u,.0164)
        cheek=.78*norm_gaussian(u-.040,.011)*norm_gaussian(z-1.589,.0145)
        nose_bridge=-1.40*norm_gaussian(z-1.643,.00614)*(1-smooth((u-.0044)/.0125))
        nose_support=.58*norm_gaussian(z-1.619,.0051)*norm_gaussian(u-.0149,.0045)
        dy=anterior*(muzzle_scale*(cheek+nose_bridge+nose_support)+lip_shape*close_guard*(upper+lower+minor+upper_support+labiomental)*(1-smooth((u-.025)/.014)))
        x_shape=-jaw_taper*smooth((u-.030)/.024)*norm_gaussian(z-1.559,.0104)*(.62+.38*norm_gaussian(y+.034,.035))
        x_shape*=1-smooth((y-.011)/.035)
        dx=(1 if x>0 else -1)*(x_shape-lip_shape*.32*pinch*mouth*anterior)
        offset=tuple(round(v*1000) for v in (dx,dy,z_relief))
        if any(offset):shifts[i]=Vector(offset)*1e-6
    return shifts,{'eyes_unchanged':True}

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

mouth_neighbors={}
for f in faces:
    for i,j in zip(f,f[1:]+f[:1]):
        if p[i].z>1.553 and p[j].z>1.553:
            mouth_neighbors.setdefault(i,set()).add(j)
            mouth_neighbors.setdefault(j,set()).add(i)

choices=[('continuous_support_cupid_bow',0.,.94,1.65,.91,1.64),
         ('voiced_upper_lip_and_clean_jaw',0.,1.08,2.4,.98,1.85),
         ('neutral_seam_shape_and_defined_lower_lip',0.,.86,1.7,.98,1.45),
         ('shorter_soft_oral_corners',0.,1.04,1.3,1.02,1.33)]
frame={'min':[-.537,-.2685,0],'max':[.537,.2685,1.79],'center':[0,0,.895],'size':[1.074,.537,1.79]}
try:
    for tag,recess,upper,lower,amount,lip in choices:
        sample,seating=shift_table(recess,upper,lower,amount,lip)
        offsets=sample.copy()
        history=[];guards=set()
        for step in range(12):
            set_shape(offsets,recess)
            world,ts,ids,ff,T=mesh_eval(body)
            mouth,frozen=oral(T)
            collisions=crossings(T,ids)-body_before
            source_contacts=set(frozen)
            source_contacts.update(i for e in collisions for f in e for i in faces[f])
            old_guard=guards.copy()
            guards.update(source_contacts&sample.keys())
            history.append({'iteration':step,'misses':sum(q['new_openings'] for q in mouth),'overlaps':len(collisions),'guarded_vertices':len(guards)})
            if not collisions and not any(q['new_openings'] for q in mouth):break
            if guards==old_guard or step==11:break
            taper={}
            for i in guards:
                taper[i]=0.
                first=mouth_neighbors.get(i,set())
                second={x for k in first for x in mouth_neighbors.get(k,set())}
                third={x for k in second for x in mouth_neighbors.get(k,set())}
                for ids0,k in ((first,.23),(second,.57),(third,.84)):
                    for j in ids0:
                        taper[j]=min(taper.get(j,1.),k)
            offsets={}
            for i,w in sample.items():
                q=tuple(round(u*1e6*taper.get(i,1.)) for u in w)
                if any(q):offsets[i]=Vector(q)*1e-6
        if any(abs(eyes[s].matrix_world.translation.y-orig_pos[s].translation.y-recess*.001)>8e-8 for s in eyes):raise RuntimeError('matrix did not replay')
        collision=sorted(crossings(T,ids)-body_before)
        optic={s:mesh_eval(o)[-1] for s,o in eyes.items()}
        detected=coverage(T,optic)
        ratio={k:round(detected[k]/n,4) if n else None for k,n in before.items()}
        stations={}
        for xx,zz in ((0,1.574),(0,1.582),(0,1.593),(0,1.642),(.015,1.611),(.038,1.594),(.051,1.621),(.006,1.585),(.007,1.579),(.010,1.587),(.012,1.578),(.018,1.581),(.021,1.584)):
            a=Vector((xx,-.232,zz));d=Vector((0,1,0))
            old=origin.ray_cast(a,d,.4)[0];new=T.ray_cast(a,d,.4)[0]
            if old is not None and new is not None:stations[str(xx)+'/'+str(zz)]=(new.y-old.y)*1000
        rec={'tag':tag,'eye_recess_mm':recess,'lip_volume_gain':upper,'jaw_side_taper_mm':lower,'muzzle_and_bridge_correction_scale':amount,'central_and_canthus_lip_height_gain':lip,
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
with open(report_path,'x') as f:json.dump({'mouth_source_ray_lattice_preserved':True,'globe_transforms_fixed':True,'source_optic_coverage':before,'variants':results},f,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'rendered':sum('clay' in r for r in results)}))
