from mathutils import Vector
from mathutils.bvhtree import BVHTree

D=json.load(open(transfer_path))
mesh=D['mesh']
body=scene.objects['SM_BaseBody']
native=body.data
transform=body.matrix_world.copy()
inv=transform.inverted()
excursion={int(i):Vector(v) for i,v in mesh['retained_world_position_offsets_m'].items()}
retained=mesh['retained_source_vertex_ids'];prior_polys=mesh['retained_source_polygon_ids']
end=len(retained)
no=Vector()

def evaluate(asset):
    ev=asset.evaluated_get(bpy.context.evaluated_depsgraph_get())
    q=ev.to_mesh()
    try:
        q.calc_loop_triangles()
        xyz=[ev.matrix_world@v.co for v in q.vertices]
        tris=[(tuple(t.vertices),tuple(t.loops),t.polygon_index) for t in q.loop_triangles]
        return xyz,tris,[tuple(f.vertices) for f in q.polygons]
    finally:ev.to_mesh_clear()

def key_receipts(m):
    return [[k.name,k.relative_key.name,k.value,k.mute,k.vertex_group,k.slider_min,k.slider_max,k.interpolation] for k in m.shape_keys.key_blocks]

protected={o.name:bc.evaluated_mesh_fingerprint(o) for o in scene.objects if o.type=='MESH' and o!=body}
xyz,tri,polys=evaluate(body)
keys=key_receipts(native)
attributes=[(i.name,i.domain,i.data_type) for i in native.attributes]
material_names=[m.name if m is not None else None for m in native.materials]
active_uv=native.uv_layers.active.name
weights=lambda i:sorted((g.group,g.weight) for g in native.vertices[i].groups)
group_records=[[g.name,g.lock_weight] for g in body.vertex_groups]
T=BVHTree.FromPolygons(xyz,[r[0] for r in tri],all_triangles=True)

# The same shallow mouth distances certify closure before and after this remote orbital edit.
mouth_data={}
for angle,(x,y,z) in enumerate(((0,1,0),(0,.994,.109),(-.4,.902,.146),(.40,.902,.146),(-.48,.86,-.11),(.48,.86,-.11))):
    d=Vector((x,y,z)).normalized()
    h=d.cross(Vector((0,0,1))).normalized();u=h.cross(d).normalized()
    camera=Vector((0,-.076,1.5821))-d*.14
    values=[]
    for i in range(-160,161):
        for j in range(-29,30):
            loc=camera+h*(i*.00017)+u*(j*.00017)
            depth=T.ray_cast(loc,d,.240)[3]
            values.append(None if depth is None else round(depth*1e6,3))
    mouth_data[str(angle)]=values

if inspect_source:
    picked={old:j for j,old in enumerate(retained)}
    expected=[xyz[i]+excursion.get(i,no) for i in retained]+[Vector(v) for v in mesh['added_world_vertices_m']]
    old_material_uv={layer.name:[list(layer.uv[l].vector) for old in prior_polys for l in native.polygons[old].loop_indices] for layer in native.uv_layers}
    offsets={i:inv.to_3x3()@w for i,w in excursion.items()}
    origin_keys={k.name:[list(k.data[i].co+offsets.get(i,no)) for i in retained] for k in native.shape_keys.key_blocks}
    found={'old_native_body_name':native.name,'original_source_vertices':len(xyz),'original_source_faces':len(polys),
           'expected_world':[[v.x,v.y,v.z] for v in expected], 'old_face_vertex_replay':[[picked[j] for j in polys[i]] for i in prior_polys],
           'retained_material_ids':[native.polygons[i].material_index for i in prior_polys], 'old_uv':old_material_uv,'old_keys':origin_keys,
           'old_weight_map':[weights(i) for i in retained],'key_metadata':keys,'group_metadata':group_records,'material_names':material_names,
           'active_uv':active_uv,'protected_other_meshes':protected,'mouth':mouth_data,'layout_attributes':attributes}
else:
    prior=json.load(open(source_snapshot))
    assert keys==prior['key_metadata'] and len(keys)==37
    assert group_records==prior['group_metadata'] and len(group_records)==13
    assert material_names==prior['material_names'] and active_uv==prior['active_uv']
    assert protected==prior['protected_other_meshes'] and len(protected)==42
    mouth_delta=max((abs(a-b) for k,vals in mouth_data.items() for a,b in zip(vals,prior['mouth'][k],strict=True) if a is not None and b is not None),default=0.)
    assert all((a is None)==(b is None) for k,vals in mouth_data.items() for a,b in zip(vals,prior['mouth'][k],strict=True))
    assert mouth_delta<.7,mouth_delta
    assert [list(q) for q in polys[:len(prior_polys)]]==prior['old_face_vertex_replay']
    assert [list(q) for q in polys[len(prior_polys):]]==mesh['added_mesh_faces']
    assert [f.material_index for f in native.polygons[:len(prior_polys)]]==prior['retained_material_ids']
    shape_delta=max((v-Vector(q)).length for v,q in zip(xyz,prior['expected_world'],strict=True))
    max_old_key_delta=max((k.data[i].co-Vector(q)).length for k in native.shape_keys.key_blocks for i,q in enumerate(prior['old_keys'][k.name]))
    assert shape_delta<7e-7 and max_old_key_delta<7e-7,(shape_delta,max_old_key_delta)
    assert all([[g,w] for g,w in weights(i)]==q for i,q in enumerate(prior['old_weight_map']))
    key_backup=bpy.data.meshes.get(prior['old_native_body_name'])
    assert key_backup is not None and key_backup!=native and key_backup.use_fake_user and len(key_backup.shape_keys.key_blocks)==37
    for expected in ('.sculpt_mask','crease_edge','.sculpt_face_set'):
        assert native.attributes.get(expected) is not None,expected
    uv_degenerates={}
    uv_diff={}
    for layer in native.uv_layers:
        hold=prior['old_uv'][layer.name]
        dif=max((Vector(q)-layer.uv[i].vector).length for i,q in enumerate(hold))
        exact_data=D['new_polygon_uv_values_in_loop_order'][layer.name]
        mesh_diff=max((Vector(q)-layer.uv[i].vector).length for i,q in enumerate(exact_data,len(hold)))
        assert dif==0 and mesh_diff<1e-7,(layer.name,dif,mesh_diff)
        uv_diff[layer.name]=mesh_diff
        count=0
        for _,ls,i in tri:
            if i<len(prior_polys):continue
            a,b,c=[layer.uv[i].vector for i in ls]
            b=b-a;c=c-a
            count+=abs(b.x*c.y-b.y*c.x)<1e-11
        uv_degenerates[layer.name]=count
    assert uv_degenerates['UVMap']==0,uv_degenerates
    BM=bmesh.new()
    try:
        BM.from_mesh(native)
        health={'non_manifold':sum(not e.is_manifold for e in BM.edges),'inconsistent_winding':sum(e.is_manifold and not e.is_contiguous for e in BM.edges),'zero_geometric_area':sum(f.calc_area()<5e-13 for f in BM.faces)}
    finally:BM.free()
    assert not any(health.values()),health
    adjacent=[set(f) for f in polys]
    touched={i for i,f in enumerate(polys[:len(prior_polys)]) if any(retained[j] in excursion for j in f)}
    touched.update(range(len(prior_polys),len(polys)))
    collisions=sorted({tuple(sorted((tri[i][2],tri[j][2]))) for i,j in T.overlap(T) if tri[i][2]!=tri[j][2]
        and (tri[i][2] in touched or tri[j][2] in touched) and adjacent[tri[i][2]].isdisjoint(adjacent[tri[j][2]])})
    assert not collisions,collisions
    found={'verified_pose_max_deviation_m':shape_delta,'verified_retained_key_max_deviation_m':max_old_key_delta,
          'verified_protected_meshes':protected,'retained_vertices':end,'retained_faces':len(prior_polys),
          'native_vertices':len(xyz),'native_faces':len(polys),'original_shape_keys':len(keys),'original_deform_groups':len(group_records),
          'retained_seam_points_smoothed':len(excursion),'same_original_mouth_camera_samples':sum(len(x) for x in mouth_data.values()),'maximum_mouth_depth_delta_micrometres':mouth_delta,
          'native_usable_uvmap_no_new_collapsed_triangles':True,'projection_uv_degenerates':uv_degenerates,
          'new_material_uv_max_error':uv_diff,'surface_topology':health,'actual_rebuilt_face_triangle_overlaps':collisions,
          'old_mesh_backup':key_backup.name}
with open(report_path,'x') as f:json.dump(found,f,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(xyz),'faces':len(polys),'source_only':inspect_source}))
