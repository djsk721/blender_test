from math import exp
from statistics import median

F=[set(x) for x in faces]

def overlap(T,ids):
    return {tuple(sorted((ids[i],ids[j]))) for i,j in T.overlap(T) if ids[i]!=ids[j] and F[ids[i]].isdisjoint(F[ids[j]])}
base_pairs=overlap(origin,tri_ids)

def clamp(a,l,h):return max(l,min(h,a))
def smooth(a):
    a=clamp(a,0.,1.)
    return a*a*(3-2*a)
def gauss(q,r):return exp(-.5*(q/r)**2)
def front(T,x,z):return T.ray_cast(Vector((x,-.247,z)),Vector((0,1,0)),.35)[0]

pitch=.00075
raw=[]
for i in range(-42,43):
    x=i*pitch
    stations=[1.5780+j*.000153 for j in range(56)]
    a=[]
    for z in stations:
        q=front(origin,x,z)
        if q is not None:a.append((q.y,z))
    # The sampled central line is a shallow recess bounded by the lip rolls.
    raw.append(max(a,key=lambda sample:sample[0])[1])
center=[median(raw[max(0,k-3):min(len(raw),k+4)]) for k in range(len(raw))]

def locus(x):
    t=clamp(x/pitch+42,0,83.9)
    a=int(t);f=t-a
    j=center[a]*(1-f)+center[a+1]*f
    return clamp(j,1.5790,1.5850)

def field(gain,arch):
    offsets={}
    for i,(x,y,z) in enumerate(p):
        if not (-.112<y<-.014 and abs(x)<.041 and 1.559<z<1.605):continue
        u=abs(x);h=z-locus(x)
        ext=(1-smooth((u-.024)/.015))*smooth((z-1.559)/.008)*(1-smooth((z-1.599)/.006))
        depth=smooth((y+.112)/.021)*(1-smooth((y+.050)/.036))
        upper=1.32*gauss(h-.0037,.00232)*gauss(u,.0185)
        lower=.93*gauss(h+.0040,.00252)*gauss(u,.0185)
        bow=-arch*.53*gauss(h-.0057,.00190)*gauss(u-.0053,.0043)
        crease=-.84*gauss(h+.0138,.0049)*gauss(u,.0142)
        turn=.47*gauss(u-.0215,.00423)*gauss(h+.0010,.00445)
        # Retain the center of the sealed mouth and let the sculpt taper into both cheeks.
        protect=smooth(abs(h)/.00170)
        target=(upper+lower+bow+crease+turn)*ext*depth*protect*gain
        dy=round(target*1000)
        if dy:offsets[i]=dy
    return offsets

for s in ('L','R'):assert scene.objects.get('SM_Eye_Seated_'+s)
def mouth_stats(T,reference):
    out={}
    for m,angle in enumerate(((0,1,0),(0,.994,.109),(-.4,.902,.146),(.40,.902,.146),(-.48,.86,-.11),(.48,.86,-.11))):
        d=Vector(angle).normalized();h=d.cross(Vector((0,0,1))).normalized();u=h.cross(d).normalized()
        cam=Vector((0,-.076,1.5821))-d*.14
        max_shift=0.;gaps=[]
        for i in range(-173,174):
            for j in range(-30,31):
                q=cam+(h*i+u*j)*.00016
                _,_,source_id,a=reference.ray_cast(q,d,.24)
                if a is None or a>.160:continue
                b=T.ray_cast(q,d,.24)[3]
                if b is None or b>a+.017:gaps.append({'pixel':[i,j],'source_triangle':source_id,'source_vertices':tri[source_id]})
                if b is not None:max_shift=max(max_shift,1000*abs(b-a))
        out[str(m)]={'new_deep_opening_samples':len(gaps),'guarded_direct_rays':gaps,'maximum_depth_difference_mm':max_shift}
    return out

basis=body.data.shape_keys.reference_key
key=body.shape_key_add(name='TMP_Tarin_Paired_Lip_Rolls_From_Actual_Seal',from_mix=False)
key.relative_key=basis
for i,q in enumerate(basis.data):key.data[i].co=q.co
key.value=1
inv=body.matrix_world.to_3x3().inverted()
previous=set();rows=[];chosen=False
frame={'min':[-.537,-.2685,0],'max':[.537,.2685,1.79],'center':[0,0,.895],'size':[1.074,.537,1.79]}
try:
    for gain,arch in ((1.15,1.),(.95,1.),(.80,.80),(.63,.65)):
        offsets=field(gain,arch)
        shield=set()
        closure_history=[]
        for step in range(9):
            for i in previous|offsets.keys():key.data[i].co=basis.data[i].co+inv@Vector((0,offsets.get(i,0)*.000001,0))
            previous=set(offsets)
            body.update_tag(refresh={'DATA'})
            bpy.context.view_layer.update()
            out,ts,ids,fs,T=mesh_eval(body)
            new=sorted(overlap(T,ids)-base_pairs)
            closure=mouth_stats(T,origin)
            missing=[ray for q in closure.values() for ray in q['guarded_direct_rays']]
            closure_history.append({'step':step,'failed_rays':len(missing)})
            if not missing:break
            implicated={i for r in missing for i in r['source_vertices']}
            fresh=implicated-shield
            if not fresh or step==8:break
            for i in implicated:offsets.pop(i,None)
            shield|=implicated
        profile={}
        for xx in (0,.007,.014,.021,-.007,-.014,-.021):
            z=locus(xx)
            profile[str(xx)]={str(mm):1000*(front(T,xx,z+mm*.001).y-front(origin,xx,z+mm*.001).y)
                        for mm in (-12,-8,-4,-2,0,2,4,6,8) if front(T,xx,z+mm*.001) is not None and front(origin,xx,z+mm*.001) is not None}
        row={'gain':gain,'native_controllers':len(offsets),'new_triangle_overlap_pairs':new,'mouth_closure':closure,'fixed_profile_y_shift_mm':profile,'preserved_closure_control_ids':sorted(shield),'closure_iteration_history':closure_history}
        if not new and all(d['new_deep_opening_samples']==0 for d in closure.values()) and not chosen:
            row['native_world_offsets_um']={i:[0,v,0] for i,v in offsets.items()}
            row['clay']=bt.render_standard_views(scene,diagnostic_render_dir,'sculpted_pair_preserved_seal',views=['face_front','face_side','face_three_quarter'],res=(480,600),samples=8,
                         focus_boxes=bc.face_focus_boxes(scene),use_gpu=True,mode='clay',verify_framing=True,comparison_bounds=frame)['renders']
            chosen=True
        rows.append(row)
finally:
    body.shape_key_remove(key)
    bpy.context.view_layer.update()
with open(report_path,'x') as f:json.dump({'measured_closed_line_by_x_mm':[[1000*i*pitch,1000*locus(i*pitch)] for i in range(-42,43)],'trials':rows},f,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'rendered':chosen}))
