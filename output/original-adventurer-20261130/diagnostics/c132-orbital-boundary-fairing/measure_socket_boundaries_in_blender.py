from collections import Counter,defaultdict,deque
from math import atan2,pi
from statistics import mean

native=body.data
assert [tuple(f.vertices) for f in native.polygons]==faces
centers=[sum((p[i] for i in f),Vector())/len(f) for f in faces]
edge_uses=defaultdict(list)
face_edges=[]
for i,f in enumerate(faces):
    edges=[tuple(sorted((u,v))) for u,v in zip(f,f[1:]+f[:1])]
    for e in edges:edge_uses[e].append(i)
    face_edges.append(edges)
near=[{g for e in es for g in edge_uses[e] if g!=i} for i,es in enumerate(face_edges)]

def ray(T,x,z):return T.ray_cast(Vector((x,-.235,z)),Vector((0,1,0)),.4)
def connected(pool):
    pool=set(pool)
    out=[]
    while pool:
        i=pool.pop();group={i}; walk=[i]
        for a in walk:
            found=near[a]&pool
            group|=found;walk.extend(found);pool-=found
        out.append(group)
    return out

def frontier(group):
    count=Counter(e for i in group for e in face_edges[i])
    all_points={v for e in count for v in e}
    outline=[e for e,n in count.items() if n==1]
    chi=len(all_points)-len(count)+len(group)
    sides=defaultdict(set)
    for a,b in outline:sides[a].add(b);sides[b].add(a)
    if not sides or any(len(n)!=2 for n in sides.values()):return chi,[]
    remain=set(sides)
    loops=[]
    while remain:
        i=next(iter(remain)); row=[i]; last=None; v=i
        for j in range(len(sides)+1):
            nxt=next(k for k in sides[v] if k!=last)
            if nxt==i:break
            row.append(nxt); last,v=v,nxt
        remain-=set(row);loops.append(row)
    loops.sort(key=lambda row:mean(p[k].y for k in row))
    return chi,loops

camera_data=json.load(open(previous_seam))['ckpt_132']['form']
results={}
for letter,s in (('L',1),('R',-1)):
    eye=scene.objects['SM_Eye_Seated_'+letter]
    E=mesh_eval(eye)
    xs=[v.x for v in E[0]];ys=[v.y for v in E[0]];zs=[v.z for v in E[0]]
    source_rim=Counter()
    loose_back=Counter()
    spans=[]
    for xm in range(5,61):
        x=s*xm*.001
        rr=[]
        for iz in range(-36,37):
            z=1.6549+iz*.00050
            eh=ray(E[-1],x,z); sh=ray(origin,x,z)
            seen=eh[0] is not None and (sh[0] is None or eh[3]+.000020<sh[3])
            rr.append((z,seen,sh,eh))
        indices=[i for i,row in enumerate(rr) if row[1]]
        if not indices:continue
        lo,hi=indices[0],indices[-1]
        def row(i):
            z,_,sh,eh=rr[i]
            return {'z_mm':z*1000,'skin_y_mm':sh[0].y*1000 if sh[0] is not None else None,'eye_y_mm':eh[0].y*1000 if eh[0] is not None else None}
        for i in range(max(0,lo-2),min(len(rr),hi+3)):
            hit=rr[i][2]
            if hit[2] is None:continue
            if i in (lo-2,lo-1,hi+1,hi+2):source_rim[tri_ids[hit[2]]]+=1
            elif i in (lo,hi,(lo+hi)//2):loose_back[tri_ids[hit[2]]]+=1
        spans.append((xm,len(indices),row(lo),row(hi)))
    dark=Counter()
    for v in camera_data.values():
        for hit in v[letter].get('dark_seam_pixels',[]):
            if hit['surface']=='skin' and s*hit['hit_world_m'][0]>0:dark[tri_ids[hit['face']]]+=1
    marks=[]
    for r in (20,22,24,26,28):
        for h in (12,14,16,18,20):
            for ycut in (-45,-40,-35,-30,-25,-20,-15):
                group={i for i,c in enumerate(centers) if s*c.x>.002 and ((s*c.x*1000-32)/r)**2+((c.z*1000-1655)/h)**2<1 and c.y*1000<ycut}
                if not group:continue
                core=max(connected(group),key=lambda g:(sum(source_rim[i] for i in g),len(g)))
                chi,loops=frontier(core)
                if chi!=0 or len(loops)!=2:continue
                coverage=lambda m: sum(m[i] for i in core)/max(1,sum(m.values()))
                row={'radii_mm':[r,h],'y_cut_mm':ycut,'rim':coverage(source_rim),'dark':coverage(dark),'posterior':coverage(loose_back),
                     'size':len(core),'loop_lengths':[len(x) for x in loops], 'average_y_mm':[1000*mean(p[k].y for k in x) for x in loops],
                     'loops':[{'ids':x,'positions_mm':[list(p[k]*1000) for k in x]} for x in loops],'face_ids':sorted(core)}
                if row['rim']>.82:marks.append(row)
    marks.sort(key=lambda row:(2*row['rim']+.8*row['dark']+.32*row['posterior']-.00012*row['size'], -abs(row['y_cut_mm']+34)),reverse=True)
    results[letter]={'globe_vertices':len(E[0]),'eye_bounds_mm':[(1000*min(arr),1000*max(arr)) for arr in (xs,ys,zs)],
              'aperture_scan_mm':spans,'dark_skin_faces':dark,'cut_layouts':marks[:12]}
with open(report_path,'x') as f:json.dump({'source_vertices':len(p),'source_faces':len(faces),'shape_keys':len(native.shape_keys.key_blocks),'sides':results},f,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'annulus_options':{s:len(v['cut_layouts']) for s,v in results.items()}}))
