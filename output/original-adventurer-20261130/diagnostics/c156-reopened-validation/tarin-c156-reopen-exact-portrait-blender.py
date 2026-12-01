from hashlib import sha256
from mathutils import Matrix,Vector
from mathutils.bvhtree import BVHTree
from struct import pack

body=scene.objects['SM_BaseBody']; native=body.data
D=json.load(open(transfer_path))
name,delta=next(iter(D['SM_BaseBody'].items()))
delta={int(i):Vector(v)*.000001 for i,v in delta.items()}
optics={n:scene.objects[n] for n in D['eye_world_matrices']}

def evaluate(o):
    ev=o.evaluated_get(bpy.context.evaluated_depsgraph_get());me=ev.to_mesh()
    try:
        me.calc_loop_triangles()
        return [ev.matrix_world@v.co for v in me.vertices],[(tuple(t.vertices),t.polygon_index) for t in me.loop_triangles],[list(f.vertices) for f in me.polygons]
    finally:ev.to_mesh_clear()

def packed_coords(seq):
    h=sha256()
    for v in seq:h.update(pack('<fff',*v))
    return h.hexdigest()

def mesh_native_hash(o):
    m=o.data; h=sha256()
    vals=[]
    for v in m.vertices:vals.extend(v.co)
    h.update(pack('<'+'f'*len(vals),*vals))
    for f in m.polygons:h.update(pack('<'+'I'*(2+len(f.vertices)),f.material_index,len(f.vertices),*f.vertices))
    for layer in m.uv_layers:
        for uv in layer.uv:h.update(pack('<ff',*uv.vector))
    for material in m.materials:h.update((material.name if material else '').encode()+b'\0')
    return h.hexdigest()

def outline_hash(m):
    h=sha256()
    for f in m.polygons:h.update(pack('<'+'I'*(2+len(f.vertices)),f.material_index,len(f.vertices),*f.vertices))
    for layer in m.uv_layers:
        for uv in layer.uv:h.update(pack('<ff',*uv.vector))
    for v in m.vertices:
        for w in v.groups:h.update(pack('<IIf',v.index,w.group,w.weight))
    return h.hexdigest()

coords,tris,polys=evaluate(body)
assert len(coords)==13102 and len(polys)==14398
meta={q.name:[q.relative_key.name,q.value,q.mute,q.vertex_group,q.slider_min,q.slider_max,packed_coords(v.co for v in q.data)] for q in native.shape_keys.key_blocks if q.name!=name}
static={o.name:bc.evaluated_mesh_fingerprint(o) for o in scene.objects if o.type=='MESH' and o!=body and o.name not in optics}
assert len(static)==42-len(optics)
def optic_deformation_signature(o):
    g=o.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me=g.to_mesh()
    try:
        return packed_coords(v.co for v in me.vertices)
    finally:
        g.to_mesh_clear()
inner={n:{'transform':[list(row) for row in o.matrix_world],'local_geometry_uv_and_material':mesh_native_hash(o),
          'evaluated_local_shape':optic_deformation_signature(o)} for n,o in optics.items()}
zone=set(i for i,f in enumerate(polys) if set(f)&delta.keys())
P=[set(f) for f in polys]
T=BVHTree.FromPolygons(coords,[r[0] for r in tris],all_triangles=True)
intersections=sorted({tuple(sorted((tris[i][1],tris[j][1]))) for i,j in T.overlap(T) if tris[i][1]!=tris[j][1] and
                      (tris[i][1] in zone or tris[j][1] in zone) and P[tris[i][1]].isdisjoint(P[tris[j][1]])})

if inspect_source:
    found={'coords':[list(v) for v in coords],'triangles':[r[0] for r in tris],'stack':meta,'protected':static,'optics':inner,'new_region_intersections':intersections,'topology_uv_and_weights':outline_hash(native)}
else:
    source=json.load(open(snapshot_path))
    assert source['protected']==static and source['stack']==meta and outline_hash(native)==source['topology_uv_and_weights']
    assert len(native.shape_keys.key_blocks)==51 and len(meta)==50 and native.shape_keys.key_blocks.get(name) is not None
    k=native.shape_keys.key_blocks[name]; assert k.relative_key==native.shape_keys.reference_key and abs(k.value-1.)<1e-7
    actual={i:(v-Vector(q)) for i,(v,q) in enumerate(zip(coords,source['coords'],strict=True))}
    max_err=max((actual[i]-v).length for i,v in delta.items())
    outside=max(q.length for i,q in actual.items() if i not in delta)
    assert max_err<7e-7 and outside<7e-7
    retinal={}
    for n,details in inner.items():
        prior=source['optics'][n]
        before=Matrix(prior['transform'])
        candidate_matrix=Matrix(details['transform'])
        wanted=Matrix(D['eye_world_matrices'][n])
        assert max(abs(x-y) for a,b in zip(candidate_matrix,wanted) for x,y in zip(a,b))<1e-7
        translation=candidate_matrix.translation-before.translation
        assert abs(translation.x)<1e-8 and abs(translation.z)<1e-8
        assert abs(translation.y-D['optical_translation_y_mm']*1e-3)<1e-7
        assert all(abs(candidate_matrix[i][j]-before[i][j])<1e-7 for i in range(3) for j in range(3))
        assert details['local_geometry_uv_and_material']==prior['local_geometry_uv_and_material']
        assert details['evaluated_local_shape']==prior['evaluated_local_shape']
        retinal[n]={'world_y_shift_mm':translation.y*1000,'original_optic_mesh_uv_and_material_unchanged':True,
                    'same_gaze_rotation_and_scale':True}
    source_vectors=[Vector(co) for co in source['coords']]
    matched_triples={tuple(pair) for pair in source['triangles'] if set(pair)&delta.keys()}
    matched_triples.update(row for row,owner in tris if set(row)&delta.keys())
    ratios=[]
    normals=[]
    new_degenerate=0
    for i,j,k in sorted(matched_triples):
        initial=(source_vectors[j]-source_vectors[i]).cross(source_vectors[k]-source_vectors[i])
        final=(coords[j]-coords[i]).cross(coords[k]-coords[i])
        if initial.length<2e-12:
            continue
        ratios.append(final.length/initial.length)
        if final.length<2e-12:
            new_degenerate+=1
        else:
            normals.append(initial.normalized().dot(final.normalized()))
    triangle_quality={'comparable_triangles':len(ratios),'min_area_ratio':min(ratios),
                      'min_normal_dot':min(normals),'new_degenerate_triangles':new_degenerate,
                      'newly_inverted_triangles':sum(n<=0. for n in normals)}
    base_tree=BVHTree.FromPolygons([Vector(x) for x in source['coords']],source['triangles'],all_triangles=True)
    mouth={}
    for m,angle in enumerate(((0,1,0),(0,.994,.109),(-.4,.902,.146),(.40,.902,.146),(-.48,.86,-.11),(.48,.86,-.11))):
        d=Vector(angle).normalized();h=d.cross(Vector((0,0,1))).normalized();u=h.cross(d).normalized()
        cam=Vector((0,-.076,1.5821))-d*.14
        used=gaps=0; largest=0.
        for i in range(-173,174):
            for j in range(-30,31):
                point=cam+(h*i+u*j)*.00016
                a=base_tree.ray_cast(point,d,.24)[3]
                if a is None or a>.16:continue
                b=T.ray_cast(point,d,.24)[3]
                used+=1
                if b is None or b>a+.017:gaps+=1
                if b is not None:largest=max(largest,abs(b-a))
        mouth[str(m)]={'reference_surface_hits':used,'new_deep_openings':gaps,'largest_depth_displacement_mm':largest*1000}
    from pathlib import Path
    preview_path=Path(transfer_path).with_name('face-native-c154-portrait-preview-study.json')
    preview=json.loads(preview_path.read_text())['ckpt_154']['form']['variants'][0]['exact_mouth_lattice']
    assert set(preview)==set(mouth)
    for i,measured in mouth.items():
        expected=preview[i]
        actual_difference=abs(measured['largest_depth_displacement_mm']-expected['maximum_depth_change_mm'])
        matches=(measured['reference_surface_hits']==expected['rays'] and
                 actual_difference<.001 and measured['new_deep_openings']==expected['new_deep_mouth_openings']==0)
        measured['matches_verified_preview']=matches
        measured['maximum_difference_from_verified_preview_mm']=actual_difference
    new_intersections=[a for a in intersections if a not in source['new_region_intersections']]
    found={'exact_editable_controls':len(delta),'max_native_world_transfer_error_m':max_err,'maximum_outside_change_m':outside,
           'all_outer_meshes_unchanged':static,'mouth_validation':mouth,'relocated_optics':retinal,'added_body_triangle_overlaps':new_intersections,
           'source_topology_uv_groups_preserved':True,'retained_original_shape_keys':len(meta),'edited_triangle_quality':triangle_quality,
           'gate':'PASS' if not new_intersections and not new_degenerate and all(n>0 for n in normals) and all(r['new_deep_openings']==0 and r['matches_verified_preview'] for r in mouth.values()) else 'FAIL'}
with open(report_path,'x') as f:json.dump(found,f,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(coords),'faces':len(polys),'source_only':inspect_source}))
