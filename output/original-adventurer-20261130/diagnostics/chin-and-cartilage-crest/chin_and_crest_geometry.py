from math import atan2,cos,sin,pi,hypot,exp
from statistics import median

def blend(x,a,b):
    t=max(0.,min(1.,(x-a)/(b-a)))
    return t*t*(3-2*t)
def window(x,a,b,c,d):return blend(x,a,b)*(1-blend(x,c,d))
def ray(T,x,z):
    return T.ray_cast(Vector((x,-.215,z)),Vector((0,1,0)),.33)[0]
# Signed forward displacement is read from depth-corrected profile tracks.
# Millimetre stations are placed on the present native Tarin Vey face.
nose_track=(
   (1613,0.),(1617,.82),(1622,1.15),(1627,.36),(1634,-.08),
   (1640,-.28),(1644,-1.84),(1646,-2.43),(1648,-1.72),(1650,-.58),
   (1653,-.18),(1657,0.))
mouth_track=(
   (1538,0.),(1544,-.40),(1549,-1.20),(1553,-2.48),(1557,-3.36),(1561,-4.25),
   (1565,-4.00),(1569,-3.10),(1572,-.88),(1575,1.42),(1577,1.78),
   (1579,.52),(1580,0.),(1589,0.),(1592,.40),(1597,.12),(1601,0.))

def sampled_track(stations,z):
    if not stations[0][0]<z<stations[-1][0]:return 0.
    def slope(index):
        if index in (0,len(stations)-1):return 0.
        a,b,c=stations[index-1:index+2]
        u=(b[1]-a[1])/(b[0]-a[0]);v=(c[1]-b[1])/(c[0]-b[0])
        return (2*u*v/(u+v)) if u*v>0. else 0.
    for i,(a,b) in enumerate(zip(stations,stations[1:])):
        x,y=a;xx,yy=b
        if z>xx:continue
        length=xx-x
        t=(z-x)/length
        m,n=slope(i),slope(i+1)
        return (2*t**3-3*t*t+1)*y+(t**3-2*t*t+t)*length*m+(-2*t**3+3*t*t)*yy+(t**3-t*t)*length*n
    return 0.

settings={
 'strong_chin_and_local_bridge':(1.,1.15,.94),
 'subtle_chin_rebalance':(.85,.92,.90),
 'sculpted_local_crest':(1.16,1.06,1.09),
}
support={}
for i,q in enumerate(p):
    x,y,z=(m*1000 for m in q)
    a=abs(x)
    if not (1538<z<1667 and a<64 and -98<y<-34):continue
    point=ray(origin,q.x,q.z)
    if point is None:continue
    d=abs(y-point.y*1000)
    face=1-blend(d,.47,3.6)
    if face<=0:continue
    support[i]=(a,y,z,face)
assert len(support)>480,len(support)

def build(conf):
    nose,labio,cheek=conf
    result={}
    for i,(x,y,z,seen) in support.items():
        crest=(1-blend(x,3.2,11.5))*sampled_track(nose_track,z)*nose
        alar_protection=blend(z,1619.3,1631.5) if x>7.3 else 1.
        apex=crest*alar_protection
        mentum=sampled_track(mouth_track,z)*(1-blend(x,13.3,35.7))*labio
        locked_mouth=window(z,1578.3,1580.0,1589.45,1591.55)*(1-blend(x,26,33))
        mentum*=1-locked_mouth
        cupid=window(x,2.3,4.8,8.9,13.9)*window(z,1584.65,1587.1,1588.7,1592.75)
        central_upper=(1-blend(x,2.8,6.9))*window(z,1584.65,1586.8,1588.8,1592.2)
        mentum+=labio*(1.17*central_upper-1.18*cupid)
        brow_guard=1-blend(z,1636.5,1647.3)
        malar_peak=window(x,26,33,43,55)*window(z,1619,1627,1635,1649)*brow_guard
        temple_shoulder=window(x,44,50,57,64)*window(z,1614,1621,1637,1650)
        inner_cheek=window(x,17,26,41,52)*window(z,1599,1609,1618,1627)
        lift_cheek=.78*temple_shoulder+.52*inner_cheek
        face=cheek*(-1.48*malar_peak+lift_cheek)*seen
        delta=(seen*(apex+mentum)+face)*(.001)
        if abs(delta)>1e-6:result[i]=delta
    return result
raw={k:build(v) for k,v in settings.items()}
domain=set().union(*(v.keys() for v in raw.values()))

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
    edges=[(a,b,(p[a]-p[b]).length*.37) for a,b in adj]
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
            if m>.49:continue
            for i,v in ws:x[i]+=v*(.49-m)/den
    return {i:Vector((0,d,0)) for i,d in x.items()}
fields={k:relax(v) for k,v in raw.items()}

basis=body.data.shape_keys.reference_key
key=body.shape_key_add(name='TMP_MidfaceReliefAndProfile',from_mix=False)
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

w=json.load(open(mouth_baseline_file))[checkpoint]['mouth_absolute_closure']['absolute_local_lattice']
assert w['sample_count']==437 and not w['missing'] and not w['deep']
direction=Vector((0,.994,.109)).normalized()
cam=Vector((0,-.076,1.5821))-direction*.14
right=direction.cross(Vector((0,0,1))).normalized()
vertical=right.cross(direction).normalized()
oral=[]
for row in w['rays_by_position']:
    x,z=row['screen_xz_mm']
    oral.append(cam+right*(.001*x)+vertical*(.001*z))

def probe(T):
    rows={}
    for label,x,zs in (
         ('dorsal_midline',0,(1613,1616,1620,1623,1627,1630,1634,1638,1642,1645,1648,1651,1655,1660,1664)),
         ('labiomental_midline',0,(1553,1558,1562,1565,1568,1571,1574,1576,1578,1580,1582.5,1584,1587,1595)),
         ('alar_left',14,(1610,1614,1618,1621,1625,1629)),('alar_right',-14,(1610,1614,1618,1621,1625,1629)),
         ('malar_left',39,(1612,1618,1625,1632,1638,1646)),('malar_right',-39,(1612,1618,1625,1632,1638,1646)),
         ('cheek_temple_left',53,(1612,1618,1625,1632,1638,1646)),
         ('cheek_temple_right',-53,(1612,1618,1625,1632,1638,1646))):
        s={}
        for z in zs:
            q=ray(T,x*.001,z*.001)
            if q is not None:s[str(z)]=round(q.y*1000,5)
        rows[label]=s
    return rows

def skin_area(tree):
    regions={}
    for s in (-1,1):
        eye=scene.objects['SM_Eye_Seated_'+('L' if s>0 else 'R')]
        globe=mesh_eval(eye)[-1]
        for label,o in (('front',(0,-.907,.0043)),('near',(s*.598,-.671,.00864)),('far',(-s*.598,-.671,.00864))):
            loc=Vector(o)+Vector((0,.0082664,1.6404354))
            fs=-Vector(o).normalized()
            horiz=fs.cross(Vector((0,0,1))).normalized()
            v=horiz.cross(fs).normalized()
            q=Vector((s*.032,-.053,1.6555))-loc
            q*=q.length/q.dot(fs)
            count=0
            for i,j in product(range(-75,76),range(-46,47)):
                u=(q+horiz*i*.00031+v*j*.00031).normalized()
                od=globe.ray_cast(loc,u,1.2)[3]
                if od is None:continue
                sd=tree.ray_cast(loc,u,1.2)[3]
                if sd is None or od+.000012<sd:count+=1
            regions[str(s)+'/'+label]=count*.31**2
    return regions

baseline=probe(origin)
vis0=skin_area(origin)
accepted=[];trials=[]

try:
    for profile,field in fields.items():
        for gain in (1.,.82,.67):
            exact={i:u*gain for i,u in field.items()}
            constraints=[];seen=set()
            for iteration in range(10):
                exact={i:Vector((0,round(u.y*1e6)*1e-6,0)) for i,u in exact.items()}
                nxt=apply(exact)
                q,tt,ids,ff,T=nxt
                new=overlaps(T,ids)-initial
                if not new:break
                rules=constraints_for(new-seen,nxt)
                if not rules:break
                constraints.extend(rules);seen|=new
                exact=required_corrections(exact,constraints)
            oral_depth=[T.ray_cast(o,direction,.24)[3] for o in oral]
            bad=sum(d is None or d>.161 for d in oral_depth)
            cr=probe(T)
            k=min((q[tri[i][1]]-q[tri[i][0]]).cross(q[tri[i][2]]-q[tri[i][0]]).length/v.length for i,v in normal_before.items())
            n=min((q[tri[i][1]]-q[tri[i][0]]).cross(q[tri[i][2]]-q[tri[i][0]]).normalized().dot(v.normalized()) for i,v in normal_before.items())
            ds={k:{z:round(y-baseline[k][z],5) for z,y in row.items() if z in baseline[k]} for k,row in cr.items()}
            total_trials={'profile':profile,'gain':gain,'new_face_pairs':sorted(new),'failed_mouth_rays':bad,
                          'normal_dot':n,'minimum_area_ratio':k,'profile_delta_mm':ds,'contact_rules':len(constraints)}
            trials.append(total_trials)
            if not new and not bad and n>=.38 and k>=.54:
                bridge=cr['dorsal_midline']
                weight=(1645-1638)/(1651-1638)
                local_crest=(bridge['1638']*(1-weight)+bridge['1651']*weight)-bridge['1645']
                chin=cr['labiomental_midline']
                lower_lip_to_chin_step=chin['1558']-chin['1576']
                shoulder=chin['1568']-chin['1576']
                total_trials.update({'bridge_crest_chord_depth_mm':local_crest,
                    'lower_lip_to_chin_step_mm':lower_lip_to_chin_step,'lower_lip_to_notch_step_mm':shoulder})
                movement=local_crest+.21*(15-lower_lip_to_chin_step)
                accepted.append((movement,total_trials,exact))
    frames=[];used=set()
    frame={'min':[-.537,-.2685,0],'max':[.537,.2685,1.79],'center':[0,0,.895],'size':[1.074,.537,1.79]}
    for _,row,field in sorted(accepted,key=lambda i:i[0],reverse=True):
        name=row['profile']
        if name in used:continue
        used.add(name)
        *_,T=apply(field)
        vis=skin_area(T)
        near_retention=min(vis[k]/v for k,v in vis0.items() if 'far' not in k)
        far_retention=min(vis[k]/v for k,v in vis0.items() if 'far' in k)
        row['observed_near_aperture_retention']=near_retention
        row['observed_far_aperture_retention']=far_retention
        if near_retention<.95 or far_retention<.90:continue
        clay=bt.render_standard_views(scene,diagnostic_render_dir,name,views=['face_front','face_side','face_three_quarter'],
                res=(480,600),samples=8,focus_boxes=bc.face_focus_boxes(scene),use_gpu=True,mode='clay',
                verify_framing=True,comparison_bounds=frame)['renders']
        material=bt.render_standard_views(scene,diagnostic_render_dir,name+'_material',views=['face_front','face_three_quarter'],
                res=(480,600),samples=8,focus_boxes=bc.face_focus_boxes(scene),use_gpu=True,mode='lookdev',
                verify_framing=True,comparison_bounds=frame)['renders']
        frames.append({**row,'native_aperture_area_mm2':vis,'clay':clay,'material':material,
           'body_world_offsets_um':{i:[0,round(u.y*1e6),0] for i,u in field.items() if abs(u.y)>.5e-6}})
        if len(frames)==2:break
    with open(report_path,'x') as file:
        json.dump({'baseline_closed_rays':len(oral),'baseline_aperture_area_mm2':vis0,
                   'baseline_station_values_mm':baseline,'trials':trials,'rendered':frames},file,separators=(',',':'))
finally:
    body.shape_key_remove(key)
    bpy.context.view_layer.update()
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'rendered':len(frames)}))
