from pathlib import Path
from statistics import median

doc=json.loads(Path(registered_path).read_text())
source,target=(doc[k]['form'] for k in ('ckpt_170','ckpt_134'))
assert len(p)==13102 and len(body.data.shape_keys.key_blocks)==62
regions={'brow_and_inner_orbital_root':(0,.020,1.644,1.672),
         'nasal_bridge_and_tip':(0,.022,1.612,1.644),
         'malar_cheek':(.025,.055,1.620,1.645),
         'muzzle':(0,.024,1.567,1.602),
         'side_cheek_and_jaw':(.031,.061,1.550,1.616)}
measurements={name:[] for name in regions}
for native,original in source['face_vertices'].items():
    chosen=original.get('stable_c134_id')
    if chosen is None or str(chosen) not in target['face_vertices']:
        continue
    i=int(native)
    x,y,z=p[i]
    hit=origin.ray_cast(Vector((x,-.24,z)),Vector((0,1,0)),.25)[0]
    if hit is None or abs(hit.y-y)>.002:
        continue
    old=Vector(target['face_vertices'][str(chosen)]['world_m'])
    delta=(old-p[i])*1000
    for part,(x0,x1,z0,z1) in regions.items():
        if x0<=abs(x)<x1 and z0<=z<z1:
            measurements[part].append((i,list((p[i])*1000),list(delta)))

def summarize(section):
    assert section
    y=sorted(value[2][1] for value in section)
    return {'matched_front_vertices':len(section),'median_delta_y_mm':median(y),
            'interquartile_y_delta_mm':[y[len(y)//4],y[len(y)*3//4]],
            'at_least_one_mm':sum(Vector(row[2]).length>=1. for row in section),
            'current_world_xyz_mm_and_registered_delta_mm':section}
views={}
for x in (0,8,16,24,32,40,48,54,60):
    for z in (1552,1560,1570,1582,1598,1618,1626,1634,1642,1650,1656,1666,1674,1680,1688):
        center=origin.ray_cast(Vector((x*.001,-.24,z*.001)),Vector((0,1,0)),.265)[0]
        ref=target['external_face_grid_2mm'].get(f'{x},{z}')
        if center is not None and ref:
            views[f'{x},{z}']={'C171_actual_y_mm':center.y*1000,'C134_recorded_y_mm':ref[0],
                              'C134_minus_C171_depth_mm':ref[0]-center.y*1000}
with open(report_path,'x') as handle:
    json.dump({'tissue_correspondence_by_region':{r:summarize(values) for r,values in measurements.items()},
               'measured_blender_rays':views,'retained_body_shape_keys':len(body.data.shape_keys.key_blocks)},handle,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'measured_rays':len(views)}))
