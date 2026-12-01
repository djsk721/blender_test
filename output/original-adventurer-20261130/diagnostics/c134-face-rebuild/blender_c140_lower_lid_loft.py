import bmesh
from collections import Counter, defaultdict
from hashlib import sha256
from math import isfinite
from pathlib import Path
from mathutils import Vector


def split_open_arc(orbits, points):
    result = {}
    for side, rows in orbits.items():
        q = [points[row[7]] for row in rows]
        a,b = min(q,key=lambda v:v.x),max(q,key=lambda v:v.x)
        selected = {i for i,v in enumerate(q)
                    if v.z < a.z + (v.x-a.x)*(b.z-a.z)/(b.x-a.x) - .00045}
        start, = [i for i in selected if (i-1)%len(rows) not in selected]
        order = [(start+i)%len(rows) for i in range(len(selected))]
        assert set(order)==selected and len(order)>20
        result[side] = order
    return result


def split_polygon(old, matching, triangle_rows):
    if len(matching)==1:
        edge, midpoint = next(iter(matching.items()))
        result = []
        for t in triangle_rows:
            if set(edge)<=set(t):
                a,b,c = t
                for i,(u,v) in enumerate(zip((a,b,c),(b,c,a))):
                    if {u,v}==set(edge):
                        w = t[(i+2)%3]
                        result.extend(((u,midpoint,w),(midpoint,v,w)))
            else:
                result.append(t)
        assert len(result)==3
        return result
    assert len(matching)==2
    cycle=[]
    for a,b in zip(old,old[1:]+old[:1],strict=True):
        cycle.append(a)
        edge=tuple(sorted((a,b)))
        if edge in matching:
            cycle.append(matching[edge])
    indices=[cycle.index(i) for i in matching.values()]
    a,b=sorted(indices)
    faces=(cycle[a:b+1],cycle[b:]+cycle[:a+1])
    assert all(len(face)==4 for face in faces)
    return faces


def update_mesh_with_support(original, faces, parent_points, old_polys, old_tris, shape_state):
    clone=original.copy()
    assert clone.shape_keys and clone.shape_keys!=original.shape_keys
    clone.name='Tarin body with lower lid support'
    bm=bmesh.new()
    try:
        bm.from_mesh(clone,use_shape_key=False)
        source_layer=bm.verts.layers.int.new('TarinTemporarySourceVertexID')
        deform_layer=bm.verts.layers.deform.verify()
        bm.verts.ensure_lookup_table()
        bm.faces.ensure_lookup_table()
        vertex_ref=dict(enumerate(bm.verts))
        for i,v in vertex_ref.items():
            v[source_layer]=i
        for i,(a,b) in parent_points.items():
            x,y=vertex_ref[a],vertex_ref[b]
            c=bm.verts.new(x.co.lerp(y.co,.5))
            c[source_layer]=i
            groups = set(x[deform_layer].keys()) | set(y[deform_layer].keys())
            for group in groups:
                c[deform_layer][group] = .5*(x[deform_layer].get(group,0.)+y[deform_layer].get(group,0.))
            vertex_ref[i]=c
        bm.faces.ensure_lookup_table()
        removed=[bm.faces[i] for i in sorted(faces)]
        old_edges={edge for poly in removed for edge in poly.edges}
        bmesh.ops.delete(bm,geom=removed,context='FACES_ONLY')
        for i, matching in faces.items():
            data=old_polys[i]
            uv={name:dict(layer) for name,layer in data['uv'].items()}
            for (a,b),new in matching.items():
                for layer in uv.values():
                    layer[new]=[(u+v)*.5 for u,v in zip(layer[a],layer[b],strict=True)]
            for points in split_polygon(data['verts'],matching,old_tris[i]):
                poly=bm.faces.new([vertex_ref[j] for j in points])
                poly.material_index=data['material']
                poly.smooth=data['smooth']
                for loop in poly.loops:
                    for name,layer in uv.items():
                        loop[bm.loops.layers.uv[name]].uv=layer[loop.vert[source_layer]]
        for edge in old_edges:
            if edge.is_valid and not edge.link_faces:
                bm.edges.remove(edge)
        bm.normal_update()
        bm.to_mesh(clone)
    finally:
        bm.free()
    ids_attr=clone.attributes['TarinTemporarySourceVertexID']
    ids=[row.value for row in ids_attr.data]
    clone.attributes.remove(ids_attr)
    key_block=clone.shape_keys.key_blocks
    assert set(ids)==set(range(len(original.vertices)))|parent_points.keys()
    assert list(key_block.keys())==list(original.shape_keys.key_blocks.keys())
    for old,new in zip(original.shape_keys.key_blocks,key_block,strict=True):
        for i,src in enumerate(ids):
            if src in parent_points:
                a,b=parent_points[src]
                new.data[i].co=old.data[a].co.lerp(old.data[b].co,.5)
            else:
                new.data[i].co=old.data[src].co
        assert all(tuple(new.data[i].co)==tuple(old.data[src].co)
                   for i,src in enumerate(ids) if src<len(original.vertices))
    assert shape_state==[{k:v for k,v in row.items() if k!='coordinates_sha256'}
                        for row in shape_key_fingerprint(body)]
    clone.update()
    return clone,ids


def geometrical_overlap(sample, vertex_ids):
    _,_,owner,polygons,tree=sample
    verts=[set(vertex_ids[i] for i in poly) for poly in polygons]
    keys=[tuple(sorted(ids)) for ids in verts]
    return {tuple(sorted((keys[owner[a]],keys[owner[b]]))) for a,b in tree.overlap(tree)
            if owner[a]!=owner[b] and verts[owner[a]].isdisjoint(verts[owner[b]])}


def ocular_contacts(sample, tree, vertex_ids, zone):
    _,_,owner,polygons,skin=sample
    verts=[set(vertex_ids[i] for i in poly) for poly in polygons]
    return {(tuple(sorted(verts[owner[a]])),b) for a,b in skin.overlap(tree) if zone.intersection(verts[owner[a]])}


body=scene.objects['SM_BaseBody']
original=body.data
baseline=ear_foundation_snapshot(scene)
assert baseline==expected_geometry
assert temple_uv_snapshot(scene)==expected_uv
assert skin_finish_snapshot(scene,expected_skin)==expected_skin
original_sample=measure_mesh(body)
points,tri,owners,polygons,tree=original_sample
assert len(points)==13099
base_keys=shape_key_fingerprint(body)
old_meta=[{k:v for k,v in row.items() if k!='coordinates_sha256'} for row in base_keys]
source_coordinates=vertex_state(original)
arcs=split_open_arc(orbits,points)
wet={i for rows in orbits.values() for row in rows for i in row[7:]}
parents={}
keys_by_column={}
edge_to_mid={}
for side, columns in arcs.items():
    keys_by_column[side]={}
    for c in columns:
        a,b=orbits[side][c][6:8]
        new=len(points)+len(parents)
        parents[new]=(a,b)
        edge_to_mid[tuple(sorted((a,b)))]=new
        keys_by_column[side][c]=new
affected={}
old_patch={}
old_patch_triangles=defaultdict(list)
for face in original.polygons:
    data=source_face_data(original,face)
    verts=data['verts']
    match={}
    for a,b in zip(verts,verts[1:]+verts[:1],strict=True):
        edge=tuple(sorted((a,b)))
        if edge in edge_to_mid:
            match[edge]=edge_to_mid[edge]
    if match:
        assert len(verts)==4
        assert len(match) in (1,2)
        affected[face.index]=match
        old_patch[face.index]=data
for triangle,owner in zip(tri,owners,strict=True):
    if owner in affected:
        old_patch_triangles[owner].append(triangle)
assert len(affected)==sum(len(v)+1 for v in arcs.values())
assert sum(len(v)==1 for v in affected.values())==4
untouched=Counter(polygon_signature(source_face_data(original,face)) for face in original.polygons
                  if face.index not in affected)
external={name:isolation for name,isolation in baseline['other_meshes'].items()}
baseline_overlaps=geometrical_overlap(original_sample,list(range(len(points))))
globes={side:measure_mesh(scene.objects['SM_Eye_Seated_'+side])[-1] for side in orbits}
zone=set(parents)|{i for rows in orbits.values() for row in rows for i in row[4:7]}
previous_contacts={side:ocular_contacts(original_sample,globe,list(range(len(points))),zone)
                   for side,globe in globes.items()}

focus=bc.face_focus_boxes(scene)
frame={'min':[-.537,-.2685,0.],'max':[.537,.2685,1.79],'center':[0.,0.,.895],'size':[1.074,.537,1.79]}
detail={
    'eyes_three_quarter':{'target':[0.,-.054,1.655],'offset':[.145,-.265,.012],'lens':78.},
    'eyes_far_quarter':{'target':[0.,-.053,1.655],'offset':[-.178,-.231,.008],'lens':78.},
    'orbital_profile':{'target':[.033,-.055,1.657],'offset':[.32,-.028,.01],'lens':77.},
}


def render_portrait(label):
    images=[]
    for mode in ('clay','lookdev'):
        images.extend(bt.render_standard_views(
            scene,render_dir,label+'_'+mode,views=list(focus),res=(480,600),samples=12,
            focus_boxes=focus,use_gpu=True,mode=mode,verify_framing=True,comparison_bounds=frame)['renders'])
    images.extend(bt.render_standard_views(
        scene,render_dir,label+'_detail',views=list(detail),res=(672,624),samples=12,
        focus_boxes=detail,use_gpu=True,mode='clay',verify_framing=True,comparison_bounds=frame)['renders'])
    return [row|{'sha256':sha256(Path(row['path']).read_bytes()).hexdigest()} for row in images]


results = []
clone,ids=update_mesh_with_support(original, affected, parents, old_patch, old_patch_triangles, old_meta)
try:
    body.data=clone
    current=vertex_state(clone)
    for name in ('coordinates','deforms'):
        assert all(current[name][i]==source_coordinates[name][src] for i,src in enumerate(ids) if src<len(points)), name
    assert all(current[name]==source_coordinates[name] for name in current if name not in ('coordinates','deforms'))
    after=Counter(polygon_signature(source_face_data(clone,face),ids) for face in clone.polygons)
    assert not untouched-after
    assert [{k:v for k,v in row.items() if k!='coordinates_sha256'}
            for row in shape_key_fingerprint(body)]==old_meta
    midpoints={i:points[a].lerp(points[b],.5) for i,(a,b) in parents.items()}
    neutral=[points[i] if i<len(points) else midpoints[i] for i in ids]
    bpy.context.view_layer.update()
    actual_neutral = measure_mesh(body)[0]
    errors = [(round((a-b).length * 1000, 8), src)
              for a, b, src in zip(actual_neutral, neutral, ids, strict=True)]
    neutral_delta_mm = {
        'source_points': max(row[0] for row in errors if row[1] not in parents),
        'inserted_midpoints': max(row[0] for row in errors if row[1] in parents),
    }
    assert neutral_delta_mm['source_points'] < .0007, neutral_delta_mm
    assert neutral_delta_mm['inserted_midpoints'] < .002, neutral_delta_mm
    editable={i for side,columns in arcs.items() for c in columns for i in orbits[side][c][4:7]}
    basis=body.data.shape_keys.reference_key
    key=body.shape_key_add(name='Tarin Vey lower eyelid support',from_mix=False)
    key.relative_key=basis
    key.value=1.
    inverse=body.matrix_world.to_3x3().inverted()
    for label, strength in (('moderate', .7), ('full', 1.)):
        old,new,diagnostics=plan_tarin_lower_lid_loft(dict(enumerate(points)),orbits,arcs,strength)
        assert set(old)<=editable and set(old).isdisjoint(wet)
        assert set(new)<=set(orbits)
        assert all(set(offsets)<=set(arcs[side]) for side,offsets in new.items())
        offsets={i:Vector(d) for i,d in old.items()}
        offsets.update({keys_by_column[side][c]:Vector(d) for side,table in new.items() for c,d in table.items()})
        assert offsets and all(d.length<=.003001 and all(map(isfinite,d)) for d in offsets.values())
        for i,src in enumerate(ids):
            key.data[i].co=basis.data[i].co+inverse@offsets.get(src,Vector())
        body.update_tag(refresh={'DATA'})
        bpy.context.view_layer.update()
        changed=measure_mesh(body)
        measured={src:point for src,point in zip(ids,changed[0],strict=True)}
        assert max((measured[i]-q-offsets.get(i,Vector())).length
                   for i,q in zip(ids,actual_neutral,strict=True))<7e-7
        assert max((measured[i]-points[i]).length for i in wet)<7e-7
        new_overlap=sorted(geometrical_overlap(changed,ids)-baseline_overlaps)
        eye_touches={}
        clearances={}
        for side,globe in globes.items():
            eye_touches[side] = sorted(ocular_contacts(changed,globe,ids,zone)-previous_contacts[side])
            # Sharing the fixed wet border is an intended contact; skin outside that band cannot newly cross.
            eye_touches[side] = [pair for pair in eye_touches[side] if wet.isdisjoint(pair[0])]
            low=[]
            for c,index in keys_by_column[side].items():
                q=measured[index]
                closest,normal,_,_=globe.find_nearest(q)
                low.append((q-closest).dot(normal)*1000.)
            clearances[side]=[min(low),max(low)]
        checks={
            'no_new_exterior_self_intersections':not new_overlap,
            'no_new_dry_globe_intersection':not any(eye_touches.values()),
            'new_dry_support_outside_globe':min(a for a,b in clearances.values()) >= -.04,
            'no_change_to_mouth_closure':oral_counts(changed[-1])==baseline['mouth_aperture'],
            'eye_scar_and_external_meshes_exact':all(bc.evaluated_mesh_fingerprint(scene.objects[name])==v
                                                      for name,v in external.items()),
            'sealed_wet_edges':True,
            'packed_brow_unchanged':temple_uv_snapshot(scene)['packed_image_sha256']==expected_uv['packed_image_sha256'],
        }
        report={'label':label,'strength':strength,'technical_pass':all(checks.values()),'checks':checks,
                'new_overlaps':new_overlap,'new_globe_contacts':eye_touches,'new_support_clearances_mm':clearances,
                'new_loop_vertices':len(parents),'added_shape_key':key.name,
                'neutral_position_delta_mm':neutral_delta_mm,
                'old_unchanged_face_count':sum(untouched.values()),'native_diagnostics':diagnostics,
                'offsets_world_mm':{i:list(d*1000.) for i,d in offsets.items()}}
        if report['technical_pass']:
            report['renders'] = render_portrait(label)
        results.append(report)
finally:
    body.data=original
    bpy.context.view_layer.update()
    bpy.data.meshes.remove(clone)
assert shape_key_fingerprint(body)==base_keys
assert measure_mesh(body)[0]==points
results.insert(0, {'label': 'source', 'technical_pass': True, 'renders': render_portrait('source')})
with open(report_path,'x') as output:
    json.dump({'source_restored':True,'active_columns':arcs,'source_vertex_ids':ids,
               'inserted_vertex_parents':parents,'variants':results},output)
print('__ORCH_JSON__:'+json.dumps({'source_restored':True,'passing_variants':[r['label'] for r in results if r['technical_pass']]}))
