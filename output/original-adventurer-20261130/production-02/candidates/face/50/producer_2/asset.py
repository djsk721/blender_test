from collections import defaultdict
from heapq import heappush, heappop
from mathutils.bvhtree import BVHTree
from mathutils.geometry import barycentric_transform, delaunay_2d_cdt
def smooth(a,b,x):
    t=max(0.,min(1.,(x-a)/(b-a))); return t*t*(3-2*t)
def bell(x,r):
    return math.exp(-(x/r)**2)
def evaluated(obj):
    e=obj.evaluated_get(bpy.context.evaluated_depsgraph_get()); m=e.to_mesh()
    try: return [e.matrix_world@v.co for v in m.vertices],[tuple(f.vertices) for f in m.polygons],len(m.edges)
    finally: e.to_mesh_clear()
def edges(faces):
    out=defaultdict(list)
    for f in faces:
        for a,b in zip(f,f[1:]+f[:1]): out[min(a,b),max(a,b)].append((a,b))
    return out
def cycle(inc,count):
    arcs=[v[0] for v in inc.values() if len(v)==1]; nxt=dict(arcs)
    assert len(arcs)==len(nxt)==len(set(nxt.values()))==count,(count,len(arcs))
    r=[arcs[0][0]]
    while nxt[r[-1]] not in r: r.append(nxt[r[-1]])
    assert len(r)==count and nxt[r[-1]]==r[0]
    return r
def connected(inc):
    adj=defaultdict(set)
    for a,b in inc: adj[a].add(b); adj[b].add(a)
    todo=[next(iter(adj))]; seen=set(todo)
    while todo:
        for j in adj[todo.pop()]-seen: seen.add(j); todo.append(j)
    return adj,len(seen)
def check(v,f,edge_count=None):
    inc=edges(f); adj,n=connected(inc)
    flat=sum(sum(((v[b]-v[p[0]]).cross(v[c]-v[p[0]]) for b,c in zip(p[1:-1],p[2:])),Vector()).length<1e-11 for p in f)
    return dict(vertices=len(adj),faces=len(f),edges=len(inc),unreached=len(adj)-n,open=sum(len(e)==1 for e in inc.values()),nonmanifold=sum(len(e)>2 for e in inc.values()),flips=sum(len(e)==2 and e[0]==e[1] for e in inc.values()),degenerate=flat,loose_edges=0 if edge_count is None else edge_count-len(inc))
def clean(report):
    assert not any(report[k] for k in ("unreached","open","nonmanifold","flips","degenerate","loose_edges")),report
def path(v,r):
    d=[0.]
    for a,b in zip(r,r[1:]+r[:1]): d.append(d[-1]+(v[b]-v[a]).xy.length)
    assert min(b-a for a,b in zip(d,d[1:]))>1e-6
    return [x/d[-1] for x in d]
def front(v,r):
    k=min(range(len(r)),key=lambda j:v[r[j]].y+.65*abs(v[r[j]].x)); return r[k:]+r[:k]
def area(v,r,axes):
    i,j=axes; return sum(v[a][i]*v[b][j]-v[b][i]*v[a][j] for a,b in zip(r,r[1:]+r[:1]))
def bvh(v,f):
    return BVHTree.FromPolygons(v,f,all_triangles=all(len(p)==3 for p in f))
def avg(v,f):
    return sum((v[i] for i in f),Vector())/len(f)
body=bpy.data.objects["SM_BaseBody"]; mesh=body.data; iw=body.matrix_world.inverted()
old,hf,_=evaluated(obj=body); N=len(old); assert N==len(mesh.vertices) and hf==[tuple(f.vertices) for f in mesh.polygons]
raw=[v.co.copy() for v in mesh.vertices]; groups=[{g.group:g.weight for g in v.groups} for v in mesh.vertices]
keys={k.name:[p.co.copy() for p in k.data] for k in mesh.shape_keys.key_blocks} if mesh.shape_keys else {}
state={k.name:dict(relative=k.relative_key.name,value=k.value) for k in mesh.shape_keys.key_blocks} if keys else {}
drop={i for i,f in enumerate(hf) if sum(old[j].z for j in f)>=1.524*len(f)}
keep=[f for i,f in enumerate(hf) if i not in drop]; h=front(old,cycle(edges(keep),48)); assert len(drop)==3914
protected={j for f in keep for j in f}; original_tree=bvh(old,[hf[i] for i in sorted(drop)])
guide=load_approved_face_guide()
assert guide["face_uvs"] and guide["eye_bounds"]
ec={s:Vector(guide["eye_centers"][s]) for s in ("L","R")}; mid=(ec["L"]+ec["R"])*.5; scale=.064/abs(ec["L"].x-ec["R"].x)
def align(p):
    return (Vector(p)-mid)*scale+Vector((0.,-.042,1.656))
g=[align(p) for p in guide["vertices"]]; gf=[tuple(f) for f in guide["faces"]]
above={i for i,f in enumerate(gf) if sum(g[j].z for j in f)>=1.530*len(f)}; assert len(above)==2970
d=cycle(edges([gf[i] for i in sorted(above)]),44)
caps=[{2770,2771,2772,2774,2775,2776,2779,2782,2783,2785,2790,2791,2794,2797,2798,2799,2800,2802,2803,2804,2805,2806,2809,2814,2815,2816,2818,2819,2820,2822,2823,2824,2825,2827,2829,2831,2835,2838,2840,2842,2844,2845,2848,2849,2850,2851,2852,2853,2854,2855,2856,2857,2859,2862,2866,2867,2868,2869,2870,2871,2875,2876,2878,2879,2880,2882,2883,2884,2886,2888,2889,2890,2892,2893,2895,2896,2897,2898,2899,2903,2904,2907,2908,2915,2925,2926,2930,2935,2937,2941,2945,2946,2948,2949,2951,2952,2953,2954,2955,2957,2962,2964,2965,2966,2967,2969,2970,2971,2972,2974},{2979,2980,2981,2983,2984,2985,2988,2991,2992,2994,2999,3000,3003,3006,3007,3008,3009,3011,3012,3013,3014,3015,3018,3022,3023,3024,3025,3027,3028,3029,3031,3032,3033,3034,3036,3038,3040,3044,3047,3049,3051,3053,3054,3057,3058,3059,3060,3061,3062,3063,3064,3065,3066,3068,3071,3075,3076,3077,3078,3079,3080,3084,3085,3087,3088,3089,3091,3092,3093,3095,3097,3098,3099,3101,3102,3104,3105,3106,3107,3108,3112,3113,3116,3117,3124,3134,3135,3139,3144,3146,3150,3154,3155,3157,3158,3160,3161,3162,3163,3164,3166,3171,3173,3174,3175,3176,3178,3179,3180,3181,3183}]
assert [len(c) for c in caps]==[110,111] and not (caps[0]&caps[1]) and (caps[0]|caps[1])<=above
head=[gf[i] for i in sorted(above-caps[0]-caps[1])]
for ids,count,sgn in zip(caps,(57,55),(-1,1)):
    r=cycle(edges([gf[i] for i in sorted(ids)]),count); outline=[Vector((g[i].y,g[i].z)) for i in r]; seg=list(zip(outline,outline[1:]+outline[:1]))
    def inside(p):
        return sum((a.y>p.y)!=(b.y>p.y) and p.x<a.x+(b.x-a.x)*(p.y-a.y)/(b.y-a.y) for a,b in seg)%2
    def clearance(p):
        return min((p-a-(b-a)*max(0,min(1,(p-a).dot(b-a)/max(1e-16,(b-a).length_squared)))).length for a,b in seg)
    lo=Vector(tuple(min(p[i] for p in outline) for i in range(2))); hi=Vector(tuple(max(p[i] for p in outline) for i in range(2)))
    grid=[lo+Vector((i*.004,j*.004)) for i in range(1,int((hi.x-lo.x)/.004)+1) for j in range(1,int((hi.y-lo.y)/.004)+1)]
    coords,_,tris,ids_out,_,_=delaunay_2d_cdt(outline+[p for p in grid if inside(p) and clearance(p)>.0018],[(i,(i+1)%count) for i in range(count)],[list(range(count))],1,1e-7)
    ids_cap=[]; sign=area(g,r,(1,2))
    for p,src_ids in zip(coords,ids_out):
        src_id=next((i for i in src_ids if i<count),None)
        if src_id is not None: ids_cap.append(r[src_id]); continue
        w=[(1e-5+(p-q).length_squared)**-1.6 for q in outline]
        x=sum(g[i].x*t for i,t in zip(r,w))/sum(w)+sgn*min(.0014,.18*clearance(p)); ids_cap.append(len(g)); g.append(Vector((x,p.x,p.y)))
    for t in tris:
        assert len(t)==3
        a,b,c=t; p,q=coords[b]-coords[a],coords[c]-coords[a]
        head.append(tuple(ids_cap[i] for i in (t if (p.x*q.y-p.y*q.x)*sign>0 else t[::-1])))
assert set(cycle(edges(head),44))==set(d)
donor=bvh(g,head); forward=Vector((0,1,0))
def depth(tree,x,z):
    hit=tree.ray_cast(Vector((x,-.22,z)),forward,.36)[0]; return hit.y if hit is not None else None
optics={}
for s in ("L","R"):
    geo=guide["eye_surfaces"][s]; sv=[align(p) for p in geo["vertices"]]; assert len(sv)==546 and len(geo["faces"])==544
    c=align(ec[s]); globe=bvh(sv,[tuple(f) for f in geo["faces"]]); rim={}
    for i in range(-22,23):
        x=c.x+i*.001; exposed=[]
        for j in range(-28,29):
            z=c.z+j*.0005; a=depth(donor,x,z); b=depth(globe,x,z)
            if b is not None and (a is None or b<a): exposed.append(z)
        if exposed: rim[i]=min(exposed)
    optics[s]=dict(center=c,globe=globe,rim=rim,span=(min(rim),max(rim)) if rim else None)
def lid_support(x,z):
    rec=optics["L" if x>=0 else "R"]; r=rec["rim"]
    if not r: return 0.
    u=(x-rec["center"].x)*1000; a,b=rec["span"]; k=math.floor(u)
    if u<a-1 or u>b+1: return 0.
    z0=r.get(k,r[min(r,key=lambda i:abs(i-k))]); z1=r.get(k+1,z0)
    t=z-(z0+(z1-z0)*(u-k))
    return smooth(a-1,a+3,u)*smooth(b+1,b-3,u)*(.00135*bell(t+.0009,.0022)+.00075*bell(t+.0048,.004))
prof={i:depth(donor,0,1.565+i*.001) for i in range(47)}
seams=[i for i in range(12,38) if all(prof[j] is not None and prof[j]<-.058 for j in (i-4,i,i+4))]
lip=1.565+.001*max(seams,key=lambda i:prof[i]-.5*(prof[i-4]+prof[i+4])-.00020*abs(i-27)) if seams else 1.592
nose=min((p for p in g if abs(p.x)<.010 and 1.606<p.z<1.639),key=lambda p:p.y)
def sculpt(p):
    x,y,z=p; ax=abs(x); sgn=1 if x>=0 else -1
    skull=smooth(1.623,1.679,z)*smooth(-.019,.044,y); dx=-sgn*.0068*smooth(.048,.081,ax)*skull
    dy=-.020*smooth(.055,.126,y)*smooth(1.600,1.674,z)
    fore=smooth(.008,-.047,y); source_y=depth(original_tree,x,z) if fore and 1.659<z<1.747 and ax<.064 else None
    if source_y is not None: dy+=max(-.014,min(.004,source_y-y))*fore*smooth(1.659,1.680,z)*smooth(.064,.051,ax)*smooth(1.747,1.724,z)
    ala=bell(z-(nose.z-.004),.011)*bell(ax-.016,.012)*smooth(-.040,-.073,y)
    dx+=sgn*.0017*ala; dy-=.0017*bell(x,.010)*bell(z-1.644,.015)*fore
    t=z-lip; m=smooth(-.043,-.072,y)*bell(x,.021)*smooth(.027,.016,ax)
    dy+=m*(-.0045*bell(t-.004-.0014*bell(ax-.006,.0037),.0048)-.0063*bell(t+.005,.0059)+.0020*bell(t+.015,.0047))
    dy+=fore*(.0010*bell(x,.0032)*bell(t-.012,.006)-.00065*bell(ax-.0055,.0027)*bell(t-.013,.006)-.0027*bell(x,.022)*bell(t+.029,.012)-.0017*bell(ax-.044,.016)*bell(z-1.625,.020))
    dx+=sgn*.0017*bell(ax-.039,.020)*bell(z-(lip-.035),.013)*fore
    dy-=smooth(-.030,-.048,y)*lid_support(x,z)
    dz=(z-1.656)*.075*bell(ax-.032,.010)*bell(z-1.656,.011)*smooth(-.043,-.060,y)
    return p+Vector((dx,dy,dz))
gs=[sculpt(p) for p in g]; d=front(g,d)
assert area(old,h,(0,1))*area(g,d,(0,1))<0
d=d[:1]+d[:0:-1]; ht,dt=path(old,h),path(g,d); off={}; k=0
for a,t in zip(d,dt):
    while ht[k+1]<t-1e-12: k+=1
    target=old[h[k]].lerp(old[h[(k+1)%len(h)]],(t-ht[k])/(ht[k+1]-ht[k]))+Vector((0,0,.0068)); off[a]=target-gs[a]
adj,_=connected(edges(head)); dist={a:0. for a in d}; root={a:a for a in d}; todo=[]
for a in d: heappush(todo,(0.,a))
while todo:
    length,a=heappop(todo)
    if length!=dist[a]: continue
    for b in adj[a]:
        t=length+(g[b]-g[a]).length
        if t<.030 and t<dist.get(b,1.): dist[b]=t; root[b]=root[a]; heappush(todo,(t,b))
field={a:off[root[a]].copy() for a in dist}
for _ in range(12):
    field={a:off[a] if a in off else sum((field.get(j,field[a]) for j in adj[a]),field[a]*2)/(len(adj[a])+2) for a in field}
for a in field: gs[a]+=field[a]*(1-smooth(0,.030,dist[a]))
join=[]; i=j=0
while i<len(h) or j<len(d):
    a=h[i%len(h)]; b=N+d[j%len(d)]; u=ht[i+1] if i<len(h) else 2.; v=dt[j+1] if j<len(d) else 2.
    step=abs(u-v)<1e-7; i+=int(step or u<v); j+=int(step or v<u)
    c=h[i%len(h)]; e=N+d[j%len(d)]; join.append((c,a,b,e) if step else (c,a,b) if u<v else (a,b,e))
inserted=[tuple(N+i for i in f) for f in head]+join; world=old+gs; clean(check(world,keep+inserted))
mesh.calc_loop_triangles(); uv={u.name:[p.uv.copy() for p in u.data] for u in mesh.uv_layers}; mats=[p.material_index for p in mesh.polygons]
src=[dict(vertices=tuple(t.vertices),loops=tuple(t.loops),face=t.polygon_index) for t in mesh.loop_triangles if avg(old,t.vertices).z>1.485]
source=bvh(old,[t["vertices"] for t in src])
def transfer(p):
    q,_,i,_=source.find_nearest(p); rec=src[i]; a,b,c=(old[j] for j in rec["vertices"])
    return rec,barycentric_transform(q,a,b,c,Vector((1,0,0)),Vector((0,1,0)),Vector((0,0,1)))
def mix(data,ids,w):
    return sum((data[i]*t for i,t in zip(ids,w)),Vector((0.,)*len(data[ids[0]])))
new_ids=sorted({a for f in inserted for a in f if a>=N}); payload={}
for a in new_ids:
    rec,w=transfer(world[a]); ids=rec["vertices"]; delta=iw@world[a]-iw@mix(old,ids,w); weights=defaultdict(float)
    for b,t in zip(ids,w):
        for k,v in groups[b].items(): weights[k]+=v*t
    payload[a]=dict(co=mix(raw,ids,w)+delta,keys={k:mix(val,ids,w)+delta for k,val in keys.items()},weights=weights)
bm=bmesh.new(); bm.from_mesh(mesh,use_shape_key=False)
tag=bm.verts.layers.int.new("TV_FaceRemap"); deform=bm.verts.layers.deform.verify(); layers={k:bm.loops.layers.uv.get(k) for k in uv}
bm.verts.ensure_lookup_table(); bm.faces.ensure_lookup_table(); vs={i:v for i,v in enumerate(bm.verts)}
for i,v in vs.items(): v[tag]=i+1
bmesh.ops.delete(bm,geom=[bm.faces[i] for i in sorted(drop)],context='FACES_ONLY')
for a,r in payload.items():
    v=bm.verts.new(r["co"]); vs[a]=v; v[tag]=a+1
    for k,w in r["weights"].items():
        if w>1e-7: v[deform][k]=min(1.,w)
for f in inserted:
    p=bm.faces.new([vs[a] for a in f]); p.smooth=True; center=avg(world,f); p.material_index=mats[transfer(center)[0]["face"]]
    for loop in p.loops:
        rec,w=transfer(world[loop.vert[tag]-1].lerp(center,.018))
        for k,layer in layers.items(): loop[layer].uv=mix(uv[k],rec["loops"],w)
for e in list(bm.edges):
    if not e.link_faces: bm.edges.remove(e)
for v in list(bm.verts):
    if not v.link_edges: bm.verts.remove(v)
bm.normal_update(); bm.to_mesh(mesh); bm.free()
attr=mesh.attributes["TV_FaceRemap"]; remap=[a.value-1 for a in attr.data]; mesh.attributes.remove(attr)
assert set(remap)==protected|set(new_ids) and len(remap)==len(set(remap))
for i,a in enumerate(remap):
    mesh.vertices[i].co=raw[a] if a<N else payload[a]["co"]
    for k,val in keys.items(): mesh.shape_keys.key_blocks[k].data[i].co=val[a] if a<N else payload[a]["keys"][k]
for k,r in state.items():
    block=mesh.shape_keys.key_blocks[k]; block.relative_key=mesh.shape_keys.key_blocks[r["relative"]]; block.value=r["value"]
mesh.update(); bpy.context.view_layer.update()
bv,bf,be=evaluated(obj=body); result=check(bv,bf,be); clean(result)
motion=max((p-old[a]).length for p,a in zip(bv,remap) if a<N); assert motion<3e-6,motion
skin=bvh(bv,bf)
def edit(obj,fn):
    vv,_,_=evaluated(obj=obj); M=obj.matrix_world; inv=M.inverted().to_3x3()
    for v in obj.data.vertices:
        p=vv[v.index] if len(vv)==len(obj.data.vertices) else M@v.co; q=fn(p)
        if (q-p).length_squared>1e-16: v.co=v.co+inv@(q-p)
    obj.data.update()
eyes={}; ear_checks={}
for s,sign in (("L",1),("R",-1)):
    rec=optics[s]; target=rec["globe"]; c=rec["center"]; assert c.x*sign>0
    o=bpy.data.objects["SM_Eye_Seated_"+s]; ev,_,_=evaluated(obj=o)
    lo=Vector(tuple(min(p[k] for p in ev) for k in range(3))); hi=Vector(tuple(max(p[k] for p in ev) for k in range(3))); mid_eye=(lo+hi)*.5
    def fit(p):
        u=Vector(tuple((p[k]-mid_eye[k])/max(.001,hi[k]-lo[k]) for k in range(3))).normalized()
        if u.length_squared<1e-12: return c.copy()
        q=target.ray_cast(c,u,.05)[0]; return sculpt(q if q is not None else c+u*.012)
    edit(obj=o,fn=fit); eyes[s]=dict(obj=o,center=sculpt(c))
    e=bpy.data.objects["SM_Ear_ConchaHelix_"+s]; vv,_,_=evaluated(obj=e)
    low=min(p.z for p in vv); high=max(p.z for p in vv); root_x=min(abs(p.x) for p in vv); tuck_samples=[]
    def ear(p):
        l=smooth(low+.022,low+.002,p.z); root=smooth(root_x+.020,root_x+.003,p.x*sign)
        q=skin.ray_cast(Vector((sign*.14,p.y,p.z)),Vector((-sign,0,0)),.105)[0]
        tuck=min(.005,max(0,p.x*sign-abs(q.x)+.0015)) if q is not None else 0.
        pull=l*(.0015+.0024*root)+(.35+.45*l)*root*tuck; tuck_samples.append(pull)
        return p+Vector((-sign*pull,.0015*l,.0016*l))
    edit(obj=e,fn=ear); vv,_,_=evaluated(obj=e)
    ear_checks[s]=dict(height_m=max(p.z for p in vv)-min(p.z for p in vv),upper_z=max(p.z for p in vv),lower_z=min(p.z for p in vv),max_tuck_mm=1000*max(tuck_samples))
def temple(p):
    x,y,z=p; w=smooth(.060,.069,abs(x))*smooth(.084,.075,abs(x))*smooth(.010,.025,y)*smooth(.063,.045,y)*smooth(1.661,1.671,z)*smooth(1.692,1.678,z)
    return p+Vector((-math.copysign(.0019,x)*w,.0031*w,.0047*w))
edit(obj=bpy.data.objects["SM_Hair_CroppedScalp"],fn=temple); scar_offsets=[]
def scar(p):
    a=depth(original_tree,p.x,p.z); b=depth(skin,p.x,p.z)
    if a is None or b is None: return p
    gap=max(.00022,min(.0017,a-p.y)); scar_offsets.append(gap); return Vector((p.x,b-gap,p.z))
edit(obj=bpy.data.objects["SM_Brow_HealedCut_R"],fn=scar); bpy.context.view_layer.update()
contact={}
for s,r in eyes.items():
    p,f,_=evaluated(obj=r["obj"]); t=bvh(p,f); c=r["center"]; contact[s]={}
    for slope in (0.,-.55,.55):
        ray=Vector((slope,1,0)).normalized(); lateral=Vector((ray.y,-ray.x,0)); gaps=[]; pixels=0
        for i in range(-13,14):
            row=[]
            for j in range(-28,29):
                origin=c-ray*.15+lateral*(i*.0015)+Vector((0,0,j*.00048)); a=skin.ray_cast(origin,ray,.25)[0]; b=t.ray_cast(origin,ray,.25)[0]
                vis=b is not None and (a is None or (b-origin).length<(a-origin).length); row.append((vis,a)); pixels+=int(vis)
            gaps.extend(t.find_nearest(a)[3]*1000 for j,(vis,a) in enumerate(row) if not vis and a is not None and any(row[k][0] for k in (j-1,j+1) if 0<=k<len(row)))
        contact[s][str(slope)]=dict(exposed_samples=pixels,margin_samples=len(gaps),median_mm=sorted(gaps)[len(gaps)//2] if gaps else None,max_mm=max(gaps,default=None))
hair=[p.z for o in col_export.objects if o.type=='MESH' and o.name.startswith("SM_Hair") for p in evaluated(obj=o)[0]]
crown=max(hair or [max(p.z for p in bv)]); chin=min((p for a,p in zip(remap,bv) if a>=N and abs(p.x)<.009 and p.y<-.045),key=lambda p:p.z)
sole=min((p.z for o in col_export.objects if o.type=='MESH' and o.name.startswith("SM_Boot") for p in evaluated(obj=o)[0]),default=min(p.z for p in bv))
LANDMARKS=dict(chin=tuple(chin),eye_L=tuple(eyes["L"]["center"]),eye_R=tuple(eyes["R"]["center"]))
scene["Tarin_FaceRepair"]=json.dumps(dict(base="ckpt_043",host_cut=len(drop),guide_cut=len(above),ear_caps=[len(c) for c in caps],host_rim=len(h),donor_rim=len(d),zipper_faces=len(join),retained=len(protected),protected_max_motion_m=motion,topology=result,eye_contact=contact,ear_fit=ear_checks,scar_samples=len(scar_offsets),scar_clearance_mm=[1000*v for v in (min(scar_offsets,default=0),max(scar_offsets,default=0))],dimensions=dict(crown_m=crown,sole_m=sole,height_m=crown-sole,chin_m=chin.z,heads=(crown-sole)/(crown-chin.z)),review="Pending harness renders and independent review"))