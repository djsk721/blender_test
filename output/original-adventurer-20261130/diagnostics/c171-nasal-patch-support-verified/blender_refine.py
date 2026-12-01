from hashlib import sha256
from mathutils.geometry import barycentric_transform
from pathlib import Path
from struct import pack

old=body.data
assert len(old.vertices)==13102 and len(old.shape_keys.key_blocks)==62
raw=[v.co.copy() for v in old.vertices]
base_faces=[tuple(q.vertices) for q in old.polygons]
old.calc_loop_triangles()
base_tri=[tuple(t.vertices) for t in old.loop_triangles]
raw_tree=BVHTree.FromPolygons(raw,base_tri,all_triangles=True)
transform=body.matrix_world.copy()
rel=transform.to_3x3()
rel_inv=rel.inverted()
assert not (old.shape_keys.animation_data and (old.shape_keys.animation_data.drivers or old.shape_keys.animation_data.nla_tracks))

def lip_depth(tree):
    vals={}
    for name,shift in (('front',0.),('left',-.25),('right',.25)):
        ray=Vector((shift,1.,0.)).normalized()
        z_values=range(158090,158410,5)
        out=set()
        for i in range(-135,136):
            for z in z_values:
                q=Vector((i*.0001,-.077,z*1e-5))-ray*.145
                hit=tree.ray_cast(q,ray,.24)[0]
                if hit is None or hit.y>-.044:
                    out.add((i,z))
        vals[name]=(len(out),sha256(repr(sorted(out)).encode()).hexdigest())
    return vals

def sig(key,indices):
    return sha256(b''.join(pack('<fff',*key.data[i].co) for i in indices)).hexdigest()

def face_uv(mesh,face,indices=None):
    verts=list(face.vertices) if indices is None else indices
    loops=list(face.loop_indices)
    at=verts.index(min(verts))
    return tuple(tuple(tuple(layer.uv[t].vector) for t in loops[at:]+loops[:at]) for layer in mesh.uv_layers)

def oriented(face):
    f=list(face)
    at=f.index(min(f))
    return tuple(f[at:]+f[:at])

def edge_modes(faces):
    modes={}
    for face in faces:
        for u,v in zip(face,(*face[1:],face[0])):
            key=tuple(sorted((u,v)))
            both=modes.setdefault(key,[0,0])
            both[int(u>v)]+=1
    return {k:tuple(v) for k,v in modes.items() if v!=[1,1]}

def allowed(i):
    x,y,z=p[i]
    if not (abs(x)<.022 and 1.608<z<1.648 and -.114<y<-.053):
        return False
    hit=origin.ray_cast(Vector((x,-.24,z)),Vector((0,1,0)),.22)[0]
    return hit is not None and abs(y-hit.y)<.0013

support={i for i in range(len(p)) if allowed(i)}
chosen={tuple(sorted(e.vertices)) for e in old.edges
        if all(i in support for i in e.vertices) and (p[e.vertices[0]]-p[e.vertices[1]]).length>.0045}
assert chosen
original_defects=edge_modes(base_faces)
original_uv={oriented(q.vertices):(q.material_index,q.use_smooth,face_uv(old,q)) for q in old.polygons}
original_weights=[tuple(sorted((g.group,g.weight) for g in q.groups)) for q in old.vertices]
prior={key.name:sig(key,range(len(raw))) for key in old.shape_keys.key_blocks}
lim=lip_depth(origin)
eye_names={'SM_Eye_Seated_L','SM_Eye_Seated_R'}
eyes={n:bc.evaluated_mesh_fingerprint(scene.objects[n]) for n in eye_names}
others={obj.name:bc.evaluated_mesh_fingerprint(obj) for obj in scene.objects if obj.type=='MESH' and obj!=body}
evaluated=body.evaluated_get(bpy.context.evaluated_depsgraph_get())
tmp=evaluated.to_mesh()
try:
    normal_matrix=rel.inverted().transposed()
    vertex_normal=[(normal_matrix@v.normal).normalized() for v in tmp.vertices]
finally:
    evaluated.to_mesh_clear()

blend=lambda coords,ids,w:sum((coords[i]*t for i,t in zip(ids,w)),Vector())
source_keys={key.name:[q.co.copy() for q in key.data] for key in old.shape_keys.key_blocks}
source_slots=[(slot.link,slot.material) for slot in body.material_slots]
frame={'min':[-.537,-.2685,0.],'max':[.537,.2685,1.79],'center':[0.,0.,.895],'size':[1.074,.537,1.79]}
focus=bc.face_focus_boxes(scene)
focus.update({'nose_profile':{'target':[0.,-.084,1.640],'offset':[.312,-.012,.007],'lens':83.},
              'nose_left_quarter':{'target':[0.,-.07,1.624],'offset':[-.168,-.25,.012],'lens':79.},
              'nose_right_quarter':{'target':[0.,-.07,1.624],'offset':[.168,-.25,.012],'lens':79.}})
def capture(label):
    return bt.render_standard_views(scene,diagnostic_render_dir,label,views=list(focus),res=(480,600),
              samples=8,focus_boxes=focus,use_gpu=True,mode='clay',verify_framing=True,comparison_bounds=frame)['renders']
baseline_render=capture('c171_nasal_support_baseline')
source_sets=[set(f) for f in faces]
source_contacts={tuple(sorted((tri_ids[i],tri_ids[j]))) for i,j in origin.overlap(origin)
                 if source_sets[tri_ids[i]].isdisjoint(source_sets[tri_ids[j]])}
report=[]
for mode,amount in [('piecewise_exact_support',0.),('curvature_supported_refinement',.72)]:
    mesh=old.copy()
    body.data=mesh
    bm=bmesh.new()
    try:
        bm.from_mesh(mesh)
        bm.verts.ensure_lookup_table()
        bm.edges.ensure_lookup_table()
        marker=bm.verts.layers.int.new('_tarin_nasal_patch_original_vertex')
        parent_tag=bm.faces.layers.int.new('_tarin_nasal_source_polygon')
        bm.faces.ensure_lookup_table()
        for f in bm.faces:
            f[parent_tag]=f.index+1
        for v in bm.verts:
            v[marker]=v.index+1
        edges=[e for e in bm.edges if tuple(sorted(v.index for v in e.verts)) in chosen]
        assert len(edges)==len(chosen)
        expanded=bmesh.ops.subdivide_edges(bm,edges=edges,cuts=1,use_grid_fill=True,smooth=0.0)
        new=[v for v in expanded['geom_inner'] if isinstance(v,bmesh.types.BMVert)]
        assert len(new)>0
        for n,v in enumerate(new,1):
            v[marker]=-n
        additions={}
        for n,v in enumerate(new,1):
            near,n0,t,dist=raw_tree.find_nearest(v.co)
            if t is None:
                raise ValueError('A split has no source triangle')
            ids=base_tri[t]
            native_weight=barycentric_transform(near,*[raw[i] for i in ids],Vector((1,0,0)),Vector((0,1,0)),Vector((0,0,1)))
            w=[max(0.,x) for x in native_weight]
            weights=[x/sum(w) for x in w]
            expected=blend(p,ids,weights)
            x,y,z=expected
            assert abs(x)<.023 and 1.606<z<1.650 and y<-.049, (n,list(expected))
            curve=Vector()
            for i,f in zip(ids,weights):
                n0=vertex_normal[i]
                curve+=n0*((p[i]-expected).dot(n0)*f)
            if curve.length>.00045:
                curve*=.00045/curve.length
            curve*=amount
            additions[-n]=(ids,weights,curve,expected)
        bm.normal_update()
        bm.to_mesh(mesh)
        mesh.update()
    finally:
        bm.free()
    try:
        attr=mesh.attributes['_tarin_nasal_patch_original_vertex']
        mapping={value.value-1:i for i,value in enumerate(attr.data) if value.value>0}
        inserted={i:additions[value.value] for i,value in enumerate(attr.data) if value.value<0}
        assert tuple(sorted(mapping))==tuple(range(len(raw))) and len(inserted)==len(additions)
        assert [l.name for l in mesh.uv_layers]==[l.name for l in old.uv_layers]
        new_stack=mesh.shape_keys
        assert [k.name for k in new_stack.key_blocks]==[k.name for k in old.shape_keys.key_blocks]
        assert all(tuple(sorted((g.group,g.weight) for g in mesh.vertices[j].groups))==original_weights[i] for i,j in mapping.items())
        for key in new_stack.key_blocks:
            coords=source_keys[key.name]
            for i,j in mapping.items():
                key.data[j].co=coords[i]
            for j,(ids,w,curve,_) in inserted.items():
                key.data[j].co=blend(coords,ids,w)+rel_inv@curve
        for q in mesh.vertices:
            q.co=new_stack.reference_key.data[q.index].co
        assert {key.name:sig(key,(mapping[i] for i in range(len(raw)))) for key in new_stack.key_blocks}==prior
        for slot,(link,material) in zip(body.material_slots,source_slots,strict=True):
            assert (slot.link,slot.material)==(link,material)
        correction_steps=[]
        for attempt in range(5):
            mesh.update()
            body.update_tag(refresh={'DATA'})
            bpy.context.view_layer.update()
            evaluated=mesh_eval(body)
            coords,t2,o2,f2,T=evaluated
            residual={j:expected+curve-coords[j] for j,(_,_,curve,expected) in inserted.items()}
            max_inserted=max(x.length for x in residual.values())
            correction_steps.append(max_inserted*1000)
            if max_inserted<=7e-7 or attempt==4:
                break
            for key in new_stack.key_blocks:
                for j,deviation in residual.items():
                    if deviation.length>1.3e-7:
                        key.data[j].co+=rel_inv@deviation
        max_original=max((coords[j]-p[i]).length for i,j in mapping.items())
        reverse={v:k for k,v in mapping.items()}
        new_defects=edge_modes(f2)
        assert all(a in reverse and b in reverse and original_defects.get(tuple(sorted((reverse[a],reverse[b]))))==mode
                   for (a,b),mode in new_defects.items())
        stable=0
        for f in mesh.polygons:
            if all(q in reverse for q in f.vertices):
                key=oriented(reverse[q] for q in f.vertices)
                if key in original_uv:
                    assert original_uv[key]==(f.material_index,f.use_smooth,face_uv(mesh,f,[reverse[q] for q in f.vertices]))
                    stable+=1
        altered_faces={q.index for q in mesh.polygons if any(i in inserted for i in q.vertices)}
        tri_areas=[.5*(coords[b]-coords[a]).cross(coords[c]-coords[a]).length for (a,b,c),owner in zip(t2,o2) if owner in altered_faces]
        assert tri_areas and min(tri_areas)>2e-12
        source_polys=[v.value-1 for v in mesh.attributes['_tarin_nasal_source_polygon'].data]
        assert len(source_polys)==len(f2) and all(0<=i<len(faces) for i in source_polys)
        next_sets=[set(q) for q in f2]
        suspicious=set()
        for i,j in T.overlap(T):
            a,b=o2[i],o2[j]
            if not ((a in altered_faces or b in altered_faces) and next_sets[a].isdisjoint(next_sets[b])):
                continue
            sa,sb=source_polys[a],source_polys[b]
            if tuple(sorted((sa,sb))) not in source_contacts and (sa==sb or source_sets[sa].isdisjoint(source_sets[sb])):
                suspicious.add(tuple(sorted((a,b))))
        support_pass=max_original<7e-7 and max_inserted<7e-7 and lip_depth(T)==lim and not suspicious
        assert others=={obj.name:bc.evaluated_mesh_fingerprint(obj) for obj in scene.objects if obj.type=='MESH' and obj!=body}
        result={'mode':mode,'technical_pass':support_pass,'inserted_vertices':len(inserted),'protected_vertices':len(mapping),
                'new_face_count':len(f2),'retained_unmodified_polygon_loops':stable,'max_original_position_delta_mm':max_original*1000,
                'max_inserted_position_error_mm':max_inserted*1000,'minimum_new_triangle_area_mm2':min(tri_areas)*1e6,
                'maximum_curvature_correction_mm':1000*max(curve.length for _,_,curve,_ in inserted.values()),
                'mouth_aperture_unchanged':lip_depth(T)==lim,'packed_key_count':len(new_stack.key_blocks),
                'inserted_precision_correction_steps_mm':correction_steps,
                'new_nonadjacent_polygon_contacts':sorted(suspicious),
                'affected_point_samples':{i:[list(ids),w,list(curve),list(q)] for i,(ids,w,curve,q) in inserted.items()}}
        if support_pass:
            result['renders']=capture(mode)
        report.append(result)
    finally:
        body.data=old
        bpy.context.view_layer.update()
        bpy.data.meshes.remove(mesh)
assert body.data is old
with open(report_path,'x') as out:
    json.dump({'source_native_edges_split':len(chosen),'source_native_vertices':len(p),'baseline_renders':baseline_render,'variants':report},out,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'variants':len(report)}))
