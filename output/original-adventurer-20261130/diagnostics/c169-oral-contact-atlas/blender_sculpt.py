from collections import defaultdict
from statistics import median

coordinates={}
topology=defaultdict(set)
for n,face in enumerate(faces):
    for i in face:
        topology[i].add(n)
data= {}
for xq in range(-208,209):
    column={}
    for zq in range(158000,158485,5):
        point=Vector((xq*.00010,-.227,zq*1e-5))
        hit=origin.ray_cast(point,Vector((0,1,0)),.31)
        if hit[0] is not None:
            xyz,norm,idx,distance=hit
            column[zq]=[round(1000*xyz.y,4),tri_ids[idx],list(tri[idx]),list(norm)]
        else:
            column[zq]=[None,None,[],[]]
    data[xq]=column
gaps=[]
faces_near=set()
point_ids=set()
for x,rows in data.items():
    open_z=[z for z,r in rows.items() if r[0] is None or r[0]>-44.]
    if not open_z:
        continue
    sequence=[]
    runs=[]
    for z in open_z:
        if sequence and z-sequence[-1]>5:
            runs.append(sequence)
            sequence=[]
        sequence.append(z)
    if sequence:
        runs.append(sequence)
    for run in runs:
        a,b=run[0]-5,run[-1]+5
        before=rows.get(a)
        after=rows.get(b)
        if before is None or after is None:
            continue
        if before[0] is None or after[0] is None or before[0]>-44 or after[0]>-44:
            continue
        item={'x_mm':x*.1,'open_z_mm':[round(run[0]*.01,4),round(run[-1]*.01,4)],
              'estimated_gap_height_mm':round((len(run))*.05,5),
              'lower_seat':before,'upper_seat':after,'lower_sample_z_mm':a*.01,'upper_sample_z_mm':b*.01}
        gaps.append(item)
        point_ids.update(before[2])
        point_ids.update(after[2])
        faces_near.add(before[1])
        faces_near.add(after[1])
for i in list(point_ids):
    for n in topology[i]:
        faces_near.add(n)
all_relevant=set(i for n in faces_near for i in faces[n])
adjacency= {i:list(topology[i]) for i in sorted(all_relevant)}
report={'front_samples':sum(len(s) for s in data.values()),'aperture_columns':gaps,
        'count_open_columns':len({q['x_mm'] for q in gaps}),
        'bounded_gap_area_mm2':round(sum(q['estimated_gap_height_mm']*.10 for q in gaps),5),
        'source_topology':{n:list(faces[n]) for n in sorted(faces_near)},
        'source_vertex_positions_mm':{i:[round(v*1000,6) for v in p[i]] for i in sorted(all_relevant)},
        'source_faces_by_vertex':adjacency}
with open(report_path,'x') as f:
    json.dump(report,f,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'aperture_columns':len(gaps)}))
