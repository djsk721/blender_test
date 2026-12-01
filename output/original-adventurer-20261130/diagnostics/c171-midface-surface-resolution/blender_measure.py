from collections import defaultdict
from statistics import median

assert len(p)==13102 and len(faces)==14398 and len(body.data.shape_keys.key_blocks)==62
adjacent=defaultdict(set)
for a,b in (tuple(e.vertices) for e in body.data.edges):
    adjacent[a].add(b)
    adjacent[b].add(a)

def ray(x,z):
    return origin.ray_cast(Vector((x,-.24,z)),Vector((0,1,0)),.25)

front={}
for i,q in enumerate(p):
    x,y,z=q
    if abs(x)<.059 and -.126<y<-.016 and 1.535<z<1.669:
        hit,n,t,_=ray(x,z)
        if hit is not None and abs(q.y-hit.y)<.002:
            front[i]=(hit,n,t)

regions={
  'nasal_root_and_bridge':(.000,.014,1.634,1.664),
  'tip_core_and_supratip':(.000,.012,1.616,1.635),
  'alar_wings':(.010,.024,1.607,1.627),
  'upper_lip_and_philtrum':(.000,.023,1.582,1.607),
  'lower_lip_and_labiomental_fold':(.000,.022,1.560,1.582),
  'malar_and_lower_orbital_transition':(.024,.056,1.624,1.648),
  'submalar_and_muzzle_transition':(.022,.053,1.565,1.625),
  'chin_pad':(.000,.026,1.541,1.564),
}
stats={}
for label,(x0,x1,z0,z1) in regions.items():
    indices={i for i in front if x0<=abs(p[i].x)<=x1 and z0<=p[i].z<=z1}
    unique_edges={(min(i,j),max(i,j)) for i in indices for j in adjacent[i] if j in indices}
    edges=sorted((p[i]-p[j]).length*1000 for i,j in unique_edges)
    sampled_faces={tri_ids[front[i][2]] for i in indices}
    assert indices and edges
    stats[label]={'front_vertices':len(indices),'first_hit_polygon_count':len(sampled_faces),'skin_edges':len(edges),
                  'median_edge_length_mm':median(edges),'p95_edge_length_mm':edges[round(.95*(len(edges)-1))],
                  'max_edge_length_mm':edges[-1], 'x_extent_mm':[min(p[i].x for i in indices)*1000,max(p[i].x for i in indices)*1000],
                  'z_extent_mm':[min(p[i].z for i in indices)*1000,max(p[i].z for i in indices)*1000]}
profiles={}
for x in (0,.004,.008,.014,.022,.036,.048):
    take=[]
    for z10 in range(15400,16681,3):
        hit,n,t,_=ray(x,z10*.0001)
        if hit is None:
            continue
        take.append({'z_mm':round(z10*.1,2),'y_mm':round(hit.y*1000,3),'polygon':tri_ids[t],'n':[round(float(a),5) for a in n]})
    profiles[str(round(x*1000))]=take
with open(report_path,'x') as out:
    json.dump({'checkpoint':'ckpt_171','actual_native_visible_face_resolution':stats,
               'front_profile_sample_pitch_mm':.3,'actual_projected_profiles':profiles},out,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'anatomical_regions':len(stats)}))
