from math import atan2,cos,sin,pi,hypot,exp
from statistics import median

def blend(x,a,b):
    t=max(0.,min(1.,(x-a)/(b-a)))
    return t*t*(3-2*t)
def window(x,a,b,c,d):return blend(x,a,b)*(1-blend(x,c,d))
def ray(T,x,z):
    return T.ray_cast(Vector((x,-.215,z)),Vector((0,1,0)),.33)[0]
support={}
for i,q in enumerate(p):
    x,y,z=q;ax=abs(x)
    if not (ax<.060 and -.097<y<-.031 and 1.551<z<1.637):continue
    front=ray(origin,x,z)
    if front is None:continue
    skin=1-blend(abs(y-front.y),.00026,.00285)
    if skin>.007:support[i]=(x,y,z,skin)
assert len(support)>480,len(support)

options={
  'soft_split_vermilion':(1.05,.84,.74,.68),
  'defined_cupid_neutral':(1.46,1.15,1.21,1.00),
  'quiet_commissure_turn':(1.12,1.32,1.17,.89),
}
settings=options
def bell(q,c,w):
    return exp(-.5*((q-c)/w)**2)

def build(config):
    bows,wrap,cheek,margin=config
    out={}
    for i,(signed_x,y,z,outer) in support.items():
        x=abs(signed_x)
        crest=window(x,.0019,.0054,.0098,.0174)*window(z,1.5848,1.5878,1.5910,1.5960)
        centre=(1-blend(x,.0028,.0096))*window(z,1.589,1.5918,1.5961,1.6021)
        upper_roll=(1-blend(x,.0092,.0231))*window(z,1.5849,1.5864,1.5901,1.5937)
        lower_roll=(1-blend(x,.012,.0239))*window(z,1.5722,1.5755,1.5789,1.5813)
        labial_crease=(1-blend(x,.010,.025))*window(z,1.565,1.5688,1.5710,1.575)
        closure=window(z,1.5781,1.5806,1.58505,1.5865)*(1-blend(x,.024,.032))
        lip_weight=1-closure
        corner=window(x,.017,.021,.026,.033)*window(z,1.5848,1.5872,1.592,1.598)
        sidefall=window(x,.026,.034,.042,.053)*window(z,1.585,1.602,1.621,1.637)
        muzzle=window(x,.013,.022,.029,.040)*window(z,1.589,1.606,1.621,1.634)
        roll_live=(-.00036*bows*crest+.00067*bows*centre
                  +wrap*(.00068*upper_roll-.00105*lower_roll+.00045*labial_crease)
                  +.00055*margin*corner)*lip_weight
        dz=(.00127*bows*crest-.00046*bows*centre-.00048*wrap*lower_roll+.00028*margin*corner)*lip_weight
        dy=roll_live+(.00087*sidefall-.00058*muzzle)*cheek
        shape=outer*Vector((0,dy,dz))
        if shape.length>8e-7:out[i]=shape
    return out
raw={k:build(v) for k,v in settings.items()}
domain=set().union(*(d.keys() for d in raw.values()))
assert len(domain)>90,len(domain)
edges=sorted({tuple(sorted((f[i-1],j))) for f in faces for i,j in enumerate(f) if f[i-1] in domain or j in domain})
zero=Vector((0,0,0))
def limit(data,cap):
    r={i:v.copy() for i,v in data.items()}
    guards=[(i,j,(p[j]-p[i]).length*cap) for i,j in edges]
    for k in range(44):
        for i,j,b in guards if k%2==0 else reversed(guards):
            diff=r.get(j,zero)-r.get(i,zero)
            length=diff.length
            if length<=b+2e-8:continue
            correction=diff*(1-b/length)
            if i in r and j in r:
                r[i]+=.5*correction
                r[j]-=.5*correction
            elif i in r:r[i]+=correction
            elif j in r:r[j]-=correction
    return r
fields={k:limit(v,.28) for k,v in raw.items()}
basis=body.data.shape_keys.reference_key
key=body.shape_key_add(name='TMP_CupidBowAndVermilion',from_mix=False)
key.relative_key=basis
inv=body.matrix_world.to_3x3().inverted()
for i,b in enumerate(basis.data):key.data[i].co=b.co
key.value=1.0

def apply(field):
    for i in domain:key.data[i].co=basis.data[i].co+inv@field.get(i,zero)
    body.update_tag(refresh={'DATA'})
    bpy.context.view_layer.update()
    return mesh_eval(body)
scope={i for i,t in enumerate(tri) if set(t)&domain}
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
    q=projected_vertices[i]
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

def constraints_for(pairs,work,controls):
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
                baseline=median(d0)
                candidate=median(d+sum(controls.get(i,zero).y*c for i,c in w.items()) for d,w in zip(d0,weights))
                canonical=baseline if abs(baseline)>.000055 else candidate
                sign=1 if canonical>0 else -1
                for weight,depth in zip(weights,d0):
                    x={i:sign*c for i,c in weight.items() if i in domain and abs(c)>1e-10}
                    norm=sum(c*c for c in x.values())
                    if norm<1e-13:continue
                    desired=.000019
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
    return {i:Vector((field[i].x,u,field[i].z)) for i,u in y.items()}


w=json.load(open(mouth_baseline_file))['ckpt_125']['mouth_absolute_closure']['absolute_local_lattice']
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

baseline_profile=probe(origin)
shots=oral
before={i:(p[t[1]]-p[t[0]]).cross(p[t[2]]-p[t[0]]) for i,t in enumerate(tri) if set(t)&domain}
before={i:n for i,n in before.items() if n.length>1e-11}
trials=[];accepted=[];rendered=[]
frame={'min':[-.537,-.2685,0],'max':[.537,.2685,1.79],'center':[0,0,.895],'size':[1.074,.537,1.79]}
def fit_health(coords):
    k={i:(coords[tri[i][1]]-coords[tri[i][0]]).cross(coords[tri[i][2]]-coords[tri[i][0]]) for i in before}
    return min(n.length/before[i].length for i,n in k.items()),min(n.normalized().dot(before[i].normalized()) for i,n in k.items())
try:
    for name,shape in fields.items():
        for g in (1.,.84,.69):
            exact={i:u*g for i,u in shape.items()}
            guards=[]; checked=set()
            for _ in range(8):
                exact={i:Vector(tuple(round(v*1e6)*1e-6 for v in u)) for i,u in exact.items()}
                state=apply(exact)
                q,tt,ii,ff,T=state
                novel=overlaps(T,ii)-initial
                if not novel:break
                projected_vertices=q
                candidates=constraints_for(novel-checked,state,exact)
                if not candidates:break
                guards+=candidates
                checked|=novel
                exact=required_corrections(exact,guards)
            assert ff==faces
            ray_depths=[T.ray_cast(o,direction,.24)[3] for o in shots]
            failed=sum(r is None or r>.161 for r in ray_depths)
            area,dot=fit_health(q)
            moved={i:round(v.length*1000,5) for i,v in exact.items() if v.length>.5e-6}
            score=max((v.z for v in exact.values()),default=0.)*1000
            d=probe(T)
            row={'profile':name,'gain':g,'preserved_mouth_rays':len(shots)-failed,'new_body_pairs':sorted(novel),'fractional_area_minimum':area,
                 'minimum_normal_dot':dot,'max_upper_lip_arc_mm':score,'per_control_motion_count':len(moved),'new_profile_stations':d}
            trials.append(row)
            if not failed and not novel and area>.45 and dot>.41 and score>.43:accepted.append((score,row,exact))
    use=set()
    for _,row,field in sorted(accepted,key=lambda x:x[0],reverse=True):
        name=row['profile']
        if name in use:continue
        use.add(name);apply(field)
        clay=bt.render_standard_views(scene,diagnostic_render_dir,name,views=['face_front','face_side','face_three_quarter'],
            res=(480,600),samples=8,focus_boxes=bc.face_focus_boxes(scene),use_gpu=True,mode='clay',verify_framing=True,comparison_bounds=frame)['renders']
        mat=bt.render_standard_views(scene,diagnostic_render_dir,name+'_material',views=['face_front','face_three_quarter'],
            res=(480,600),samples=8,focus_boxes=bc.face_focus_boxes(scene),use_gpu=True,mode='lookdev',verify_framing=True,comparison_bounds=frame)['renders']
        rendered.append({**row,'clay':clay,'material':mat,
            'body_world_offsets_um':{i:[round(v*1e6) for v in d] for i,d in field.items() if d.length>.5e-6}})
        if len(rendered)==2:break
    with open(report_path,'x') as f:
        json.dump({'locked_source_profile_stations':baseline_profile,'closure_ray_count':len(shots),'trials':trials,'rendered':rendered},f,separators=(',',':'))
finally:
    body.shape_key_remove(key)
    bpy.context.view_layer.update()
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'rendered':len(rendered)}))
