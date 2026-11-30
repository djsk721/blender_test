from collections import defaultdict
from heapq import heappop, heappush
from math import degrees, exp, sqrt
from mathutils.bvhtree import BVHTree
from mathutils.geometry import delaunay_2d_cdt

def ids(text):
    result = set()
    for token in text.split(","):
        start, separator, stop = token.strip().partition("-")
        lo = int(start)
        hi = int(stop) if separator else lo
        result.update(range(lo, hi + 1))
    return result

cut=ids("10,12,103,204-347,349-431,433,435-446,448-451,457-463,469-470,475-487,501,503-506,508,510,521,527-590,592-605,607-676,679-701,706,708,710-711,714,716-717,734-738,740-743,747-750,914-915,917-921,923-924,927-928,930-931,936-965,1033,1043,1046-1049,1271-1966,6260,6262,6353,6454-6597,6599-6681,6683,6685-6696,6698-6701,6707-6713,6719-6720,6725-6737,6751,6753-6756,6758,6760,6771,6777-6840,6842-6855,6857-6926,6929-6951,6956,6958,6960-6961,6964,6966-6967,6984-6988,6990-6993,6997-7000,7164-7165,7167-7171,7173-7174,7177-7178,7180-7181,7186-7215,7283,7293,7296-7299,7521-8216")
take=ids("0-204,226,230,234,238,241,243-245,247,249-251,255-256,260-261,264-266,268-269,271-273,275-276,280-281,284-285,287-288,290-292,294,299-306,311-313,315-317,321,323-325,328,330,334-335,341-351,353-355,357,361-366,370-372,374,376,380-381,386-389,391,393-399,405,407,409,411-413,415-420,429,431,435-449,451-452,458,465,467,469-473,475-476,478,480-482,484-491,493-494,496,500,505-506,509-511,513-540,543,550,554-555,558-560,562-563,565-591,607,618,620-625,627-632,634-657,659-667,669,681,687-688,692-694,696,698-699,701-718,720-724,726-740,756,761,763-776,778-791,793-799,801,815,819,822,824,826-856,859,861,863-872,884-891,894-908,910-914,916,919,925-938,940,942-943,947-948,950,952-953,956-962,964-966,969,971-974,982,985-986,990-994,996-999,1001-1002,1004-1005,1008-1011,1013-1016,1018-1019,1021,1023,1051,1075,1146-1164,1167-1168,1171-1172,1175-1176,1185-1186,1220,1223-1224,1230-1239,1258-1260,1263-1264,1266,1277,1325-1578,1600,1604,1608,1612,1615,1617-1619,1621,1623-1625,1629-1630,1634-1635,1638-1640,1642-1643,1645-1647,1649-1650,1654-1655,1658-1659,1661-1662,1664-1666,1668,1673-1680,1685-1687,1689-1691,1695,1697-1699,1702,1704,1708-1709,1715-1725,1727-1729,1731,1735-1740,1744-1746,1748,1750,1754-1755,1760-1763,1765,1767-1773,1779,1781,1783,1785-1787,1789-1794,1803,1805,1809-1823,1825-1826,1832,1839,1841,1843-1847,1849-1850,1852,1854-1856,1858-1865,1867-1868,1870,1874,1879-1880,1883-1885,1887-1914,1917,1924,1928-1929,1932-1934,1936-1937,1939-1965,1981,1992,1994-1999,2001-2006,2008-2031,2033-2041,2043,2055,2061-2062,2066-2068,2070,2072-2073,2075-2092,2094-2098,2100-2114,2130,2135,2137-2150,2152-2165,2167-2173,2175,2189,2193,2196,2198,2200-2230,2233,2235,2237-2246,2258-2265,2268-2282,2284-2288,2290,2293,2299-2312,2314,2316-2317,2321-2322,2324,2326-2327,2330-2336,2338-2340,2343,2345-2348,2356,2359-2360,2364-2368,2370-2373,2375-2376,2378-2379,2382-2385,2387-2390,2392-2393,2395,2397,2425,2449,2520-2538,2541-2542,2545-2546,2549-2550,2559-2560,2594,2597-2598,2604-2613,2632-2634,2637-2638,2640,2651,2699-2767")
outer=[21,22,113,1117,1116,204,7380,7381,6468,6377,6376,6422,7287,7277,7283,7098,6968,6857,6870,6869,6872,6825,6824,6843,6831,6830,6833,6834,6726,6718,7104,6727,6711,7040,7041,6743,6896,6899,6893,6895,6898,6971,6892,6897,6894,6772,6948,6947,794,618,619,443,565,568,563,642,569,566,564,570,567,414,712,711,382,398,813,389,397,505,504,501,502,514,495,496,543,540,541,528,639,770,1008,1002,1013,67]
inner=[274,1205,278,1484,1482,306,512,1471,1467,338,426,1221,1222,439,472,737,738,747,1168,1169,751,759,613,957,740,741,742,743,536,535,352,840,841,600,601,602,603,3072,2145,2144,2143,2142,2383,2382,1894,2077,2078,2285,2284,2283,2282,2499,2155,2301,2293,2710,2709,2289,2280,2279,2014,1981,2763,2762,1968,1880,3008,3012,2054,1848,3023,3025,1820,2746,1816,1841,1840,2342,2341,2511,2512,1965,1910,2329,2328,1911,2025,2026,2027,2126,2127,2128,2351,2129,2091,3122,549,587,809,586,585,584,485,484,483,369,786,787,368,423,970,969,799,800,298,299]

def pairs(seq): return zip(seq,seq[1:]+seq[:1])
def edge(a,b): return (min(a,b),max(a,b))
def incidence(faces):
    result=defaultdict(list)
    for i,f in enumerate(faces):
        for a,b in pairs(f): result[edge(a,b)].append((i,a,b))
    return result
def boundary(inc): return {k for k,v in inc.items() if len(v)==1}
def closed(inc): return all(len(v)==2 and v[0][1:]==v[1][1:][::-1] for v in inc.values())
def area_vec(points,f):
    p=points[f[0]]
    return sum(((points[f[i]]-p).cross(points[f[i+1]]-p) for i in range(1,len(f)-1)),Vector((0,0,0)))
def clamp(x,a=0.,b=1.): return min(b,max(a,x))
def smooth(x):
    t=clamp(x)
    return t*t*(3-2*t)
def xz(p): return Vector((p.x,p.z))
def g(x,r): return exp(-(x/r)**2)
def vectors(data):
    if isinstance(data,dict):
        for v in data.values(): yield from vectors(v)
    elif isinstance(data,(list,tuple,Vector)):
        if len(data)==3 and all(isinstance(x,(int,float)) for x in data): yield Vector(data)
        else:
            for v in data: yield from vectors(v)

guide=load_approved_face_guide()
body=bpy.data.objects["SM_BaseBody"]
scar=bpy.data.objects["SM_Brow_HealedCut_R"]
m=body.data
assert body.mode=="OBJECT" and len(m.polygons)==12500 and len(cut)==2426 and len(take)==1624
I=body.matrix_world.inverted()
raw=[v.co.copy() for v in m.vertices]
keys={k.name:[p.co.copy() for p in k.data] for k in m.shape_keys.key_blocks} if m.shape_keys else {}
old=bt.evaluated_world_vertices(obj=body); scar_old=bt.evaluated_world_vertices(obj=scar)
assert len(old)==len(raw) and len(scar_old)==len(scar.data.vertices)
n=len(old); P=[tuple(p.vertices) for p in m.polygons]; keep=[i for i in range(len(P)) if i not in cut]
host=[P[i] for i in keep]; removed=[P[i] for i in sorted(cut)]
hc=incidence(host); oc=incidence(removed)
gc=[tuple(guide["faces"][i]) for i in sorted(take)]
dc=incidence(gc); used=sorted({j for f in gc for j in f}); O={edge(a,b) for a,b in pairs(outer)}; D={edge(a,b) for a,b in pairs(inner)}
assert len(outer)==86 and len(inner)==116 and boundary(hc)==boundary(oc)==O and boundary(dc)==D and len(used)-len(dc)+len(gc)==1
cent=sorted(vectors(guide["eye_centers"]),key=lambda p:p.x)
assert len(cent)==2
e=(cent[0]+cent[1])*.5; s=.064/abs(cent[1].x-cent[0].x)
def align(p):
    v=(Vector(p)-e)*s
    return Vector((v.x*.94,v.y-.042,1.618+(v.z+.038)*.96))
V=[align(p) for p in guide["vertices"]]; aims=[align(p) for p in cent]
bounds=[align(p) for p in vectors(guide["eye_bounds"])]
assert len(V)==3242 and len(guide["faces"])==3234
A=[xz(old[i]) for i in outer]; B=[xz(V[i]) for i in inner]
def inside(p,ring):
    x,z=p
    return sum((a.y>z)!=(b.y>z) and x<a.x+(b.x-a.x)*(z-a.y)/(b.y-a.y) for a,b in pairs(ring))%2==1
assert all(inside(p,A) for p in B)
rids=outer+[n+i for i in inner]; k=len(A)
constraints=list(pairs(list(range(k))))+list(pairs(list(range(k,len(rids)))))
cv,_,cf,orig,_,_=delaunay_2d_cdt(A+B,constraints,[],0,1e-9)
assert len(orig)==len(rids) and all(len(j)==1 for j in orig)
def in_annulus(f):
    p=sum((cv[j] for j in f),Vector((0,0)))/len(f)
    return inside(p,A) and not inside(p,B)
collar=[tuple(rids[orig[j][0]] for j in f) for f in cf if in_annulus(f)]
cc=incidence(collar); DD={edge(n+a,n+b) for a,b in D}
assert all(len(f)==3 for f in collar) and boundary(cc)==O|DD
def dirs(inc,k): return inc[k][0][1:]
if dirs(cc,min(O))==dirs(hc,min(O)): collar=[f[::-1] for f in collar]
cc=incidence(collar); b=min(D)
donor=[tuple(n+j for j in f) for f in gc]
if dirs(cc,edge(n+b[0],n+b[1]))==tuple(n+j for j in dirs(dc,b)): donor=[f[::-1] for f in donor]
F=host+collar+donor; inc=incidence(F)
assert closed(inc)
graph=defaultdict(list)
for a,b in inc: graph[a].append(b); graph[b].append(a)
seen={outer[0]}; stack=list(seen)
while stack:
    for j in graph[stack.pop()]:
        if j not in seen: seen.add(j); stack.append(j)
assert len(seen)==len(graph) and len(seen)-len(inc)+len(F)==2
adj=defaultdict(list)
for a,b in dc:
    d=(V[a]-V[b]).length; adj[a].append((b,d)); adj[b].append((a,d))
dist=dict.fromkeys(inner,0.); heap=[(0.,j) for j in sorted(inner)]
while heap:
    d,j=heappop(heap)
    if d!=dist[j]: continue
    for i,r in adj[j]:
        if d+r<dist.get(i,1.): dist[i]=d+r; heappush(heap,(d+r,i))
front=Vector((0,1,0)); oldtree=BVHTree.FromPolygons(old,P)
def hit(tree,p): return tree.ray_cast(Vector((p.x,-.30,p.z)),front,.48)
tang=defaultdict(lambda:Vector((0,0,0)))
for a,b in O:
    v=area_vec(old,host[hc[(a,b)][0][0]]).normalized()
    if v.y<-.18:
        t=Vector((clamp(-v.x/v.y,-2.2,2.2),clamp(-v.z/v.y,-2.2,2.2),1))
        tang[a]+=t; tang[b]+=t
for j,v in tang.items():
    if v.z: v/=v.z
segments=[dict(a=a,b=b,p=xz(old[a]),v=xz(old[b]-old[a])) for a,b in pairs(outer)]
def rim_field(p):
    q=xz(p); samples=[]
    for r in segments:
        a,b,v=r["a"],r["b"],r["v"]; u=clamp((q-r["p"]).dot(v)/v.length_squared)
        d=q-r["p"]-u*v; y=old[a].y*(1-u)+old[b].y*u
        slope=d.dot(Vector(tang[a][:2])*(1-u)+Vector(tang[b][:2])*u)
        samples.append((d.length_squared,y,slope))
    samples.sort(); near=samples[:6]; weights=[1/(r[0]+.000002)**2 for r in near]
    y=sum(w*(r[1]+r[2]) for w,r in zip(weights,near))/sum(weights)
    h=hit(oldtree,p)[0]
    return y if h is None else y+clamp(h.y-y,-.0025,.0025)*.6
target={j:rim_field(V[j]) for j in used if dist[j]<.024}
tip=min(V[j].y for j in used if abs(V[j].x)<.012 and 1.605<V[j].z<1.633)
def sculpt(j,width):
    p=V[j].copy(); x,y,z=p; a=abs(x); fade=smooth(dist[j]/.010)
    p.x+=fade*x*(.10*g(a-.017,.010)*g(z-1.616,.010)+.040*g(a-.022,.017)*g(z-1.554,.011))
    relief=clamp(-.0935-tip,-.003,.003)*g(x,.013)*g(z-1.619,.013)-.0011*g(x,.010)*g(z-1.641,.008)
    relief+=g(x,.030)*(-.0052*g(z-1.585,.013)-.0017*g(z-1.579,.005)+.0016*g(z-1.567,.0045)-.0028*g(z-1.554,.009))
    relief+=.0008*g(x,.0038)*g(z-1.596,.006)-.0009*g(a-.034,.013)*g(z-1.642,.006)
    p.y=y+fade*relief+(target[j]-y)*(1-smooth(dist[j]/width)) if j in target else y+fade*relief
    return p
joins=[(inc[j][0][0],inc[j][1][0]) for j in cc]; near_faces={i for pair in joins for i in pair}
def trial(width):
    Q=old+[sculpt(j,width) if j in dist else p.copy() for j,p in enumerate(V)]
    norms={i:area_vec(Q,F[i]) for i in near_faces}
    angles=sorted(degrees(norms[i].angle(norms[j])) if min(norms[i].length,norms[j].length)>1e-12 else 180. for i,j in joins)
    return dict(points=Q,max_angle=angles[-1],p95=angles[int(.95*(len(angles)-1))],blend_width=width)
fit=min((trial(w) for w in (.012,.015,.018,.021,.024)),key=lambda r:r["p95"]+.45*r["max_angle"])
Q=fit.pop("points")
assert min(area_vec(Q,f).length for f in F)>1e-12

m.calc_loop_triangles()
T=[dict(v=tuple(t.vertices),l=tuple(t.loops),f=t.polygon_index) for t in m.loop_triangles if t.polygon_index in cut]
atlas=BVHTree.FromPolygons(old,[t["v"] for t in T],all_triangles=True)
uv={u.name:[d.uv.copy() for d in u.data] for u in m.uv_layers}
materials=[p.material_index for p in m.polygons]
weights=[{g.group:g.weight for g in v.groups} for v in m.vertices]
def sample(p,project=False):
    q,_,i,_=hit(atlas,p) if project else atlas.find_nearest(p)
    if q is None: q,_,i,_=atlas.find_nearest(p)
    t=T[i]; a,b,c=[old[j] for j in t["v"]]; u=b-a; v=c-a; h=q-a
    uu=u.dot(u); vv=v.dot(v); uvv=u.dot(v); det=max(uu*vv-uvv*uvv,1e-24)
    j=clamp((vv*h.dot(u)-uvv*h.dot(v))/det); k=clamp((uu*h.dot(v)-uvv*h.dot(u))/det,0.,1-j)
    return dict(tri=t,w=(1-j-k,j,k))
def blend(seq,indices,w): return sum((seq[i]*a for i,a in zip(indices,w)),seq[indices[0]]*0)
outer_uv=defaultdict(list); outer_set=set(outer)
for i in sorted(cut):
    for l,j in zip(m.polygons[i].loop_indices,P[i]):
        if j in outer_set: outer_uv[j].append(l)
coords={}; kw=defaultdict(dict); gw={}
for j in used:
    i=n+j; r=sample(Q[i]); v=r["tri"]["v"]; w=r["w"]
    coords[i]=I@Q[i]+blend(raw,v,w)-I@blend(old,v,w)
    for name,layer in keys.items(): kw[name][i]=coords[i]+blend(layer,v,w)-blend(raw,v,w)
    gw[i]={k:sum(a*weights[j].get(k,0.) for j,a in zip(v,w)) for k in set().union(*(weights[j] for j in v))}
bm=bmesh.new(); bm.from_mesh(m)
vk=bm.verts.layers.int.new("TarinGraftVertexID"); fk=bm.faces.layers.int.new("TarinGraftFaceID")
for v in bm.verts: v[vk]=v.index+1
for f in bm.faces: f[fk]=f.index+1
lookup={v.index:v for v in bm.verts if v.index in seen}
bmesh.ops.delete(bm,geom=[f for f in bm.faces if f.index in cut],context="FACES")
deform=bm.verts.layers.deform.verify()
for i,p in coords.items():
    v=bm.verts.new(p); v[vk]=i+1; lookup[i]=v
    for k,w in gw[i].items():
        if w>0.: v[deform][k]=w
layers={name:bm.loops.layers.uv.get(name) for name in uv}
projection={i:sample(Q[i],project=True) for i in outer_set|set(coords)}
for k,f in enumerate(collar+donor):
    bf=bm.faces.new([lookup[j] for j in f]); bf[fk]=len(P)+k+1; bf.smooth=True
    bf.material_index=materials[sample(sum((Q[j] for j in f),Vector((0,0,0)))/len(f),project=True)["tri"]["f"]]
    for l in bf.loops:
        j=l.vert[vk]-1; r=projection[j]
        for name,layer in layers.items():
            u=blend(uv[name],r["tri"]["l"],r["w"])
            l[layer].uv=min((uv[name][k] for k in outer_uv[j]),key=lambda c:(c-u).length_squared) if outer_uv[j] else u
assert len(bm.verts)==len(seen) and all(e.is_manifold and e.is_contiguous for e in bm.edges) and all(v.is_manifold for v in bm.verts)
bm.to_mesh(m); bm.free()
vid=[v.value-1 for v in m.attributes["TarinGraftVertexID"].data]; fid=[v.value-1 for v in m.attributes["TarinGraftFaceID"].data]
assert set(vid)==seen and set(fid)==set(keep)|set(range(len(P),len(P)+len(collar)+len(donor)))
for name in ("TarinGraftVertexID","TarinGraftFaceID"): m.attributes.remove(m.attributes[name])
for v,j in zip(m.vertices,vid): v.co=raw[j] if j<n else coords[j]
for name,layer in keys.items():
    for point,j in zip(m.shape_keys.key_blocks[name].data,vid): point.co=layer[j] if j<n else kw[name][j]
if keys: m.shape_keys.update_tag()
m.update(); bpy.context.view_layer.update()
after=bt.evaluated_world_vertices(obj=body); newfaces=[tuple(f.vertices) for f in m.polygons]
assert len(after)==len(vid) and closed(incidence(newfaces))
motion={j:(a-old[j]).length for j,a in zip(vid,after) if j<n}
assert max(motion.values())<.000002 and min(area_vec(after,f).length for f in newfaces)>1e-12
skin=BVHTree.FromPolygons(after,newfaces)
clearances=[]; scar_inverse=scar.matrix_world.inverted().to_3x3()
for v,p in zip(scar.data.vertices,scar_old):
    h,no,_,_=hit(oldtree,p); q,nn,_,_=hit(skin,p)
    if h is None or q is None or nn.y>-.28: continue
    signed=clamp((p-h).dot(no),-.00025,.0015); delta=q.y+signed/nn.y-p.y
    dv=scar_inverse@Vector((0,delta,0)); v.co+=dv
    if scar.data.shape_keys:
        for layer in scar.data.shape_keys.key_blocks: layer.data[v.index].co+=dv
    clearances.append(signed)
scar.data.update()

eyes={}
for side,aim in zip(("R","L"),aims):
    obj=bpy.data.objects["SM_Eye_Seated_"+side]; V0=bt.evaluated_world_vertices(obj=obj); E=[tuple(f.vertices) for f in obj.data.polygons]
    center=Vector([(min(p[k] for p in V0)+max(p[k] for p in V0))/2 for k in range(3)])
    move=Vector((clamp(aim.x-center.x,-.009,.009),clamp(aim.y-center.y,-.024,.024),clamp(aim.z-center.z,-.010,.010)))
    eye=BVHTree.FromPolygons([p+move for p in V0],E)
    bx=[p.x for p in bounds if abs(p.x-aim.x)<.024]; a=clamp((max(bx)-min(bx))*.5,.013,.0165) if len(bx)>1 else .015
    tests=[]
    for i in range(-10,11):
        for j in range(-6,7):
            x=i*.0018; z=j*.0016; p=center+move+Vector((x,0,z))
            h=hit(skin,p)[0]; q=hit(eye,p)[0]
            if h is not None and q is not None:
                r=sqrt((x/a)**2+(z/.0064)**2)
                tests.append((h.y-q.y,smooth((.92-r)/.57),smooth((r-1.)/.27)))
    def cost(d):
        return sum(1.25*inner_w*smooth((d-gap+.0005)/.002)+2.8*outer_w*smooth((gap-d+.00025)/.002) for gap,inner_w,outer_w in tests)+.16*(d/.003)**2
    move.y+=min((i*.0004 for i in range(-22,23)),key=cost)
    if obj.data.users>1: obj.data=obj.data.copy()
    obj.data.transform(Matrix.Translation(obj.matrix_world.inverted().to_3x3()@move),shape_keys=True)
    obj.data.update()
    eyes[side]=dict(translation_m=list(move),center_m=list(center+move),object=obj,faces=E)

bpy.context.view_layer.update()
for side,rec in eyes.items():
    obj=rec.pop("object"); f=rec.pop("faces"); vv=bt.evaluated_world_vertices(obj=obj)
    globe=BVHTree.FromPolygons(vv,f)
    pupil={p.index for p in obj.data.polygons if obj.data.materials and obj.data.materials[p.material_index] and "pupil" in obj.data.materials[p.material_index].name.lower()}
    cen=sum((vv[j] for i in pupil for j in f[i]),Vector((0,0,0)))/sum(len(f[i]) for i in pupil) if pupil else Vector((rec["center_m"][0],min(v.y for v in vv),rec["center_m"][2]))
    view=Vector((-.58 if side=="R" else .58,-.815,0)).normalized(); right=Vector((-view.y,view.x,0)); all_rays=visible=0; aperture=[]
    for i in range(-9,10):
        for j in range(-9,10):
            p=cen+i*.0005*right+Vector((0,0,j*.0005))+view*.3
            q,_,k,t=globe.ray_cast(p,-view,.5); h,_,_,d=skin.ray_cast(p,-view,.5)
            if q is None or (k not in pupil if pupil else i*i+j*j>49): continue
            all_rays+=1
            if h is None or t<d: visible+=1; aperture.append(j)
    rec.update(pupil_probe="material" if pupil else "central_globe_proxy",pupil_visible_samples=visible,pupil_test_samples=all_rays,pupil_aperture_height_m=(max(aperture)-min(aperture)+1)*.0005 if aperture else 0.)
body["Tarin_FacialGraft"]=json.dumps(dict(checkpoint="ckpt_043",review="pending_independent_review",outer_ring=len(outer),inner_ring=len(inner),kept_faces=len(host),removed_faces=len(cut),guide_faces=len(donor),collar_faces=len(collar),components=1,open_edges=0,nonmanifold_edges=0,consistent_winding=True,collar_normals_deg=fit,unchanged_vertices=len(motion),maximum_unchanged_motion_m=max(motion.values()),maximum_outer_ring_motion_m=max(motion[j] for j in outer),scar_signed_clearance_m=[min(clearances),max(clearances)] if clearances else None,eyes_three_quarter=eyes))