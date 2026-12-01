from collections import Counter,defaultdict
from itertools import product
from statistics import median

def edges(row):
    for a,b in zip(row,row[1:]+row[:1]):yield tuple(sorted((a,b)))

incidence=defaultdict(list)
for i,row in enumerate(faces):
    for e in edges(row):incidence[e].append(i)
adj=[set() for _ in faces]
for found in incidence.values():
    if len(found)==2:
        a,b=found;adj[a].add(b);adj[b].add(a)
centers=[sum((p[i] for i in row),Vector())/len(row) for row in faces]
all_ids=set(range(len(faces)))
outside_seed=min(all_ids,key=lambda i:centers[i].z)
def flood(start,include):
    if start not in include:return set()
    seen={start};todo=[start]
    while todo:
        for i in (adj[todo.pop()]&include)-seen:
            seen.add(i);todo.append(i)
    return seen

def cross(a,b,c):
    return (b.y-a.y)*(c.z-a.z)-(b.z-a.z)*(c.y-a.y)

def yz_cross_count(q):
    rows=list(zip(q,q[1:]+q[:1]))
    return sum(cross(a,b,c)*cross(a,b,d)<-1e-18 and cross(c,d,a)*cross(c,d,b)<-1e-18
               for i,(a,b) in enumerate(rows) for c,d in rows[i+1:])

ear_bad=json.load(open(attribution))['ckpt_134']['form']
package={}
for name,side in (('L',1),('R',-1)):
    one=ear_bad[name]
    culprit=set()
    for view in ('profile',):
        for row in one[view]['occlusion_edge_examples'].get('lower/SM_BaseBody',[]):
            if row['depth_mm']>3.5:culprit.add(row['face'])
    region={i for i,q in enumerate(centers) if -.009<q.y<.075 and 1.594<q.z<1.691 and side*q.x>.037}
    seed=max((i for i in region if 1.619<centers[i].z<1.653 and .014<centers[i].y<.050),key=lambda i:side*centers[i].x)
    choices=[]; reasons=Counter()
    for xc,yr,zr,z0,y0 in product((.042,.049,.055,.061,.065),(.028,.033,.038,.041),
                        (.029,.034,.039,.044),(1.638,1.643),(.029,.034)):
        valid={i for i in region if side*centers[i].x>xc and ((centers[i].y-y0)/yr)**2+((centers[i].z-z0)/zr)**2<1}
        kept=flood(seed,valid)
        if not kept:
            reasons['empty']+=1;continue
        cut=all_ids-flood(outside_seed,all_ids-kept)
        if not 30<=len(cut)<=650:
            reasons['size']+=1;continue
        actual={e for i in cut for e in edges(faces[i])}
        interior_v={v for i in cut for v in faces[i]}
        rime=[e for e in actual if len(incidence[e])==2 and len(set(incidence[e])&cut)==1]
        cyc=defaultdict(set)
        for a,b in rime:cyc[a].add(b);cyc[b].add(a)
        if not cyc or any(len(neighbors)!=2 for neighbors in cyc.values()):
            reasons['branched_boundary']+=1;continue
        if len(interior_v)-len(actual)+len(cut)!=1:
            reasons['non_disk']+=1;continue
        first=min(cyc);i=first;previous=-1;rim=[]
        while i not in rim:
            rim.append(i);i,previous=min(cyc[i]-{previous}),i
        if i!=first or len(rim)!=len(cyc):
            reasons['multiple_boundaries']+=1;continue
        coords=[p[i] for i in rim]
        cors=yz_cross_count(coords)
        if cors or min((a-b).yz.length for a,b in zip(coords,coords[1:]+coords[:1]))<.000045:
            reasons['side_projection_crossing']+=1;continue
        outside=[i for i in region-cut if 1.618<centers[i].z<1.667 and .009<centers[i].y<.055 and side*centers[i].x>.075]
        max_boundary=max(q.x*side for q in coords)*1000
        score=len(culprit-cut)*14+len(outside)*10+abs(len(rim)-56)*.13+abs(len(cut)-140)*.025+max(0,max_boundary-74)*3
        choices.append({'score':score,'faces':sorted(cut),'rim':rim,'removed_vertices':sorted(interior_v-set(rim)),
                        'profile_anchor_misses':sorted(culprit-cut),'old_tabs_outside_candidate':outside,'x_cut_mm':xc*1000,'bounds_mm':[
                             [round(min(q[j] for q in coords)*1000,3),round(max(q[j] for q in coords)*1000,3)] for j in range(3)],
                        'rim_world_m':[list(q) for q in coords]})
    choices.sort(key=lambda q:q['score'])
    uniq=[];seen=set()
    for row in choices:
        identity=tuple(row['faces'])
        if identity not in seen:uniq.append(row);seen.add(identity)
        if len(uniq)==4:break
    package[name]={'ear_host_polygon_seed':seed,'source_lower_lobe_occluding_polygons':sorted(culprit),'rejected_candidate_counts':dict(reasons),'candidates':uniq}
with open(report_path,'x') as f:json.dump(package,f,indent=2)
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'valid_ear_host_disks':[len(q['candidates']) for q in package.values()]}))
