from itertools import combinations
from mathutils.bvhtree import BVHTree

def strict_intersections(object_name):
    source=mesh_eval(scene.objects[object_name])
    p,tri,ids,faces,tree=source
    facesets=[set(f) for f in faces]
    checked=set()
    rows={}
    for i,j in tree.overlap(tree):
        if j<=i:continue
        a,b=ids[i],ids[j]
        if a==b or not facesets[a].isdisjoint(facesets[b]):continue
        tri_a=[p[v]*1000 for v in tri[i]]
        tri_b=[p[v]*1000 for v in tri[j]]
        n=(tri_a[1]-tri_a[0]).cross(tri_a[2]-tri_a[0]).normalized()
        m=(tri_b[1]-tri_b[0]).cross(tri_b[2]-tri_b[0]).normalized()
        k=n.cross(m)
        if k.length<.016:continue
        k.normalize()
        def line_span(points,cut_origin,normal):
            d=[(q-cut_origin).dot(normal) for q in points]
            if min(d)>=-.004 or max(d)<=.004:return None
            q=[points[i].lerp(points[j],d[i]/(d[i]-d[j])) for i,j in ((0,1),(1,2),(2,0))
               if d[i]*d[j]<=0 and abs(d[i]-d[j])>1e-10]
            return sorted([k.dot(v) for v in q])[::max(1,len(q)-1)] if len(q)>=2 else None
        aa=line_span(tri_a,tri_b[0],m)
        bb=line_span(tri_b,tri_a[0],n)
        if not aa or not bb:continue
        len_mm=min(aa[-1],bb[-1])-max(aa[0],bb[0])
        if len_mm<.012:continue
        pair=tuple(sorted((a,b)))
        rec={'polygon_pair':list(pair),'line_length_mm':len_mm,'surface_centroid_mm':list((sum(tri_a,Vector())+sum(tri_b,Vector()))/6)}
        if pair not in rows or rows[pair]['line_length_mm']<len_mm:rows[pair]=rec
    return [row for _,row in sorted(rows.items())]
names=('SM_Hair_CroppedScalp','SM_Hair_CrownRoll','SM_Hair_BrowRoll','SM_Hair_NapeRoll')
answer={name:strict_intersections(name) for name in names}
with open(report_path,'x') as f:json.dump(answer,f,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'counts':{n:len(r) for n,r in answer.items()}}))
