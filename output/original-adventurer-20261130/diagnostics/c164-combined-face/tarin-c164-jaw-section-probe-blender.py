from mathutils import Vector
rows={}
for y in (-64,-54,-44,-34,-24,-14,-4,6,16,26):
    samples={}
    for z in range(1538,1625,4):
        point, normal, *_ = origin.ray_cast(Vector((.155,y*.001,z*.001)), Vector((-1,0,0)),.150)
        if point:
            samples[z]={'x_mm':round(point.x*1000,3),
                        'normal':[round(a,4) for a in normal]}
    rows[y]=samples
with open(report_path,'x') as f:
    json.dump({'sections_x_by_y_z':rows},f,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'sections':len(rows)}))
