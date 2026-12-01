from mathutils import Vector
profile={}
for x in (0,3,6,9,13,18,24,30,38,45,52,62):
    rows={}
    for z in range(1510,1691,2):
        hit,n,tri,depth=origin.ray_cast(Vector((x*.001,-.225,z*.001)),Vector((0,1,0)),.36)
        if hit is not None:
            rows[z]=[round(hit.y*1000,3),[round(v,4) for v in n],tri_ids[tri]]
    profile[x]=rows
with open(report_path,'x') as f:
    json.dump(profile,f,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'eyes':2}))
