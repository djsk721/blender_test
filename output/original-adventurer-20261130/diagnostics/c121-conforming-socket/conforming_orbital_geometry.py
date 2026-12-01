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
settings={
    'graduated_orbital_plane':(2.42,.90,1.0,1.0),
    'deep_lateral_arc':(2.71,1.28,1.07,1.14),
    'short_posterior_fit':(1.93,.78,1.12,1.18),
    'full_tissue_turn':(2.24,1.05,1.32,1.34),
}
def eye_field(config,side,gain):
    posterior,side_relief,upper,lower=config
    row=optics[side]
    pole=row[0][832]
    result={}
    for i,q in enumerate(row[0]):
        # The temporal side of each globe should roll into the face sooner while
        # the centre and amber iris retain the original lens profile.
        temporal=blend(side*(q.x-pole.x),.0051,.0137)
        forward=1-blend(q.y-pole.y,.0037,.0196)
        roll=temporal*forward
        result[i]=round(gain*(posterior+side_relief*roll)*1000)*1e-6
    return result

support={}
for i,q in enumerate(p):
    x,y,z=q
    ax=abs(x)
    side=1 if x>0 else -1
    if not (.011<ax<.064 and -.084<y<-.028 and 1.630<z<1.684):continue
    t=atan2((z-zmid)/zr,(ax-xmid)/xr)
    d=(hypot((z-zmid)/zr,(ax-xmid)/xr)-boundary(side,t))*hypot(xr*cos(t),zr*sin(t))
    if not -.0061<d<.014:continue
    front=ray(origin,x,z)
    if front is None:continue
    globe=ray(optics[side][-1],x,z)
    surface=1-blend(abs(y-front.y),.00038,.0036)
    against=1-blend(abs(y-globe.y),.0017,.0081) if globe is not None else 0.
    weight=max(surface,.70*against)
    if weight<.007:continue
    for ob in accessories:
        _,_,_,sep=ob.find_nearest(q,.0049)
        if sep is not None:weight*=blend(sep,.00112,.0049)
    if weight>.007:support[i]=(side,t,d,weight,surface,front,globe)
assert len(support)>350,len(support)

def g(d,c,w):return exp(-.5*((d-c)/w)**2)

def build(conf):
    posterior,side_relief,upper_twist,lower_twist=conf
    result={}
    for i,(side,t,d,w,front,f,globe) in support.items():
        vertical=sin(t)
        upper=blend(vertical,.12,.86)
        lower=blend(-vertical,.10,.82)
        temporal=(1-blend(abs(vertical),.15,.69))*blend(cos(t),.18,.90)
        x,y,z=p[i]
        # Retain a shallow inner return and separately shape the front crest
        # and the concave transition just beyond it. The original eye spacing
        # and XZ anatomical margins are untouched.
        recess=posterior*.001*window(d,-.0061,-.0027,.0001,.0046)*(.44+.43*(1-front))
        upper_form=(-.0018*g(d,.00167,.00107)+.0026*g(d,.00475,.00157)
                    -.00055*g(d,.00863,.00172))*upper*upper_twist
        lower_form=(-.00157*g(d,.00148,.00125)+.00095*g(d,.00435,.00179)
                    -.00055*g(d,.00824,.00255))*lower*lower_twist
        terminal=(-.00114*g(d,.00100,.00155)-.00045*g(d,.00517,.00245))*temporal
        exact=(recess+upper_form+lower_form+terminal)*w*window(d,-.0061,-.0046,.011,.014)
        if globe is not None and front>.46 and d>.00025 and d<.0029:
            # Local lid thickness must be measured against the current optical
            # surface, including its changing temporal curvature.
            pole=optics[side][0][832]
            sclera=blend(side*(x-pole.x),.0051,.0137)*(1-blend(globe.y-pole.y,.0037,.0196))
            target=globe.y+.001*(posterior+side_relief*sclera)
            minimum=.00045+.00057*upper+.00043*lower
            seating=max(-.00335,min(.00225,target-y-minimum))
            alpha=.47*window(d,0,.00058,.00193,.0029)*w*front
            exact=exact*(1-alpha)+alpha*seating
        if abs(exact)>1e-6:result[i]=exact
    return result
raw={k:build(v) for k,v in settings.items()}
domain=set().union(*(v.keys() for v in raw.values()))
domain|={i for i,q in enumerate(p) if .013<abs(q.x)<.054 and -.074<q.y<-.032 and 1.641<q.z<1.668}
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

keys={}
for ob in [body,*eyes.values()]:
    ref=ob.data.shape_keys.reference_key
    key=ob.shape_key_add(name='TMP_ConformingSocketAndTemporalSclera',from_mix=False)
    key.relative_key=ref
    for i,q in enumerate(ref.data):key.data[i].co=q.co
    key.value=1.
    keys[ob.name]=(ref,key,ob.matrix_world.to_3x3().inverted())

def apply(field,optical):
    ref,key,inv=keys[body.name]
    for i in domain:key.data[i].co=ref.data[i].co+inv@field[i]
    body.update_tag(refresh={'DATA'})
    for side,ob in eyes.items():
        ref,key,inv=keys[ob.name]
        axis=inv@Vector((0,1,0))
        for i,base in enumerate(ref.data):key.data[i].co=base.co+axis*optical[side][i]
        ob.update_tag(refresh={'DATA'})
    bpy.context.view_layer.update()
    return mesh_eval(body),{s:mesh_eval(o) for s,o in eyes.items()}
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

def section_field(T, optical):
    rows={}
    for side,eye in optical.items():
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

baseline_sections=section_field(origin,optics)

def delta_sectors(value):
    output={}
    for band,lanes in value.items():
        output[band]={}
        for off,samples in lanes.items():
            source={s['angle']:s['skin_y_mm'] for s in baseline_sections[band][off]}
            diff=[s['skin_y_mm']-source[s['angle']] for s in samples if s['angle'] in source]
            if diff: output[band][off]=round(median(diff),5)
    return output

def optic_health(s,coords):
    p0=optics[s][0]
    worst_dot=1.0
    worst_area=1.0
    for a,b,c in optics[s][1]:
        u=(p0[b]-p0[a]).cross(p0[c]-p0[a])
        v=(coords[b]-coords[a]).cross(coords[c]-coords[a])
        if u.length>1e-11:
            worst_area=min(worst_area,v.length/u.length)
            worst_dot=min(worst_dot,u.normalized().dot(v.normalized()))
    return worst_dot,worst_area

trials=[]
ranked=[]
renders=[]
frame={'min':[-.537,-.2685,0],'max':[.537,.2685,1.79],'center':[0,0,.895],'size':[1.074,.537,1.79]}
try:
    for name,field in fields.items():
        for gain in (1.,.86,.73):
            optical={s:eye_field(settings[name],s,gain) for s in eyes}
            exact={i:u*gain for i,u in field.items()}
            constraints=[]; encountered=set(); steps=[]
            for sweep in range(9):
                exact={i:Vector((0,round(v.y*1e6)*1e-6,0)) for i,v in exact.items()}
                skin,eyes_after=apply(exact,optical)
                q,tt,ids,ff,T=skin
                trial_contacts=overlaps(T,ids)-initial
                if not trial_contacts:break
                steps.append(len(trial_contacts))
                rules=constraints_for(trial_contacts-encountered,skin)
                if not rules:break
                constraints.extend(rules);encountered|=trial_contacts
                exact=required_corrections(exact,constraints)
            assert ff==faces
            visions=seen(T,{s:v[-1] for s,v in eyes_after.items()})
            far=min(visions[k]['area_mm2'] for k in ('1/far','-1/far'))
            front=min(visions[k]['area_mm2']/base_opt[k]['area_mm2'] for k in ('1/front','-1/front','1/near','-1/near'))
            islands=max(sum(v['detached_areas_mm2']) for v in visions.values())
            side_gain={s:base_opt[s+'/side']['area_mm2']-visions[s+'/side']['area_mm2'] for s in ('1','-1')}
            crossed=sorted(trial_contacts)
            body_normals={}
            for i,a0 in normal_before.items():
                a,b,c=(q[j] for j in tri[i])
                body_normals[i]=(b-a).cross(c-a)
            dot=min(u.normalized().dot(normal_before[i].normalized()) for i,u in body_normals.items())
            area=min(u.length/normal_before[i].length for i,u in body_normals.items())
            health={str(s):optic_health(s,ev[0]) for s,ev in eyes_after.items()}
            f=section_field(T,eyes_after)
            row={'profile':name,'gain':gain,'centre_translation_mm':optical[1][832]*1000,
                 'orbit_skin_layer_rules':len(constraints),'contact_counts_by_sweep':steps,
                 'nonadjacent_body_pairs_added':crossed,'smallest_body_normal_dot':dot,'smallest_body_area_ratio':area,
                 'optical_shell_health':health,'new_profile_exposure_reduction_mm2':side_gain,'far_visible_area_mm2':far,
                 'minimum_front_and_near_ratio':front,'maximum_detached_globe_area_mm2':islands,'globe_views':visions,
                 'skin_depth_difference_mm':delta_sectors(f),'actual_contact_sections':f}
            trials.append(row)
            if not crossed and area>=.48 and dot>=.35 and far>=88 and front>=.88 and islands<.085 and min(min(x) for x in health.values())>.72:
                metric=min(side_gain.values())+.17*(far-88)
                ranked.append((metric,row,exact,optical))
    choices=set()
    for _,row,field,optic in sorted(ranked,key=lambda x:x[0],reverse=True):
        name=row['profile']
        if name in choices:continue
        choices.add(name)
        apply(field,optic)
        clay=bt.render_standard_views(scene,diagnostic_render_dir,name,views=['face_front','face_side','face_three_quarter'],
                res=(480,600),samples=8,focus_boxes=bc.face_focus_boxes(scene),use_gpu=True,mode='clay',
                verify_framing=True,comparison_bounds=frame)['renders']
        material=bt.render_standard_views(scene,diagnostic_render_dir,name+'_material',views=['face_front','face_side','face_three_quarter'],
                res=(480,600),samples=8,focus_boxes=bc.face_focus_boxes(scene),use_gpu=True,mode='lookdev',
                verify_framing=True,comparison_bounds=frame)['renders']
        renders.append({**row,'clay':clay,'material':material,
            'native_body_offsets_um':{i:[0,round(v.y*1e6),0] for i,v in field.items() if abs(v.y)>5e-7},
            'native_optical_offsets_um':{str(s):{i:[0,round(u*1e6),0] for i,u in data.items()} for s,data in optic.items()}})
        if len(renders)==2:break
    with open(report_path,'x') as handle:
        json.dump({'source_globe_views':base_opt,'baseline_contacts':baseline_sections,'eligible_count':len(ranked),
            'trials':trials,'rendered':renders},handle,separators=(',',':'))
finally:
    for ob in [body,*eyes.values()]:ob.shape_key_remove(keys[ob.name][1])
    bpy.context.view_layer.update()
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'rendered':len(renders)}))
