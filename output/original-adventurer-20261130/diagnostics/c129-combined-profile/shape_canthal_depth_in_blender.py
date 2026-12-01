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
    x,y,z=q; u=abs(x); side=1 if x>0 else -1
    if not (.004<u<.063 and -.09<y<-.027 and 1.625<z<1.69):continue
    t=atan2((z-zmid)/zr,(u-xmid)/xr)
    d=(hypot((z-zmid)/zr,(u-xmid)/xr)-boundary(side,t))*hypot(xr*cos(t),zr*sin(t))
    if not -.0048<d<.015:continue
    skin=ray(origin,x,z); b=ray(optics[side][-1],x,z)
    outer=1-blend(abs(y-skin.y),.00027,.0028) if skin is not None else 0.
    if outer<.01:continue
    n=1.
    for o in accessories:
        _,_,_,sep=o.find_nearest(q,.0043)
        if sep is not None:n*=blend(sep,.0013,.0043)
    support[i]=(side,t,d,outer,n,b)
assert len(support)>220,len(support)
def g(r,c,w):return exp(-.5*((r-c)/w)**2)

settings={
    'seated_canthi':(1.25,0.78,0.),
    'seated_canthi_and_bridge':(.95,.93,1.),
}
base_from_delta={int(i):Vector(d)*1e-6 for i,d in json.load(open(previous_orbital_controls))['SM_BaseBody']['Tarin_ConformalOrbitalTissueAndCheekPlanes'].items()}
prior_crossed_faces=(6139,6500,6140,6566)
original_pair_patch=set().union(*(set(faces[f]) for f in prior_crossed_faces))
correction_patch=original_pair_patch & base_from_delta.keys()
assert correction_patch
full_adj={i:set() for i in correction_patch}
for f in faces:
    for i in set(f)&correction_patch:full_adj[i].update(set(f)-{i})
soft_patch=set().union(*full_adj.values())-correction_patch
base_recovery={i:-base_from_delta[i] for i in correction_patch}
base_recovery.update({i:-.33*base_from_delta.get(i,Vector()) for i in soft_patch})

def build(conf):
    target_depth,margin_weight,bridge_amount=conf
    output={}
    for i,(s,t,d,front,brow,lens) in support.items():
        if lens is None:continue
        x,y,z=p[i]
        n=abs(cos(t));v=sin(t)
        ext=blend(n,.24,.88)
        lower=blend(-v,.15,.8)
        margin=g(d,.00170,.00149)*window(d,-.00154,-.00014,.0032,.0059)
        upper=blend(v,.12,.72)
        depth=target_depth+.30*upper+.30*lower
        objective=max(-.0011,min(.0046,lens.y-y-depth*.001))
        dy=margin*(.13+.86*ext+.18*lower)*margin_weight*objective
        cheek=g(d,.0042,.00165)*lower*window(d,.0016,.0025,.0062,.0081)
        dy-=.00036*cheek
        offset=Vector((0,dy,0))*front*brow*window(d,-.0048,-.0038,.0118,.015)
        if abs(offset.y)>1e-6:output[i]=offset
    if bridge_amount:
        for i,q in enumerate(p):
            x,y,z=q
            bridge=(1-blend(abs(x),.0041,.0138))*window(z,1.633,1.641,1.648,1.661)
            if not bridge:continue
            hit=ray(origin,x,z)
            if hit is None:continue
            visible=1-blend(abs(hit.y-y),.00028,.0026)
            if visible>.03:output[i]=output.get(i,Vector())+Vector((0,-.00114*bridge*visible,0))
    return output
raw={name:build(data) for name,data in settings.items()}
raw['repair_original_three_pairs']={i:Vector() for i in base_recovery}
domain=set(base_recovery).union(*(d.keys() for d in raw.values()))
assert len(domain)>90,len(domain)
edges=sorted({tuple(sorted((f[i-1],j))) for f in faces for i,j in enumerate(f) if f[i-1] in domain or j in domain})
zero=Vector()
def limit(data,cap):
    r={i:data.get(i,Vector()).copy() for i in domain}
    guards=[(i,j,(p[j]-p[i]).length*cap) for i,j in edges]
    for k in range(75):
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
fields={k:limit(v,.18) for k,v in raw.items()}
basis=body.data.shape_keys.reference_key
key=body.shape_key_add(name='TMP_CanthalDepthIndependentLayers',from_mix=False)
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
def overlaps(T,ids,work_points):
    geometric={tuple(sorted((ids[a],ids[b]))) for a,b in T.overlap(T) if ids[a]!=ids[b]
             and (ids[a] in active or ids[b] in active) and fsets[ids[a]].isdisjoint(fsets[ids[b]])}
    polys_tree=BVHTree.FromPolygons(work_points,faces)
    geometric.update(tuple(sorted((a,b))) for a,b in polys_tree.overlap(polys_tree)
                     if a!=b and (a in active or b in active) and fsets[a].isdisjoint(fsets[b]))
    return geometric
initial=overlaps(origin,tri_ids,p)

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
base_opt=seen(origin,{side:e[-1] for side,e in optics.items()})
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


stations=[]
for side in optics:
    lens=optics[side][-1]
    for angle in range(0,360,5):
        t=angle*pi/180
        dx=xr*cos(t);dz=zr*sin(t)
        scale=hypot(dx,dz)
        if abs(sin(t))<.55 and abs(cos(t))<.82:continue
        for off in (1.0,1.7,2.4):
            f=boundary(side,t)+off*.001/scale
            x=side*(xmid+dx*f);z=zmid+dz*f
            a,b=ray(origin,x,z),ray(lens,x,z)
            if a is None or b is None:continue
            stations.append((side,('upper' if sin(t)>0 else 'lower') if abs(sin(t))>.55 else ('temple' if cos(t)>0 else 'nose'),angle,off,x,z,b.y))
def values(tree):
    found={}
    for side,part,angle,off,x,z,depth in stations:
        hit=ray(tree,x,z)
        if hit is not None:found.setdefault(str(side)+'/'+part,[]).append(1000*(depth-hit.y))
    return {k:{'samples':len(v),'median_step_mm':median(v),'mean_abs_step_mm':sum(abs(x) for x in v)/len(v)} for k,v in found.items()}
baseline_depths=values(origin)

def normal(points,index):
    a,b,c=(points[j] for j in tri[index])
    return (b-a).cross(c-a)
index={i for i,t in enumerate(tri) if set(t)&domain}
normals={i:n for i in index if (n:=normal(p,i)).length>1e-11}
opts={side:e[-1] for side,e in optics.items()}
accepted=[];trials=[]
frame={'min':[-.537,-.2685,0],'max':[.537,.2685,1.79],'center':[0,0,.895],'size':[1.074,.537,1.79]}
try:
    for name,shape in fields.items():
        for gain in (1.,.84,.65,.44):
            quantized={i:Vector(tuple(round((n*gain+adjust)*1e6)*1e-6 for n,adjust in zip(d,base_recovery.get(i,zero)))) for i,d in shape.items()}
            guards=[]; audited=set(); phases=[]
            for iteration in range(8):
                quantized={i:Vector(tuple(round(x*1e6)*1e-6 for x in v)) for i,v in quantized.items()}
                working=apply(quantized)
                q,tt,ids,ff,T=working
                failing=overlaps(T,ids,q)-initial
                if not failing:break
                phases.append(len(failing))
                projected_vertices=q
                fresh=failing-audited
                if not fresh:break
                rules=constraints_for(fresh,working,quantized)
                if not rules:break
                audited|=fresh
                guards.extend(rules)
                quantized=required_corrections(quantized,guards)
            n={i:normal(q,i) for i in normals}
            dot=min(v.normalized().dot(normals[i].normalized()) for i,v in n.items())
            stretch=min(v.length/normals[i].length for i,v in n.items())
            all_pairs=overlaps(T,ids,q)
            meet=sorted(all_pairs-initial)
            remaining_source_pairs=sorted(all_pairs&initial)
            closure=values(T)
            filled=sum(baseline_depths[k]['median_step_mm']-v['median_step_mm'] for k,v in closure.items() if k.endswith(('/temple','/nose')))
            vis=seen(T,opts)
            near=min(vis[k]['area_mm2']/base_opt[k]['area_mm2'] for k in vis if k.endswith(('/front','/near')))
            far=min(vis[k]['area_mm2']/base_opt[k]['area_mm2'] for k in vis if k.endswith('/far'))
            side_gain={s:base_opt[s+'/side']['area_mm2']-vis[s+'/side']['area_mm2'] for s in ('1','-1')}
            no_islands=not any(any(a>.085 for a in v['detached_areas_mm2']) for v in vis.values())
            row={'profile':name,'gain':gain,'crossings':meet,'remaining_source_pairs':remaining_source_pairs,'layer_repair_counts':phases,'exact_layer_constraints':len(guards),'min_dot':dot,'min_area_ratio':stretch,'summed_corner_step_reduction_mm':filled,
                 'fixed_radial_depth_measurements':closure,'visible_eye_regions':vis,'near_ratio':near,'far_ratio':far,
                 'side_exposure_reduction_mm2':side_gain,'detached_optical_regions_below_one_sample':no_islands}
            trials.append(row)
            if not meet and not remaining_source_pairs and dot>.35 and stretch>.40 and near>.875 and far>.88 and no_islands:
                metric=16*filled+6*(near+far)+.05*sum(side_gain.values())
                accepted.append((metric,row,quantized))
    rendered=[];used=set()
    for _,row,fit in sorted(accepted,key=lambda a:a[0],reverse=True):
        name=row['profile']
        if name in used:continue
        used.add(name)
        apply(fit)
        clay=bt.render_standard_views(scene,diagnostic_render_dir,name,views=['face_front','face_side','face_three_quarter'],
                res=(480,600),samples=8,focus_boxes=bc.face_focus_boxes(scene),use_gpu=True,mode='clay',
                verify_framing=True,comparison_bounds=frame)['renders']
        material=bt.render_standard_views(scene,diagnostic_render_dir,name+'_material',views=['face_front','face_side','face_three_quarter'],
                res=(480,600),samples=8,focus_boxes=bc.face_focus_boxes(scene),use_gpu=True,mode='lookdev',
                verify_framing=True,comparison_bounds=frame)['renders']
        rendered.append({**row,'clay':clay,'material':material,
           'body_world_offsets_um':{i:[round(v*1e6) for v in d] for i,d in fit.items() if d.length>.5e-6}})
        if len(rendered)==2:break
    with open(report_path,'x') as f:
        json.dump({'source_local_overlaps_union_of_native_and_evaluated_triangulations':sorted(initial),'restored_prior_deltas_at_native_ids':sorted(correction_patch),'scope_native_controls':len(domain),'baseline_radial_depth_measurements':baseline_depths,'radial_stations':stations,'initial_eye_views':base_opt,
                   'trials':trials,'rendered':rendered},f,separators=(',',':'))
finally:
    body.shape_key_remove(key)
    bpy.context.view_layer.update()
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'rendered':len(rendered)}))
