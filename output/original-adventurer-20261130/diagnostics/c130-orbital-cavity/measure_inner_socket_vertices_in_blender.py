from collections import defaultdict
from math import hypot
from mathutils import Vector

verification=json.load(open(seam_evidence))['ckpt_130']['form']
eyes={side:mesh_eval(scene.objects['SM_Eye_Seated_'+side]) for side in ('L','R')}
adj=defaultdict(set)
for face in faces:
    for a,b in zip(face,face[1:]+face[:1]):
        adj[a].add(b)
        adj[b].add(a)

def expand(v,dist):
    active={v}
    for i in range(dist):active=active.union(*(adj[j] for j in active))
    return active

def ray(T,x,z):
    return T.ray_cast(Vector((x,-.21,z)),Vector((0,1,0)),.35)

nodes={}
for view,values in verification.items():
    if view=='face_side':continue
    for side,b in values.items():
        dark=[d for d in b['dark_seam_pixels'] if d['surface']=='skin' and d['lum']<.21]
        bins=defaultdict(list)
        for d in dark:
            x,y,z=d['hit_world_m']
            sector='outer' if abs(x)>.042 else 'medial' if abs(x)<.022 else 'axis'
            bins[sector].append(d)
        for sector,samples in bins.items():
            ids=sorted({p_id for item in samples for p_id in tri[item['face']]})
            domain=set().union(*(expand(v,2) for v in ids))
            measured=[]
            optics=eyes[side][-1]
            for i in sorted(domain):
                x,y,z=p[i]
                s=ray(origin,x,z)[0]
                d=ray(optics,x,z)[0]
                dist_curved=optics.find_nearest(p[i],.025)
                measured.append({'vertex':i,'world_mm':[round(v*1000,4) for v in p[i]],'seed':i in ids,
                     'skin_ray_depth_mm':round((y-s.y)*1000,4) if s is not None else None,
                     'globe_ray_y_mm':round(d.y*1000,4) if d is not None else None,
                     'globe_nearest_mm':round(dist_curved[3]*1000,4) if dist_curved[3] is not None else None})
            nodes[view+'/'+side+'/'+sector]={'samples':len(samples),'skin_triangles':sorted({a['face'] for a in samples}),
                'seed_vertex_ids':ids,'vertices':measured}
with open(report_path,'x') as f:json.dump(nodes,f,indent=2)
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'clusters':len(nodes)}))
