from collections import defaultdict
from mathutils import Vector
from mathutils.bvhtree import BVHTree

previous=json.load(open(controls_file))['SM_BaseBody']['Tarin_ContinuousCanthalCornerWarps']
previous={int(i):Vector(d)*.000001 for i,d in previous.items()}
facesets=[set(f) for f in faces]
patch=lambda q:8<abs(q.x)<67 and q.y<-19 and 1626<q.z<1705
def strict_orbit(positions,triangles,ids):
    active={i for i,t in enumerate(triangles) if any(patch(positions[j]) for j in t)}
    tree=BVHTree.FromPolygons(positions,triangles,all_triangles=True)
    memo={}
    def facet(idx):
        if idx not in memo:
            a,b,c=(positions[i] for i in triangles[idx])
            n=(b-a).cross(c-a)
            memo[idx]=([a,b,c],n.normalized())
        return memo[idx]
    def interval(points,origin,n,d):
        x=[(p-origin).dot(n) for p in points]
        if min(x)>=-.004 or max(x)<=.004:return None
        y=[points[i].lerp(points[j],x[i]/(x[i]-x[j])) for i,j in ((0,1),(1,2),(2,0))
           if x[i]*x[j]<=0 and abs(x[i]-x[j])>1e-10]
        return (min(y,key=d.dot),max(y,key=d.dot)) if len(y)>1 else None
    checked=set()
    observed=set()
    for a,b in tree.overlap(tree):
        ia,ib=ids[a],ids[b]
        if a==b or ia==ib or (a not in active and b not in active) or not facesets[ia].isdisjoint(facesets[ib]):continue
        k=tuple(sorted((a,b)))
        if k in checked:continue
        checked.add(k)
        qa,na=facet(a)
        qb,nb=facet(b)
        d=na.cross(nb)
        if d.length<.015:continue
        d.normalize()
        sa,sb=interval(qa,qb[0],nb,d),interval(qb,qa[0],na,d)
        if not sa or not sb:continue
        lo,hi=max(sa[0],sb[0],key=d.dot),min(sa[1],sb[1],key=d.dot)
        if (hi-lo).dot(d)>=.014 and patch((lo+hi)*.5):observed.add(tuple(sorted((ia,ib))))
    return observed


raw_before=BVHTree.FromPolygons(p,faces)
raw_before={tuple(sorted((a,b))) for a,b in raw_before.overlap(raw_before) if a!=b and facesets[a].isdisjoint(facesets[b])}
strict_before=strict_orbit([v*1000 for v in p],tri,tri_ids)
assert strict_before=={(586,921),(605,921)},strict_before
seeds=set().union(*(facesets[i] for pair in strict_before for i in pair))
assert seeds.issubset(previous)
links=defaultdict(set)
for face in faces:
    for a,b in zip(face,face[1:]+face[:1]):
        links[a].add(b)
        links[b].add(a)

def field(attenuation):
    scope=seeds.copy()
    rest=seeds.copy()
    weights={}
    for strength in attenuation:
        weights.update({i:strength for i in rest})
        rest=set().union(*(links[i] for i in rest))-scope
        scope|=rest
    return {i:Vector([round(-s*d*1e6)*.000001 for d in previous[i]]) for i,s in weights.items() if i in previous}

basis=body.data.shape_keys.reference_key
inv=body.matrix_world.to_3x3().inverted()
key=body.shape_key_add(name='TMP_RepairOnlyStrictCanthalTriangles',from_mix=False)
key.relative_key=basis
for i,b in enumerate(basis.data):key.data[i].co=b.co
key.value=1.
old=set()
trials=[]
configs=[(1.0,.42,.10),(1.0,.26,.055),(1.0,.62,.24,.07),(.82,.31,.10),(.66,.28,.08),(1.0,)]
try:
    for release in configs:
        deltas=field(release)
        for i in old|deltas.keys():key.data[i].co=basis.data[i].co+inv@deltas.get(i,Vector())
        old=set(deltas)
        body.update_tag(refresh={'DATA'})
        bpy.context.view_layer.update()
        positions, triangles, ids, ff, T=mesh_eval(body)
        strict=strict_orbit([v*1000 for v in positions],triangles,ids)
        new=BVHTree.FromPolygons(positions,faces)
        raw_after={tuple(sorted((a,b))) for a,b in new.overlap(new) if a!=b and facesets[a].isdisjoint(facesets[b])}
        new_raw=sorted(raw_after-raw_before)
        changed=[d.length for d in deltas.values()]
        report={'rollback_weight_by_graph_ring':release,'initial_exact_transverse_pairs':sorted(strict_before),
                'new_and_remaining_strict_transverse_pairs':sorted(strict),'new_raw_native_polygon_candidates':new_raw,
                'strict_narrow_test_pass':not strict and not new_raw,'native_local_vertices':len(deltas),
                'total_change_mm':sum(changed)*1000,'max_change_mm':max(changed)*1000 if changed else 0}
        if report['strict_narrow_test_pass']:
            report['body_world_offsets_um']={i:[round(a*1e6) for a in v] for i,v in deltas.items()}
        trials.append(report)
    viable=[r for r in trials if r['strict_narrow_test_pass']]
    if viable:
        best=min(viable,key=lambda r:r['total_change_mm'])
        selection=best['body_world_offsets_um']
        for i in old|selection.keys():key.data[i].co=basis.data[i].co+inv@(Vector(selection.get(i,(0,0,0)))*1e-6)
        body.update_tag(refresh={'DATA'})
        bpy.context.view_layer.update()
        frame={'min':[-.537,-.2685,0],'max':[.537,.2685,1.79],'center':[0,0,.895],'size':[1.074,.537,1.79]}
        for mode in ('clay','lookdev'):
            suffix='' if mode=='clay' else '_material'
            best[mode+'_renders']=bt.render_standard_views(scene,diagnostic_render_dir,'local_strict_fold_repair'+suffix,
                views=['face_front','face_side','face_three_quarter'],res=(480,600),samples=8,focus_boxes=bc.face_focus_boxes(scene),
                use_gpu=True,mode=mode,verify_framing=True,comparison_bounds=frame)['renders']
finally:
    body.shape_key_remove(key)
    bpy.context.view_layer.update()
with open(report_path,'x') as f:json.dump({'seed_native_vertices':sorted(seeds),'results':trials},f,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'trials':len(trials)}))
