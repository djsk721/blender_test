from statistics import median
from math import hypot

layout=json.load(open(transfer_path))['mesh']
cut=len(layout['retained_source_vertex_ids'])
retained=json.load(open(ear_transfer))['ckpt_134']['form']['mesh']['retained_source_vertex_ids']
remap={old:i for i,old in enumerate(retained)}
assert len(p)==13102

def quant(values):
    q=sorted(values)
    n=len(q)
    if not n:return None
    return {'samples':n,'min':q[0],'p10':q[int(.1*(n-1))],'median':median(q),'p90':q[int(.9*(n-1))],'max':q[-1]}

out={}
for idx,(side,sign) in enumerate((('L',1),('R',-1))):
    E=mesh_eval(scene.objects['SM_Eye_Seated_'+side])[-1]
    rings={k:[p[remap[cut+832*idx+13*c+k]] for c in range(64)] for k in range(13)}
    rows=[]
    for c,rim in enumerate(rings[6]):
        tx=(sign*rim.x-.03192)/.01293
        tz=(rim.z-1.65489-.00077*tx)/.005
        group='medial' if tx<-.79 else 'outer' if tx>.79 else 'upper' if tz>0 else 'lower'
        section=[]
        for i in range(13):
            q=rings[i][c]
            h=E.ray_cast(Vector((q.x,-.232,q.z)),Vector((0,1,0)),.36)[0]
            near,n,_,dist=E.find_nearest(q)
            section.append({'position_mm':list(q*1000),'front_globe_delta_mm':(q.y-h.y)*1000 if h is not None else None,
                            'signed_closest_mm':(q-near).dot(n)*1000,'distance_mm':dist*1000,
                            'xz_width_from_rim_mm':hypot(q.x-rim.x,q.z-rim.z)*1000})
        rows.append({'column':c,'group':group,'points':section})
    shape={}
    for group in ('upper','lower','medial','outer'):
        m=[r for r in rows if r['group']==group]
        shape[group]={i:{a:quant([r['points'][i][a] for r in m if r['points'][i][a] is not None]) for a in
                           ('front_globe_delta_mm','distance_mm','xz_width_from_rim_mm')} for i in (3,4,5,6,7,8,9)}
    out[side]={'sections':shape,'rows':rows}
with open(report_path,'x') as f:json.dump(out,f,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'eyes':len(out)}))
