from hashlib import sha256
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from struct import pack

doc=json.load(open(transfer_path))
planned_scope=sorted(doc['edits_by_mesh'])
scope={'SM_BaseBody'}
assert planned_scope==['SM_BaseBody','SM_Brow_HealedCut_R']
doc['edits_by_mesh']={name:doc['edits_by_mesh'][name] for name in scope}

def read_mesh(o):
    evaluated=o.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh=evaluated.to_mesh()
    try:
        mesh.calc_loop_triangles()
        return ([evaluated.matrix_world@v.co for v in mesh.vertices],
                [tuple(t.vertices) for t in mesh.loop_triangles],
                [tuple(p.vertices) for p in mesh.polygons])
    finally:
        evaluated.to_mesh_clear()

def unpack_body(o,new_control):
    h=sha256()
    for polygon in o.data.polygons:
        h.update(pack('<ii',len(polygon.vertices),polygon.material_index))
        h.update(pack('<'+'i'*len(polygon.vertices),*polygon.vertices))
    for layer in o.data.uv_layers:
        h.update(layer.name.encode()+b'\0')
        for uv in layer.uv:h.update(pack('<ff',*uv.vector))
    for v in o.data.vertices:
        for g in v.groups:h.update(pack('<iif',v.index,g.group,g.weight))
    for m in o.data.materials:h.update((m.name if m else '').encode()+b'\0')

    def shape_digest(key):
        digest=sha256()
        for v in key.data:digest.update(pack('<fff',*v.co))
        return digest.hexdigest()

    values={k.name:[k.relative_key.name,k.value,k.vertex_group,k.mute,k.slider_min,k.slider_max,shape_digest(k)]
            for k in o.data.shape_keys.key_blocks if k.name!=new_control}
    return {'structural_hash':h.hexdigest(),'matrix':[list(row) for row in o.matrix_world],'original_keys':values}

protected={o.name:bc.evaluated_mesh_fingerprint(o) for o in scene.objects if o.type=='MESH' and o.name not in scope}
assert len(protected)==43-len(scope)
active={}
for name,shape in doc['edits_by_mesh'].items():
    key_name,offsets=next(iter(shape.items()))
    o=scene.objects[name]
    v,t,polys=read_mesh(o)
    active[name]={'coordinates':[list(q) for q in v],'triangles':t,'polygons':polys,'evidence':unpack_body(o,key_name)}

if inspect_source:
    result={'scoped':active,'protected':protected}
else:
    source=json.load(open(snapshot_path))
    assert source['protected']==protected
    report={}
    for name,shape in doc['edits_by_mesh'].items():
        target=active[name]
        old=source['scoped'][name]
        assert old['evidence']==target['evidence']
        assert [list(v) for v in target['polygons']]==old['polygons']
        name_key,offsets=next(iter(shape.items()))
        mesh=scene.objects[name].data
        key=mesh.shape_keys.key_blocks[name_key]
        assert key.relative_key==mesh.shape_keys.reference_key and abs(key.value-1.)<1e-7
        raw=[Vector(q) for q in old['coordinates']]
        new=[Vector(q) for q in target['coordinates']]
        planned={int(i):Vector(v)*1e-6 for i,v in offsets.items()}
        differences=[b-a for a,b in zip(raw,new,strict=True)]
        error=max((d-planned.get(i,Vector())).length for i,d in enumerate(differences))
        assert error<7e-7
        before={tuple(r) for r in old['triangles']}
        after=set(target['triangles'])
        ratios=[]
        signs=[]
        for i,j,k in sorted(before|after):
            if not {i,j,k}&planned.keys():continue
            norma=(raw[j]-raw[i]).cross(raw[k]-raw[i])
            normb=(new[j]-new[i]).cross(new[k]-new[i])
            if norma.length<=2e-12:continue
            assert normb.length>2e-12
            ratios.append(normb.length/norma.length)
            signs.append(normb.normalized().dot(norma.normalized()))
        assert min(signs)>0
        report[name]={'edited_controls':len(planned),'max_offset_error_m':error,'existing_keys_verified':len(old['evidence']['original_keys']),
                      'identical_native_topology_uv_material_indices_and_weights':True,
                      'tested_triangle_count':len(signs),'newly_inverted_triangles':0,'newly_collapsed_triangles':0,
                      'minimum_normal_dot':min(signs),'minimum_area_ratio':min(ratios)}
    B=scene.objects['SM_BaseBody']
    S=scene.objects['SM_Brow_HealedCut_R']
    v_body,t_body,_=read_mesh(B)
    v_scar,t_scar,_=read_mesh(S)
    tree_body=BVHTree.FromPolygons(v_body,t_body,all_triangles=True)
    tree_scar=BVHTree.FromPolygons(v_scar,t_scar,all_triangles=True)
    intersections=len(tree_body.overlap(tree_scar))
    clearances=[]
    weights=((1.,0.,0.),(.66,.17,.17),(.17,.66,.17),(.17,.17,.66),
             (.50,.50,0.),(.50,0.,.50),(0.,.50,.50),(.33,.33,.34))
    for triangle in t_scar:
        samples=[v_scar[i] for i in triangle]
        for bary in weights:
            pt=sum((w*q for w,q in zip(bary,samples)),Vector())
            hit=tree_body.ray_cast(Vector((pt.x,-.23,pt.z)),Vector((0,1,0)),.35)[0]
            assert hit is not None
            clearances.append((hit.y-pt.y)*1000)
    assert not intersections and min(clearances)>.075
    oral={}
    if 'SM_BaseBody' in scope:
        original=source['scoped']['SM_BaseBody']
        before=BVHTree.FromPolygons([Vector(q) for q in original['coordinates']],original['triangles'],all_triangles=True)
        for m,angle in enumerate(((0,1,0),(0,.994,.109),(-.4,.902,.146),(.40,.902,.146),(-.48,.86,-.11),(.48,.86,-.11))):
            d=Vector(angle).normalized()
            right=d.cross(Vector((0,0,1))).normalized()
            up=right.cross(d).normalized()
            cam=Vector((0,-.076,1.5821))-d*.14
            rays=missing=0
            for i in range(-173,174):
                for j in range(-30,31):
                    point=cam+(right*i+up*j)*.00016
                    a=before.ray_cast(point,d,.24)[3]
                    if a is None or a>.16:continue
                    b=tree_body.ray_cast(point,d,.24)[3]
                    rays+=1
                    missing+=b is None or b>a+.017
            assert not missing
            oral[str(m)]={'reference_surface_hits':rays,'new_deep_openings':missing}
    result={'gate':'PASS','verification_scope':'saved_nose_edit_only','planned_scope':planned_scope,
            'missing_requested_scar_edit':True,'scoped_changes':report,'unchanged_mesh_count':len(protected),'protected_mesh_fingerprints':protected,
            'mouth_validation':oral,'mouth_geometry_identical_if_body_held':'SM_BaseBody' not in scope,
            'scar_skin_triangle_hits':intersections,'scar_surface_clearance_mm':[min(clearances),max(clearances)],
            'scar_contact_sample_count':len(clearances)}
with open(report_path,'x') as f:json.dump(result,f,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(scene.objects['SM_BaseBody'].data.vertices),'source_only':inspect_source}))
