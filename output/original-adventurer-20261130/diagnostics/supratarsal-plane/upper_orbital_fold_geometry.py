from math import atan2,cos,sin,pi,hypot,exp
from statistics import median

def blend(x,a,b):
    t=max(0.,min(1.,(x-a)/(b-a)))
    return t*t*(3-2*t)
def window(x,a,b,c,d):return blend(x,a,b)*(1-blend(x,c,d))
def ray(T,x,z):
    return T.ray_cast(Vector((x,-.215,z)),Vector((0,1,0)),.33)[0]
eyes={s:scene.objects['SM_Eye_Seated_'+side] for s,side in ((1,'L'),(-1,'R'))}
optics={s:mesh_eval(o) for s,o in eyes.items()}
accessories=[mesh_eval(o)[-1] for o in scene.objects if o.type=='MESH' and o.name.startswith(('SM_Brow_','SM_Lash_'))]
xmid=.0324
zmid=1.6549
xr=.0152
zr=.0056
polar={}
for s,row in optics.items():
    G=row[-1]
    nodes=[]
    for i in range(128):
        t=i*pi/64
        dx=xr*cos(t);dz=zr*sin(t)
        lo,hi=0.,1.72
        for k in range(24):
            q=(lo+hi)*.5
            x=s*(xmid+dx*q)
            z=zmid+dz*q
            a,b=ray(origin,x,z),ray(G,x,z)
            if b is not None and (a is None or b.y+.000014<a.y):lo=q
            else:hi=q
        nodes.append((lo+hi)*.5)
    polar[s]=[median(nodes[(i+j)%128] for j in range(-2,3)) for i in range(128)]

def boundary(s,angle):
    t=(angle%(2*pi))*64/pi
    r=int(t)
    f=t-r
    return polar[s][r]*(1-f)+polar[s][(r+1)%128]*f
support={}
for i,q in enumerate(p):
    x,y,z=q
    side=1 if x>0 else -1
    ax=abs(x)
    if not (.011<ax<.059 and -.100<y<-.030 and 1.653<z<1.691):continue
    theta=atan2((z-zmid)/zr,(ax-xmid)/xr)
    ridge=sin(theta)
    if ridge<.155:continue
    dr=(hypot((z-zmid)/zr,(ax-xmid)/xr)-boundary(side,theta))*hypot(xr*cos(theta),zr*sin(theta))
    if not .0003<dr<.0193:continue
    tissue=ray(origin,x,z)
    if tissue is None:continue
    w=(1-blend(abs(y-tissue.y),.00037,.0033))*blend(ridge,.17,.84)
    for brow in accessories:
        _,_,_,sq=brow.find_nearest(q,.0034)
        if sq is not None:w*=blend(sq,.00115,.0034)
    if w>.006:support[i]=(theta,dr,w)
assert len(support)>90,len(support)

settings={
  'deep_supratarsal_plane':(3.25,.00162,1.20,.00030),
  'continuous_brow_and_lid':(2.64,.00178,1.64,.00042),
  'quiet_upper_plane':(2.32,.00155,.73,.00026),
}
def gauss(r,center,width):
    return exp(-.5*((r-center)/width)**2)
def build(conf):
    hood,fold_width,slope,turn_forward=conf
    f={}
    for i,(t,d,weight) in support.items():
        look=weight*window(d,.00028,.00125,.0102,.0193)
        soft_center=.00350+.00069*abs(cos(t))
        cut=.001*hood*gauss(d,soft_center,fold_width)
        continue_plane=.001*slope*gauss(d,.00790,.00265)
        lid_roll=-turn_forward*gauss(d,.00122,.00074)
        delta=(cut+continue_plane+lid_roll)*look
        if abs(delta)>1e-6:f[i]=delta
    return f
raw={k:build(v) for k,v in settings.items()}
domain=set().union(*(v.keys() for v in raw.values()))
domain|={i for i,q in enumerate(p) if .013<abs(q.x)<.058 and -.093<q.y<-.032 and 1.651<q.z<1.683}
zero=Vector((0,0,0))
y_axis=Vector((0,1,0))
scope={i for i,t in enumerate(tri) if set(t)&domain}
adj=sorted({tuple(sorted((f[i-1],j))) for f in faces for i,j in enumerate(f) if j in domain or f[i-1] in domain})
signed=[]
normal_before={}
for i in scope:
    tr=tri[i]
    a,b,c=(p[j] for j in tr)
    u,v=b-a,c-a
    n=u.cross(v)
    if n.length<1e-10:continue
    normal_before[i]=n
    aa=y_axis.cross(v).dot(n)/n.length_squared
    bb=u.cross(y_axis).dot(n)/n.length_squared
    w=[(j,coef) for j,coef in zip(tr,(-aa-bb,aa,bb)) if abs(coef)>1e-12 and j in domain]
    den=sum(c*c for j,c in w)
    if den>1e-11:signed.append((w,den))
def relax(field):
    x={i:field.get(i,0.) for i in domain}
    edges=[(a,b,(p[a]-p[b]).length*.31) for a,b in adj]
    for k in range(60):
        for a,b,cap in edges if k%2==0 else reversed(edges):
            d=x.get(b,0.)-x.get(a,0.)
            if abs(d)<cap+2e-8:continue
            c=d-(cap if d>0 else -cap)
            if a in x and b in x:x[a]+=.5*c;x[b]-=.5*c
            elif a in x:x[a]+=c
            else:x[b]-=c
        for ws,den in signed if k%2==0 else reversed(signed):
            m=1+sum(v*x[i] for i,v in ws)
            if m>.57:continue
            for i,v in ws:x[i]+=v*(.57-m)/den
    return {i:Vector((0,d,0)) for i,d in x.items()}
fields={k:relax(v) for k,v in raw.items()}

basis=body.data.shape_keys.reference_key
key=body.shape_key_add(name='TMP_ContiguousSupratarsalPlane',from_mix=False)
key.relative_key=basis
inv=body.matrix_world.to_3x3().inverted()
for i,b in enumerate(basis.data):key.data[i].co=b.co
key.value=1.0

def apply(field):
    for i in domain:key.data[i].co=basis.data[i].co+inv@field.get(i,zero)
    body.update_tag(refresh={'DATA'})
    bpy.context.view_layer.update()
    return mesh_eval(body)
active={tri_ids[i] for i in scope}
fsets=[set(f) for f in faces]
def overlaps(T,ids):
    return {tuple(sorted((ids[a],ids[b]))) for a,b in T.overlap(T) if ids[a]!=ids[b]
             and (ids[a] in active or ids[b] in active) and fsets[ids[a]].isdisjoint(fsets[ids[b]])}
initial=overlaps(origin,tri_ids)

focus=Vector((0,.008266426623,1.640435379744))
cameras={}
for s in eyes:
    for label,o in (('front',(0,-.906681132317,.004317529202)),('near',(s*.598409547329,-.670944037914,.008635058403)),
           ('far',(-s*.598409547329,-.670944037914,.008635058403)),('side',(s*.906681132317,0,.004317529202))):
        cam=focus+Vector(o)
        fs=-Vector(o).normalized()
        h=fs.cross(Vector((0,0,1))).normalized()
        v=h.cross(fs).normalized()
        q=Vector((s*.032,-.055,1.6555))-cam
        q*=q.length/q.dot(fs)
        rays=[(i,j,(q+h*i*.00028+v*j*.00028).normalized()) for i in range(-78,79) for j in range(-48,49)]
        cameras[s,label]=(cam,rays)
def seen(body,views):
    output={}
    for (s,l),(c,rays) in cameras.items():
        g=views[s]
        mask=set()
        world={}
        for i,j,ray in rays:
            px,n,f,e=g.ray_cast(c,ray,1.2)
            if px is None:continue
            d=body.ray_cast(c,ray,1.2)[3]
            if d is None or e+.00001<d:mask.add((i,j));world[i,j]=px
        regions=[]
        while mask:
            keys=[mask.pop()]
            for i,j in keys:
                for k in ((i+1,j),(i-1,j),(i,j+1),(i,j-1)):
                    if k in mask:
                        mask.remove(k)
                        keys.append(k)
            regions.append(keys)
        regions.sort(key=len,reverse=True)
        span=[world[k].x*1000 for k in regions[0]] if regions else []
        output[str(s)+'/'+l]={'area_mm2':len(span)*.28**2,'width_mm':max(span)-min(span) if len(span)>1 else 0.,
                'detached_areas_mm2':[len(r)*.28**2 for r in regions[1:]]}
    return output
base_opt=seen(origin,{s:p[-1] for s,p in optics.items()})
def cross2(a,b):
    return a[0]*b[1]-a[1]*b[0]
def sub(a,b):return a[0]-b[0],a[1]-b[1]
def globe_plane(i):
    q=p[i]
    return q.x*1000,q.z*1000

def clip2(seed, edges2):
    area=cross2(sub(edges2[1],edges2[0]),sub(edges2[2],edges2[0]))
    if abs(area)<.0000008:return []
    orientation=1 if area>0 else -1
    poly=list(seed)
    for u,v in zip(edges2,edges2[1:]+edges2[:1]):
        if not poly:break
        target=[]
        e=sub(v,u)
        a=poly[-1]
        pr=orientation*cross2(e,sub(a,u))
        for b in poly:
            now=orientation*cross2(e,sub(b,u))
            if (pr>=-1e-9)!=(now>=-1e-9):
                t=pr/(pr-now) if abs(pr-now)>1e-15 else .5
                target.append((a[0]+t*(b[0]-a[0]),a[1]+t*(b[1]-a[1])))
            if now>=-1e-9:target.append(b)
            a,pr=b,now
        poly=target
    return poly

def bary(q,shape):
    s=sub(shape[1],shape[0])
    t=sub(shape[2],shape[0])
    m=sub(q,shape[0])
    n=cross2(s,t)
    if abs(n)<.0000008:return None
    b=cross2(m,t)/n
    c=cross2(s,m)/n
    return 1-b-c,b,c

original_faces={}
for i,t in zip(tri_ids,tri):
    original_faces.setdefault(i,set()).add(t)

def constraints_for(pairs,work):
    sources={}
    for i,t in zip(work[2],work[1]):
        sources.setdefault(i,set()).add(t)
    ws=[]
    for a,b in pairs:
        aa=sources[a]|original_faces[a]
        bb=sources[b]|original_faces[b]
        for ta in sorted(aa):
            for tb in sorted(bb):
                A=[globe_plane(i) for i in ta]
                B=[globe_plane(i) for i in tb]
                region=clip2(A,B)
                if len(region)<3:continue
                weights=[]
                d0=[]
                for s in region:
                    v1=bary(s,A)
                    v2=bary(s,B)
                    if v1 is None or v2 is None:continue
                    w={}
                    for i,d in zip(ta,v1):
                        w[i]=w.get(i,0.)+d
                    for i,d in zip(tb,v2):
                        w[i]=w.get(i,0.)-d
                    scale=sum(p[i].y*val for i,val in w.items())
                    d0.append(scale)
                    weights.append(w)
                if not d0:continue
                if min(d0)<-2e-7 and max(d0)>2e-7:continue
                sign=1 if median(d0)>0 else -1
                for weight,depth in zip(weights,d0):
                    x={i:sign*c for i,c in weight.items() if i in domain and abs(c)>1e-10}
                    norm=sum(c*c for c in x.values())
                    if norm<1e-13:continue
                    desired=min(.000028,max(8e-8,abs(depth)*.76))
                    ws.append((x,desired-sign*depth,norm))
    return ws

def required_corrections(field, constraints):
    y={i:u.y for i,u in field.items()}
    for loop in range(82):
        error=0.
        for ws,minval,norm in constraints if loop%2==0 else reversed(constraints):
            residual=minval-sum(y.get(i,0.)*w for i,w in ws.items())
            if residual<=3e-8:continue
            for i,w in ws.items():y[i]+=residual/norm*w
            error=max(error,residual)
        if loop%10==0 and error<1.2e-7:break
    return {i:Vector((0,u,0)) for i,u in y.items()}

def section_field(T):
    rows={}
    for side,eye in optics.items():
        G=eye[-1]
        for label,angles in (('lower_arc',(222,242,262,282,302,322)),
              ('upper_arc',(45,65,85,105,125,145)),('outer_canthus',(-16,0,16)),
              ('inner_canthus',(164,180,196))):
            lanes={}
            for off in (0,.40,.86,1.38,1.85,2.4,3.2,4.25,5.6,7.4):
                zz=[]
                for deg in angles:
                    t=deg*pi/180
                    dx=xr*cos(t);dz=zr*sin(t); span=hypot(dx,dz)
                    q=boundary(side,t)+off*.001/span
                    x=side*(xmid+dx*q);z=zmid+dz*q
                    tissue,optic=ray(T,x,z),ray(G,x,z)
                    if tissue is None:continue
                    zz.append({'angle':deg,'skin_y_mm':round(tissue.y*1000,5),
                               'lens_y_mm':round(optic.y*1000,5) if optic is not None else None,
                               'gap_mm':round((optic.y-tissue.y)*1000,5) if optic is not None else None})
                lanes[str(off)]=zz
            rows[str(side)+'/'+label]=lanes
    return rows

baseline_sections=section_field(origin)

def delta_sectors(value):
    output={}
    for band,lanes in value.items():
        output[band]={}
        for off,samples in lanes.items():
            source={s['angle']:s['skin_y_mm'] for s in baseline_sections[band][off]}
            diff=[s['skin_y_mm']-source[s['angle']] for s in samples if s['angle'] in source]
            if diff: output[band][off]=round(median(diff),5)
    return output

def eye_contacts(T,ids):
    return {((side,ids[i],eye[2][j])) for side,eye in optics.items() for i,j in T.overlap(eye[-1]) if ids[i] in active}
base_eye_contacts=eye_contacts(origin,tri_ids)
trials=[]; accepted=[]
views={s:row[-1] for s,row in optics.items()}
frame={'min':[-.537,-.2685,0],'max':[.537,.2685,1.79],'center':[0,0,.895],'size':[1.074,.537,1.79]}
try:
    for name,field in fields.items():
        for gain in (1.,.82,.66):
            # Match the exact quantization used by the Blender production worker.
            exact={i:q*gain for i,q in field.items()}
            constraints=[]; encountered=set(); contact_steps=[]
            for sweep in range(8):
                snapped={i:Vector((0,round(u.y*1e6)*1e-6,0)) for i,u in exact.items()}
                stage=apply(snapped)
                q,tt,ids,ff,T=stage
                body_contacts=overlaps(T,ids)-initial
                if not body_contacts:break
                contact_steps.append(len(body_contacts))
                correction=constraints_for(body_contacts-encountered,stage)
                if not correction:break
                constraints.extend(correction);encountered|=body_contacts
                exact=required_corrections(snapped,constraints)
            assert ff==faces
            m=seen(T,views)
            vis_far=min(m[k]['area_mm2'] for k in ('1/far','-1/far'))
            islands=max(sum(a['detached_areas_mm2']) for a in m.values())
            visible_ratio=min(m[k]['area_mm2']/base_opt[k]['area_mm2'] for k in ('1/front','-1/front','1/near','-1/near'))
            new_eye=eye_contacts(T,ids)-base_eye_contacts
            normals={i:(q[tri[i][1]]-q[tri[i][0]]).cross(q[tri[i][2]]-q[tri[i][0]]) for i in normal_before}
            normal_low=min(before.normalized().dot(normals[i].normalized()) for i,before in normal_before.items())
            area_low=min(normals[i].length/before.length for i,before in normal_before.items())
            sx=section_field(T); delta=delta_sectors(sx)
            lower_shape=min(delta[s+'/upper_arc']['3.2']-delta[s+'/upper_arc']['0'] for s in ('1','-1'))
            # Existing body/eyeball contact is normal at the join. The actual
            # package is judged again with the stricter saved-checkpoint oracle.
            row={'shape':name,'gain':gain,'upper_orbital_fold_recession_mm':lower_shape,'median_visible_depth_delta_mm':delta,
                 'section_rays':sx,'skin_triangle_min_normal_dot':normal_low,'skin_triangle_min_area_ratio':area_low,
                 'new_nonadjacent_skin_pairs':sorted(body_contacts),'new_raw_eye_contact_candidate_count':len(new_eye),
                 'min_far_optic_mm2':vis_far,'max_detached_optic_area_mm2':islands,'min_frontal_or_near_ratio':visible_ratio,
                 'actual_optical_visibility':m,'contact_rule_count':len(constraints),'observed_contact_counts':contact_steps}
            trials.append(row)
            if not body_contacts and visible_ratio>.94 and normal_low>.39 and area_low>.52 and vis_far>95 and islands<.09:
                accepted.append((lower_shape,row,snapped))
    rendered=[]; used=set()
    for _,row,field in sorted(accepted,key=lambda n:n[0],reverse=True):
        name=row['shape']
        if name in used:continue
        used.add(name)
        apply(field)
        clay=bt.render_standard_views(scene,diagnostic_render_dir,name,views=['face_front','face_side','face_three_quarter'],
                res=(480,600),samples=8,focus_boxes=bc.face_focus_boxes(scene),use_gpu=True,mode='clay',
                verify_framing=True,comparison_bounds=frame)['renders']
        material=bt.render_standard_views(scene,diagnostic_render_dir,name+'_material',views=['face_front','face_three_quarter'],
                res=(480,600),samples=8,focus_boxes=bc.face_focus_boxes(scene),use_gpu=True,mode='lookdev',
                verify_framing=True,comparison_bounds=frame)['renders']
        rendered.append({**row,'clay':clay,'material':material,
           'body_world_offsets_um':{i:[0,round(u.y*1e6),0] for i,u in field.items() if abs(u.y)>.5e-6}})
        if len(rendered)==2:break
    with open(report_path,'x') as file:
        json.dump({'scope_vertices':len(domain),'baseline':baseline_sections,'baseline_visibility':base_opt,
                   'trials':trials,'eligible_count':len(accepted),'rendered':rendered},file,separators=(',',':'))
finally:
    body.shape_key_remove(key)
    bpy.context.view_layer.update()
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'rendered':len(rendered)}))
