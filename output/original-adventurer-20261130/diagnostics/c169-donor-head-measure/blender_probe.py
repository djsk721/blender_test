from math import atan2, hypot, sin, cos
from statistics import median

layout=json.load(open(orbital_transfer))['mesh']
prior_ids=json.load(open(ear_transfer))['ckpt_134']['form']['mesh']['retained_source_vertex_ids']
remap={old:i for i,old in enumerate(prior_ids)}
old_start=len(layout['retained_source_vertex_ids'])
assert old_start==10689
if len(p)==12353:
    assert len(faces)==12677
    remap={i:i for i in range(len(p))}
else:
    assert len(p)==13102 and len(faces)==14398

def world_mm(q):
    return [round(v*1000,4) for v in q]

def front(tree,x,z):
    return tree.ray_cast(Vector((x,-.200,z)),Vector((0,1,0)),.27)
orbits={}
for side,sign in [('L',1),('R',-1)]:
    eye=scene.objects['SM_Eye_Seated_'+side]
    optic=mesh_eval(eye)[-1]
    initial=old_start+832*(sign<0)
    orbits[side]={'optic_transform':[list(q) for q in eye.matrix_world],'rows':[]}
    for col in range(64):
        ids=[remap[initial+col*13+j] for j in range(13)]
        wet=p[ids[7]]
        l=(sign*wet.x-.03192)/.01293
        h=(wet.z-1.65489-.00077*l)/.005
        phi=atan2(h,l)
        band=[]
        for j,i in enumerate(ids):
            position=p[i]
            globe, normal,_,_=optic.find_nearest(position)
            signed=(position-globe).dot(normal)
            actual=front(origin,position.x,position.z)[0]
            band.append({'source_id':i,'world_mm':world_mm(position),
                        'gaze_relative_xz_radius_mm':round(1000*hypot(position.x-wet.x,position.z-wet.z),5),
                        'signed_optical_clearance_mm':round(1000*signed,5),
                        'nearest_frontal_skin_y_mm':round(1000*actual.y,5) if actual is not None else None})
        orbits[side]['rows'].append({'column':col,'phase':[round(sin(phi),6),round(cos(phi),6)],'source_band':band})
    panels={}
    for region in ('upper','lower','nasal_end','temple_end'):
        def check(row):
            v,w=row['phase']
            return {'upper':v>.76,'lower':v<-.76,'nasal_end':w<-.79,'temple_end':w>.79}[region]
        chosen=[r['source_band'] for r in orbits[side]['rows'] if check(r)]
        panels[region]={str(k):{
            'median_relative_y_mm':median(r[k]['world_mm'][1]-r[7]['world_mm'][1] for r in chosen),
            'median_radial_gap_mm':median(r[k]['gaze_relative_xz_radius_mm'] for r in chosen),
            'median_clearance_mm':median(r[k]['signed_optical_clearance_mm'] for r in chosen)}
            for k in range(8)}
    orbits[side]['section_summary']=panels

mouth={}
for lateral in (-22,-18,-12,-8,-5,-2,0,2,5,8,12,18,22):
    path={}
    for z in range(1566,1601):
        hit,normal,idx,_=front(origin,lateral*.001,z*.001)
        if hit is not None:
            path[str(z)]={'skin_surface_y_mm':round(1000*hit.y,5),'skin_normal':list(normal),'source_face':tri_ids[idx]}
    mouth[str(lateral)]=path

with open(report_path,'x') as f:
    json.dump({'orbits':orbits,'lip_surface':mouth,'mesh_counts':{'vertices':len(p),'faces':len(faces)}},f,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'orbits':len(orbits)}))
