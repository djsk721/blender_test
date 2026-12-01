import bmesh
from hashlib import sha256
from struct import pack

initial=body.data
assert all(len(faces[i])==4 for i in (5922,5944))
candidate_faces=[tuple(faces[i]) for i in (5922,5944)]
eye_detail={
    'muzzle_front':{'target':[0.,-.076,1.584],'offset':[0.,-.298,.009],'lens':79.},
    'muzzle_three_quarter':{'target':[0.,-.076,1.584],'offset':[.142,-.279,.012],'lens':79.},
    'muzzle_profile':{'target':[0.,-.076,1.584],'offset':[.303,-.009,.011],'lens':79.},
}
frame={'min':[-.537,-.2685,0],'max':[.537,.2685,1.79],'center':[0,0,.895],'size':[1.074,.537,1.79]}
original_triangles={tuple(t) for t,j in zip(tri,tri_ids) if j in (5922,5944)}
original_region_ids={i for poly in candidate_faces for i in poly}

def weights_fingerprint(mesh):
    h=sha256()
    for vertex in mesh.vertices:
        for group in vertex.groups:h.update(pack('<iif',vertex.index,group.group,group.weight))
    return h.hexdigest()

def shape_keys_signature(mesh):
    return [(k.name,k.value,k.relative_key.name,sha256(b''.join(pack('<fff',*v.co) for v in k.data)).hexdigest())
            for k in mesh.shape_keys.key_blocks]

def intersections(mesh):
    coords,triangles,owners,polygons,bvh=mesh
    cache=[set(f) for f in polygons]
    result=set()
    for i,j in bvh.overlap(bvh):
        if owners[i]==owners[j] or not cache[owners[i]].isdisjoint(cache[owners[j]]):continue
        if not ((set(triangles[i])|set(triangles[j]))&original_region_ids):continue
        result.add(tuple(sorted((tuple(sorted(triangles[i])),tuple(sorted(triangles[j]))))))
    return result

rows={}
for m,angle in enumerate(((0,1,0),(0,.994,.109),(-.4,.902,.146),(.4,.902,.146),(-.48,.86,-.11),(.48,.86,-.11))):
    d=Vector(angle).normalized()
    r=d.cross(Vector((0,0,1))).normalized()
    v=r.cross(d).normalized()
    cam=Vector((0,-.076,1.5821))-d*.14
    samples=[]
    for i in range(-173,174):
        for j in range(-30,31):
            point=cam+(r*i+v*j)*.00016
            depth=origin.ray_cast(point,d,.24)[3]
            if depth is not None and depth<.16:samples.append((point,depth))
    rows[m]=(d,samples)
baseline_overlaps=intersections((p,tri,tri_ids,faces,origin))
baseline_keys=shape_keys_signature(initial)
baseline_weights=weights_fingerprint(initial)
trial=[]
try:
    for label,selection,method in (('original_mouth_corner',[],None),
                 ('alternate_diagonal_across_mouth_corner',candidate_faces,'ALTERNATE'),
                 ('explicit_mouth_corner_support_edge',candidate_faces,'FIXED')):
        if selection:
            local=initial.copy()
            body.data=local
            bm=bmesh.new()
            bm.from_mesh(local)
            bm.verts.ensure_lookup_table()
            wanted={frozenset(face) for face in selection}
            targets=[f for f in bm.faces if frozenset(v.index for v in f.verts) in wanted]
            assert len(targets)==2
            bmesh.ops.triangulate(bm,faces=targets,quad_method=method,ngon_method='EAR_CLIP')
            bm.to_mesh(local)
            bm.free()
            local.update()
        else:local=initial
        bpy.context.view_layer.update()
        current=mesh_eval(body)
        error=max((a-b).length for a,b in zip(current[0],p,strict=True))
        structure=(weights_fingerprint(local)==baseline_weights and shape_keys_signature(local)==baseline_keys
                    and list(local.uv_layers.keys())==list(initial.uv_layers.keys()))
        fresh=intersections(current)-baseline_overlaps
        seal={}
        for m,(d,samples) in rows.items():
            hits=[current[-1].ray_cast(point,d,.24)[3] for point,_ in samples]
            seal[m]={'rays':len(samples),'new_deep_openings':sum(b is None or b>a+.017 for b,(_,a) in zip(hits,samples))}
        newly=[t for t in current[1] if set(t)<=original_region_ids and t not in original_triangles]
        row={'label':label,'new_region_triangles':[list(t) for t in newly],'maximum_vertex_drift_m':error,
             'all_keys_vertex_groups_uv_layer_names_held':structure,'new_self_intersections':sorted(fresh),'oral_depth':seal}
        if error<7e-7 and structure and not fresh and not any(r['new_deep_openings'] for r in seal.values()):
            row['renders']=[]
            for mode in ('clay','lookdev'):
                row['renders']+=bt.render_standard_views(scene,diagnostic_render_dir,label+'_'+mode,
                    views=list(eye_detail),res=(768,672),samples=16,focus_boxes=eye_detail,
                    use_gpu=True,mode=mode,verify_framing=True,comparison_bounds=frame)['renders']
        if local!=initial:
            body.data=initial
            bpy.data.meshes.remove(local)
        trial.append(row)
    with open(report_path,'x') as f:json.dump({'source_region_triangles':sorted(original_triangles),'trials':trial},f,separators=(',',':'))
finally:
    body.data=initial
    bpy.context.view_layer.update()
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'variants':len(trial)}))
