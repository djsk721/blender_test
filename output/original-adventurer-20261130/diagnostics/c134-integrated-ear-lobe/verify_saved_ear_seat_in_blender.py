from collections import Counter,defaultdict
from hashlib import sha256
from itertools import chain
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from struct import pack

body=scene.objects['SM_BaseBody']
source_plan=json.load(open(transfer_path))['ckpt_134']['form']
shape_report=json.load(open(fairing_path))['ckpt_134']['form']['localized_ear_seat_fairing']
plan=source_plan['mesh']
ears={name:scene.objects[name] for name in source_plan['ear_shape_tables']}
retained=plan['retained_source_vertex_ids']
retained_faces=plan['retained_source_polygon_ids']
face_len=len(retained_faces)
tuned={int(k):Vector(v)*1e-6 for k,v in shape_report['world_offset_um'].items()}
keyname=shape_report['editable_basis_relative_key']

def evaluate(obj):
    eo=obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me=eo.to_mesh()
    try:
        me.calc_loop_triangles()
        return [eo.matrix_world@v.co for v in me.vertices],[(tuple(t.vertices),t.polygon_index) for t in me.loop_triangles],[tuple(f.vertices) for f in me.polygons]
    finally:
        eo.to_mesh_clear()

def digest_vectors(rows):
    h=sha256()
    for v in rows:
        h.update(pack('<'+'f'*len(v),*v))
    return h.hexdigest()

def key_signatures(obj,indices,excluded=None):
    return {k.name:{'properties':[k.relative_key.name,k.value,k.mute,k.vertex_group,k.slider_min,k.slider_max,k.interpolation],
            'data_hash':digest_vectors(k.data[j].co for j in indices)}
            for k in obj.data.shape_keys.key_blocks if k.name!=excluded}

def group_signatures(obj,indices):
    return [list((g.group,g.weight) for g in obj.data.vertices[i].groups) for i in indices]

def matched_uv(obj,polygon_indices):
    h=sha256()
    for layer in obj.data.uv_layers:
        h.update(layer.name.encode()+b'\0')
        for i in polygon_indices:
            for j in obj.data.polygons[i].loop_indices:
                h.update(pack('<ff',*layer.uv[j].vector))
    return h.hexdigest()

def proof_pose(ear):
    return [list(row) for row in ear.matrix_world]

def overlap_faces(body_world,triangles,faces):
    tree=BVHTree.FromPolygons(body_world,[t[0] for t in triangles],all_triangles=True)
    vertices=[set(f) for f in faces]
    pairs={tuple(sorted((triangles[i][1],triangles[j][1]))) for i,j in tree.overlap(tree)
           if triangles[i][1]!=triangles[j][1] and vertices[triangles[i][1]].isdisjoint(vertices[triangles[j][1]])}
    return tree,sorted(pairs)

def edge_modes(faces):
    modes=defaultdict(list)
    for row in faces:
        for a,b in zip(row,row[1:]+row[:1]):
            modes[tuple(sorted((a,b)))].append(a<b)
    return {','.join(str(i) for i in e):[len(s),sum(s)] for e,s in modes.items() if len(s)!=2 or sum(s)!=1}

scope={body.name,*ears}
others={o.name:bc.evaluated_mesh_fingerprint(o) for o in scene.objects if o.type=='MESH' and o.name not in scope}
assert len(others)==40
P,T,F=evaluate(body)
tree,cross=overlap_faces(P,T,F)
if inspect_source:
    assert len(P)==12353 and len(F)==12677
    detail={'scene_protection':others,'source_world':P,'source_triangles':[row[0] for row in T],
            'source_intersections':cross,'source_edge_modes':edge_modes(F),'source_faces':[F[i] for i in retained_faces],
            'retained_key_signatures':key_signatures(body,retained),'group_signatures':group_signatures(body,retained),
            'original_uv_digest':matched_uv(body,retained_faces),'material_sequence':[a.name for a in body.data.materials],
            'ears':{n:{'matrix':proof_pose(ear),'positions':evaluate(ear)[0],
               'key_signatures':key_signatures(ear,range(len(ear.data.vertices))),
               'uv_digest':matched_uv(ear,range(len(ear.data.polygons))),'geometry_intersections':overlap_faces(*evaluate(ear))[1]}
               for n,ear in ears.items()}}
else:
    source=json.load(open(snapshot_path))
    assert len(P)==13102 and len(F)==14398 and source['scene_protection']==others
    assert len(body.data.shape_keys.key_blocks)==39 and len(source['retained_key_signatures'])==38
    assert key_signatures(body,range(len(retained)),keyname)==source['retained_key_signatures']
    weights=[[[a,b] for a,b in row] for row in group_signatures(body,range(len(retained)))]
    assert weights==source['group_signatures'] and matched_uv(body,range(face_len))==source['original_uv_digest']
    assert [a.name for a in body.data.materials]==source['material_sequence']
    assert len(body.vertex_groups)==13
    mapping={j:i for i,j in enumerate(retained)}
    assert F[:face_len]==[tuple(mapping[j] for j in row) for row in source['source_faces']]
    assert F[face_len:]==[tuple(row) for row in plan['added_mesh_faces']]
    max_error=max((q-Vector(v)-tuned.get(i,Vector())).length for i,(q,v) in enumerate(zip(P,
            [source['source_world'][j] for j in retained]+plan['added_world_vertices_m'],strict=True)))
    assert max_error<7e-7,max_error
    old_pairs={tuple(a) for a in source['source_intersections']}
    added=[a for a in cross if max(a)>=face_len or tuple(retained_faces[i] for i in a) not in old_pairs]
    assert not added,added[:10]
    for pair,mode in edge_modes(F).items():
        a,b=map(int,pair.split(','))
        assert b<len(retained) and source['source_edge_modes'].get(','.join(str(j) for j in (retained[a],retained[b])))==mode
    for layer in body.data.uv_layers:
        coords=[list(layer.uv[j].vector) for i in range(face_len,len(F)) for j in body.data.polygons[i].loop_indices]
        target=source_plan['new_polygon_uv_values_in_loop_order'][layer.name]
        assert len(coords)==len(target) and max(abs(a-b) for rows in zip(coords,target) for a,b in zip(*rows))<7e-7
    patch_ears={}
    for name,ear in ears.items():
        baseline=source['ears'][name]
        a,b,c=evaluate(ear)
        e_key,tab=next(iter(source_plan['ear_shape_tables'][name].items()))
        error=max((p-Vector(old)-Vector(tab.get(str(i),(0,0,0)))*1e-6).length for i,(p,old) in enumerate(zip(a,baseline['positions'],strict=True)))
        assert error<7e-7 and proof_pose(ear)==baseline['matrix']
        assert key_signatures(ear,range(len(a)),e_key)==baseline['key_signatures']
        assert matched_uv(ear,range(len(c)))==baseline['uv_digest']
        ear_tree,new=overlap_faces(a,b,c)
        assert not set(map(tuple,new))-set(map(tuple,baseline['geometry_intersections']))
        patch_ears[name]={'world_error_m':error,'new_editable_controls':len(tab),'retained_keys':len(baseline['key_signatures']),
                          'head_contact_triangle_pairs':len(ear_tree.overlap(tree))}
        assert patch_ears[name]['head_contact_triangle_pairs']>300
    ref=BVHTree.FromPolygons([Vector(a) for a in source['source_world']],source['source_triangles'],all_triangles=True)
    mouth={}
    for k,ang in enumerate(((0,1,0),(0,.994,.109),(-.4,.902,.146),(.4,.902,.146),(-.48,.86,-.11),(.48,.86,-.11))):
        d=Vector(ang).normalized();h=d.cross(Vector((0,0,1))).normalized();u=h.cross(d).normalized()
        camera=Vector((0,-.076,1.5821))-d*.14
        rays=misses=0;delta=0.
        for i in range(-173,174):
            for j in range(-30,31):
                org=camera+(h*i+u*j)*.00016
                before=ref.ray_cast(org,d,.24)[3]
                if before is None or before>.16:continue
                after=tree.ray_cast(org,d,.24)[3]
                rays+=1
                if after is None or after>before+.017:misses+=1
                if after is not None:delta=max(delta,abs(after-before))
        mouth[str(k)]={'rays':rays,'openings':misses,'maximum_depth_displacement_mm':delta*1000}
    assert not any(q['openings'] or q['maximum_depth_displacement_mm']>.0005 for q in mouth.values())
    detail={'gate':'PASS','protected_meshes':sorted(others),'maximum_position_error_m':max_error,
            'retained_vertices_and_polygons':[len(retained),face_len],'correct_natively_copied_shape_keys':38,
            'native_patch_counts':[len(P)-len(retained),len(F)-face_len],'all_native_uv_data_verified':True,
            'new_head_surface_intersections':added,'protected_existing_face_and_mouth':mouth,
            'round_lobe_validation':patch_ears,'retopologized_local_fairing_controls':len(tuned)}
with open(report_path,'x') as f:
    json.dump(detail,f,separators=(',',':'),default=list)
print('__ORCH_JSON__:'+json.dumps({'vertices':len(P),'source_only':inspect_source}))
