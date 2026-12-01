from hashlib import sha256
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from struct import pack

data=json.load(open(transfer_path))['shape_key_tables']
targets={n:scene.objects[n] for n in data}
body=targets['SM_BaseBody']
def eval_shape(obj):
    ev=obj.evaluated_get(bpy.context.evaluated_depsgraph_get());me=ev.to_mesh()
    try:
        me.calc_loop_triangles()
        points=[ev.matrix_world@v.co for v in me.vertices]
        return points,[(tuple(t.vertices),t.polygon_index) for t in me.loop_triangles],[tuple(f.vertices) for f in me.polygons]
    finally:ev.to_mesh_clear()
def rows_sha(rows):
    h=sha256()
    for row in rows:h.update(pack('<'+'f'*len(row),*row))
    return h.hexdigest()
def attr(o,name):
    m=o.data
    stack={}
    if m.shape_keys is not None:
        for key in m.shape_keys.key_blocks:
            if key.name==name:continue
            stack[key.name]=[key.relative_key.name,key.value,key.mute,key.vertex_group,key.slider_min,key.slider_max,rows_sha(v.co for v in key.data)]
    return {'polygons':[list(p.vertices)+[p.material_index,int(p.use_smooth)] for p in m.polygons],
            'material_slots':[a.name if a else None for a in m.materials],
            'uv_layers':{layer.name:rows_sha(s.vector for s in layer.uv) for layer in m.uv_layers},
            'raw_positions':rows_sha(v.co for v in m.vertices),'keys':stack,
            'groups':[[[q.group,q.weight] for q in v.groups] for v in m.vertices], 'world_transform':[list(row) for row in o.matrix_world]}
def intersections(q,t,f):
    tree=BVHTree.FromPolygons(q,[v[0] for v in t],all_triangles=True)
    fs=[set(r) for r in f]
    pairs={tuple(sorted((t[i][1],t[j][1]))) for i,j in tree.overlap(tree)
           if t[i][1]!=t[j][1] and fs[t[i][1]].isdisjoint(fs[t[j][1]])}
    return tree,pairs

safe={o.name:bc.evaluated_mesh_fingerprint(o) for o in scene.objects if o.type=='MESH' and o.name not in targets}
assert len(safe)==38
if not inspect_source:
    baseline=json.load(open(snapshot_path))
    assert safe==baseline['protected']
store={}
for n,o in targets.items():
    planned_key,offsets=next(iter(data[n].items()))
    key_name=planned_key
    if not inspect_source:
        prior_names=set(baseline[n]['native_attrs']['keys'])
        actual_names=set(o.data.shape_keys.key_blocks.keys())
        new_keys=actual_names-prior_names-{'Basis'}
        assert len(new_keys)==1,(n,sorted(new_keys))
        key_name=next(iter(new_keys))
    fmt=attr(o,key_name)
    p,t,f=eval_shape(o)
    surface,collisions=intersections(p,t,f)
    if inspect_source:
        store[n]={'native_attrs':fmt,'points':p,'intersection_pairs':sorted(collisions),
                  'triangles':[row[0] for row in t] if n==body.name else None}
    else:
        before=baseline[n]
        expected=before['native_attrs']
        if not expected['keys']:
            assert list(fmt['keys'])==['Basis']
            assert fmt['keys']['Basis'][-1]==expected['raw_positions']
            fmt['keys']={}
        assert fmt==expected,n
        key=o.data.shape_keys.key_blocks[key_name]
        assert key.relative_key==o.data.shape_keys.reference_key and abs(key.value-1.)<1e-9
        control={int(k):Vector(q)*1e-6 for k,q in offsets.items()}
        delta=[a-Vector(b) for a,b in zip(p,before['points'],strict=True)]
        residual=max((q-control.get(i,Vector())).length for i,q in enumerate(delta))
        outside=max(q.length for i,q in enumerate(delta) if i not in control)
        assert residual<7e-7 and outside<7e-7,(n,residual,outside)
        assert not collisions-set(map(tuple,before['intersection_pairs'])),n
        store[n]={'max_world_residual_m':residual,'change_outside_edit_m':outside,'exact_control_count':len(control),'requested_key_name':planned_key,'saved_key_name':key_name,
                  'new_nonadjacent_triangle_intersections':0,'original_keys_preserved':list(expected['keys']),
                  'original_weights_primary_and_projection_uvs_and_slots_unchanged':True}
        if n==body.name:mouth_mesh=surface
if inspect_source:
    store['protected']=safe
else:
    src=baseline[body.name]
    old=BVHTree.FromPolygons([Vector(v) for v in src['points']],src['triangles'],all_triangles=True)
    mouth={}
    for m,ang in enumerate(((0,1,0),(0,.994,.109),(-.4,.902,.146),(.4,.902,.146),(-.48,.86,-.11),(.48,.86,-.11))):
        d=Vector(ang).normalized()
        h=d.cross(Vector((0,0,1))).normalized();u=h.cross(d).normalized()
        c=Vector((0,-.076,1.5821))-d*.14
        used=misses=0
        diff=0.
        for x in range(-173,174):
            for y in range(-30,31):
                point=c+(h*x+u*y)*.00016
                a=old.ray_cast(point,d,.24)[3]
                if a is None or a>.16:continue
                b=mouth_mesh.ray_cast(point,d,.24)[3]
                used+=1
                misses+=b is None or b>a+.017
                if b is not None:diff=max(diff,abs(a-b))
        mouth[str(m)]={'aligned_surface_rays':used,'new_deep_openings':misses,'maximum_depth_displacement_mm':diff*1000}
    assert not any(q['new_deep_openings'] for q in mouth.values())
    store={'exact_scoped_meshes':store,'protected_meshes':sorted(safe),'mouth_closure_six_views':mouth,'gate':'PASS'}
with open(report_path,'x') as f:json.dump(store,f,separators=(',',':'),default=list)
print('__ORCH_JSON__:'+json.dumps({'vertices':len(body.data.vertices),'source_only':inspect_source}))
