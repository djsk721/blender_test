from pathlib import Path
data=json.loads(Path(attribution_path).read_text())['ckpt_173']['form']['records']
registry=json.loads(Path(registered_path).read_text())['ckpt_170']['form']['orbital_ring_rows']
locked={row['ids'][rail] for columns in registry.values() for row in columns.values() for rail in range(4,13)}
adjacency=defaultdict(set)
for poly in faces:
    for a,b in zip(poly,(*poly[1:],poly[0])):
        adjacency[a].add(b)
        adjacency[b].add(a)
radii={'near_brow_step':.0075,'near_outer_cheek_mark':.007,'outer_orbit_mark':.0074,'nasal_cheek_mark':.0078}
zones={}
for found in data.values():
    for name,record in found.items():
        point=Vector(record['center_sample']['body_hit_mm'])*.001
        if name not in radii:
            locked.update(i for i,q in enumerate(p) if (q-point).length<.004)
            continue
        zones[name]={'center':point,'normal':Vector(record['center_sample']['surface_normal']),
                     'seed_vertices':set(faces[record['center_sample']['body_polygon']]),'radius':radii[name]}
results=[]
for factor in (1.0,1.25,1.50,1.75,2.0):
    zone_scale={key:d|{'radius':d['radius']*factor} for key,d in zones.items()}
    trial_trace=[]
    edits,labels=plan_orbital_junction(dict(enumerate(p)),adjacency,zone_scale,locked,1.)
    options={}
    for name,d in zones.items():
        valid=[(i,(d['center']-p[i]).length) for i in edits if labels[i]==name]
        options[name]={'fit_result_vertices':len(valid),'would_act_within_original_radius':sum(distance<=d['radius'] for i,distance in valid),
                       'max_proposed_move_mm':max((edits[i].length*1000 for i,_ in valid),default=0.)}
    results.append({'fit_radius_factor':factor,'zones':options,'support_trace':trial_trace})
with open(report_path,'x') as f:
    json.dump(results,f,indent=2)
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'tested_support_radii':len(results)}))
