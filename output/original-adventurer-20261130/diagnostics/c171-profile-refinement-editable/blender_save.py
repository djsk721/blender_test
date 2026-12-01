from hashlib import sha256
from math import isfinite
from mathutils.geometry import barycentric_transform
from pathlib import Path
from struct import pack

receipt=json.loads(Path(plan_receipt_path).read_text())
assert receipt['candidate_sha256']==expected_sha
assert receipt['response']['effective_model_id']=='openai/gpt-6.2-sol#high'
assert set(receipt['response']['native_skills_loaded'])=={'character-artist','sculpting','retopology'}
registered=json.loads(Path(orbital_path).read_text())['ckpt_170']['form']['orbital_ring_rows']
source_orbital_locks={i for columns in registered.values() for row in columns.values() for i in row['ids']}
seal=json.loads(Path(seal_path).read_text())['SM_BaseBody']
source_mouth_locks={int(i) for key in seal.values() for i in key if int(i) not in source_orbital_locks}
assert len(source_mouth_locks)==15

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
focus.update({'muzzle_front':{'target':[0.,-.076,1.584],'offset':[0.,-.298,.009],'lens':79.},
              'muzzle_profile':{'target':[0.,-.076,1.584],'offset':[.303,-.009,.011],'lens':79.},
              'muzzle_quarter':{'target':[0.,-.076,1.584],'offset':[.142,-.279,.012],'lens':79.}})
def capture(label):
    return bt.render_standard_views(scene,diagnostic_render_dir,label,views=list(focus),res=(480,600),
              samples=8,focus_boxes=focus,use_gpu=True,mode='clay',verify_framing=True,comparison_bounds=frame)['renders']
def closed_mouth_samples(tree):
    counts={}
    for name,orientation in (
            ('front',(0,1,0)),('high',(0,.994,.109)),
            ('left',(-.4,.902,.146)),('right',(.4,.902,.146)),
            ('low_left',(-.48,.86,-.11)),('low_right',(.48,.86,-.11))):
        d=Vector(orientation).normalized()
        h=d.cross(Vector((0,0,1))).normalized()
        u=h.cross(d).normalized()
        cam=Vector((0,-.076,1.5821))-d*.14
        total=gaps=0
        for i in range(-173,174):
            for j in range(-30,31):
                q=cam+(h*i+u*j)*.00016
                before=origin.ray_cast(q,d,.24)[3]
                if before is None or before>=.16:
                    continue
                more=tree.ray_cast(q,d,.24)[3]
                total+=1
                gaps+=more is None or more>before+.017
        counts[name]={'samples':total,'new_deep_hits':gaps}
    return counts

def profile_coordinates(tree):
    measured={}
    for x in (0,4,8,12,18,24):
        measured[str(x)]={}
        for z10 in (*range(15490,15819,4),*range(16100,16349,4)):
            hit,_,idx,_=tree.ray_cast(Vector((x*.001,-.24,z10*.0001)),Vector((0,1,0)),.24)
            if hit is not None:
                measured[str(x)][str(z10*.1)]={'depth_mm':hit.y*1000,'first_triangle':idx}
    return measured

profile_report=[]
def sculpt_profile(label, mesh, start, mapping):
    coords,triangles,owners,polys,before=start
    adjacency={i:set() for i in range(len(coords))}
    for e in mesh.edges:
        a,b=e.vertices
        adjacency[a].add(b)
        adjacency[b].add(a)
    surface={}
    for i,point in enumerate(coords):
        x,y,z=point
        if not (abs(x)<.028 and -.123<y<-.027 and (1.548<z<1.581 or 1.610<z<1.634)):
            continue
        hit,n,_,_=before.ray_cast(Vector((x,-.24,z)),Vector((0,1,0)),.245)
        if hit is not None and n is not None:
            surface[i]={'front_gap_mm':abs(point.y-hit.y)*1000,'front_normal':list(n)}
    locked={mapping[i] for i in source_orbital_locks|source_mouth_locks}
    locked.update(i for i,q in enumerate(coords) if (1.5801<q.z<1.5844 and abs(q.x)<.026))
    raw,labels=plan_profile(coords,adjacency,surface,locked,1.0)
    assert raw and set(raw)==set(labels) and not (set(raw)&locked)
    edits={}
    for i,v in raw.items():
        assert type(i) is int and i in surface
        delta=Vector(v)
        assert all(isfinite(k) for k in delta) and delta.length<=.003101
        x,y,z=coords[i]
        assert (abs(x)<.013001 and 1.610<=z<=1.634) or (abs(x)<.027001 and 1.548<=z<=1.580)
        if delta.length>5e-7:
            edits[i]=Vector(round(k*1e6)*1e-6 for k in delta)
    ranges=[(a,b,c,(coords[b]-coords[a]).cross(coords[c]-coords[a])) for a,b,c in triangles if {a,b,c}&edits.keys()]
    adjusted=set()
    for _ in range(9):
        offenders=set()
        for a,b,c,n in ranges:
            if n.length<2e-12:
                continue
            v0,v1,v2=(coords[i]+edits.get(i,Vector()) for i in (a,b,c))
            m=(v1-v0).cross(v2-v0)
            if m.length<.14*n.length or m.dot(n)<.10*m.length*n.length:
                offenders.update({a,b,c}&edits.keys())
        if not offenders:
            break
        adjacent={j for i in offenders for j in adjacency[i] if j in edits}-offenders
        adjusted.update(offenders|adjacent)
        for i in offenders|adjacent:
            strength=.64 if i in offenders else .88
            edits[i]=Vector(round(k*strength*1e6)*1e-6 for k in edits[i])
    raw_key_names=[k.name for k in mesh.shape_keys.key_blocks]
    active=bpy.context.view_layer.objects.active
    old_index=body.active_shape_key_index
    key=body.shape_key_add(name='TMP Tarin measured profile transitions',from_mix=False)
    initial_shape=mesh.shape_keys.reference_key
    key.relative_key=initial_shape
    key.value=1.
    try:
        for i,q in enumerate(initial_shape.data):
            key.data[i].co=q.co+rel_inv@edits.get(i,Vector())
        mesh.update()
        body.update_tag(refresh={'DATA'})
        bpy.context.view_layer.update()
        positions,t2,o2,f2,tree=mesh_eval(body)
        assert polys==f2
        assert max((positions[i]-coords[i]).length for i in locked)<5e-7
        error=max((positions[i]-coords[i]-delta).length for i,delta in edits.items())
        base_sets=[set(f) for f in polys]
        def overlaps(t,ids):
            found=set()
            for i,j in t.overlap(t):
                a,b=ids[i],ids[j]
                if a!=b and base_sets[a].isdisjoint(base_sets[b]):
                    found.add(tuple(sorted((a,b))))
            return found
        new_overlaps=sorted(overlaps(tree,o2)-overlaps(before,owners))
        inverted=[]
        for a,b,c,n in ranges:
            if n.length<2e-12:
                continue
            m=(positions[b]-positions[a]).cross(positions[c]-positions[a])
            if m.length<2e-12 or m.dot(n)<=0:
                inverted.append((a,b,c))
        shut=closed_mouth_samples(tree)
        aperture=lip_depth(tree)
        visual_pass=(not new_overlaps and not inverted and error<7e-7
                     and not any(q['new_deep_hits'] for q in shut.values()) and max(v[0]*.005 for v in aperture.values())<=.04)
        assert others=={obj.name:bc.evaluated_mesh_fingerprint(obj) for obj in scene.objects if obj.type=='MESH' and obj!=body}
        result={'label':label,'technical_pass':visual_pass,'vertex_count':len(positions),'face_count':len(f2),
                'profile_edited_vertices':len(edits),'conditioned_neighbor_ids':sorted(adjusted),'saved_optics_and_outside_meshes':len(others),
                'retained_source_shape_keys':len(raw_key_names),'max_exact_transfer_error_mm':error*1000,
                'oral_depth_by_view':shut,'absolute_oral_aperture_mm2':{name:v[0]*.005 for name,v in aperture.items()},
                'new_overlap_pairs':new_overlaps,'new_inverted_or_collapsed_triangles':inverted,
                'before_profile':profile_coordinates(before),'after_profile':profile_coordinates(tree),
                'offsets_world_um':{i:[round(k*1e6) for k in v] for i,v in edits.items()}}
        if label=='profile_refined_nose_cage':
            prior=json.loads(Path(verified_profile_path).read_text())['ckpt_171']
            assert prior['sha256']==expected_sha
            target=next(r for r in prior['form']['variants'] if r['label']==label)
            assert visual_pass and target['technical_pass']
            assert {str(i):v for i,v in result['offsets_world_um'].items()}==target['offsets_world_um']
            assert result['face_count']==target['face_count'] and result['vertex_count']==target['vertex_count']
            blind=json.loads(Path(independent_review_path).read_text())
            findings=json.loads(blind['results']['text'])
            assert blind['source_sha256']==expected_sha and blind['variants'][findings['preferred_candidate']]==label
            assert findings['visibly_meaningful_difference']=={'close_up':True,'whole_head':False}
            key.name='Tarin measured profile refinement'
            assert key.name=='Tarin measured profile refinement'
            destination=Path(editable_candidate)
            assert not destination.exists()
            destination.parent.mkdir(parents=True,exist_ok=True)
            status=bpy.ops.wm.save_as_mainfile(filepath=str(destination),check_existing=False,copy=True)
            assert 'FINISHED' in status and destination.stat().st_size>1000
            result['saved_source_file']=str(destination)
            result['saved_source_sha256']=sha256(destination.read_bytes()).hexdigest()
            result['editable_shape_key']=key.name
            result['independent_comparison_session']=blind['results']['session_id']
        profile_report.append(result)
    finally:
        body.shape_key_remove(key)
        body.active_shape_key_index=old_index
        bpy.context.view_layer.objects.active=active
        bpy.context.view_layer.update()
    assert raw_key_names==[k.name for k in mesh.shape_keys.key_blocks]

baseline_render=[]

source_sets=[set(f) for f in faces]
source_contacts={tuple(sorted((tri_ids[i],tri_ids[j]))) for i,j in origin.overlap(origin)
                 if source_sets[tri_ids[i]].isdisjoint(source_sets[tri_ids[j]])}
report=[]
for mode,amount in [('curvature_supported_refinement',.72)]:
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
            sculpt_profile('profile_refined_nose_cage',mesh,evaluated,mapping)
        report.append(result)
    finally:
        body.data=old
        bpy.context.view_layer.update()
        bpy.data.meshes.remove(mesh)
assert body.data is old
with open(report_path,'x') as out:
    json.dump({'source_native_edges_split':len(chosen),'source_native_vertices':len(p),'baseline_renders':baseline_render,'support_topology':report,'variants':profile_report,'native_author_session':receipt['response']['session_id']},out,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'variants':len(report)}))
