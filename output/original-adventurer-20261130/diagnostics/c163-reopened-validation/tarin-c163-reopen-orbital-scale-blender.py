from hashlib import sha256
from mathutils import Matrix,Vector
from mathutils.bvhtree import BVHTree
from struct import pack
from array import array

body=scene.objects['SM_BaseBody']; native=body.data
D=json.load(open(transfer_path))
name,delta=next(iter(D['SM_BaseBody'].items()))
delta={int(i):Vector(v)*.000001 for i,v in delta.items()}
assert name.isascii() and len(name)<63
stored_name=name
assert set(D['eye_world_matrices'])=={'SM_Eye_Seated_L','SM_Eye_Seated_R'}
optics={n:scene.objects[n] for n in ('SM_Eye_Seated_L','SM_Eye_Seated_R')}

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
assert len(coords)==12353 and len(polys)==12677
meta={q.name:[q.relative_key.name,q.value,q.mute,q.vertex_group,q.slider_min,q.slider_max,packed_coords(v.co for v in q.data)] for q in native.shape_keys.key_blocks if q.name!=stored_name}
static={o.name:bc.evaluated_mesh_fingerprint(o) for o in scene.objects if o.type=='MESH' and o!=body and o.name not in optics}
assert len(static)==42-len(optics)
def optic_deformation_signature(o):
    g=o.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me=g.to_mesh()
    try:
        return packed_coords(v.co for v in me.vertices)
    finally:
        g.to_mesh_clear()
def measured_center(o):
    points,_,_=evaluate(o)
    return [(min(p[i] for p in points)+max(p[i] for p in points))*.5 for i in range(3)]

inner={n:{'transform':[list(row) for row in o.matrix_world],'local_geometry_uv_and_material':mesh_native_hash(o),
          'evaluated_local_shape':optic_deformation_signature(o),'geometric_center':measured_center(o)} for n,o in optics.items()}
def image_fingerprint(texture):
    assert texture.packed_file
    pixels=array('f',[0.])*len(texture.pixels)
    texture.pixels.foreach_get(pixels)
    return {'name':texture.name,'packed_png_sha256':sha256(texture.packed_file.data).hexdigest(),
            'pixel_sha256':sha256(pixels.tobytes()).hexdigest(),'color_space':texture.colorspace_settings.name}


def active_eye_material(slot):
    m=slot.material
    p=next(n for n in m.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
    image=p.inputs['Base Color'].links[0].from_node.image
    return {'active_material':m.name,'material_slot_link':slot.link,'image':image_fingerprint(image),
            'roughness':p.inputs['Roughness'].default_value,'specular_IOR_level':p.inputs['Specular IOR Level'].default_value}

active_materials={n:active_eye_material(o.material_slots[0]) for n,o in optics.items()}
zone=set(i for i,f in enumerate(polys) if set(f)&delta.keys())
P=[set(f) for f in polys]
T=BVHTree.FromPolygons(coords,[r[0] for r in tris],all_triangles=True)
intersections=sorted({tuple(sorted((tris[i][1],tris[j][1]))) for i,j in T.overlap(T) if tris[i][1]!=tris[j][1] and
                      (tris[i][1] in zone or tris[j][1] in zone) and P[tris[i][1]].isdisjoint(P[tris[j][1]])})

if inspect_source:
    found={'coords':[list(v) for v in coords],'triangles':[r[0] for r in tris],'stack':meta,'protected':static,'optics':inner,'active_eye_materials':active_materials,'new_region_intersections':intersections,'topology_uv_and_weights':outline_hash(native)}
else:
    source=json.load(open(snapshot_path))
    assert source['protected']==static and source['stack']==meta and outline_hash(native)==source['topology_uv_and_weights']
    assert len(native.shape_keys.key_blocks)==40 and len(meta)==39 and native.shape_keys.key_blocks.get(stored_name) is not None
    k=native.shape_keys.key_blocks[stored_name]; assert k.relative_key==native.shape_keys.reference_key and abs(k.value-1.)<1e-7
    actual={i:(v-Vector(q)) for i,(v,q) in enumerate(zip(coords,source['coords'],strict=True))}
    max_err=max((actual[i]-v).length for i,v in delta.items())
    outside=max(q.length for i,q in actual.items() if i not in delta)
    assert max_err<7e-7 and outside<7e-7
    retinal={}
    for n,optic in inner.items():
        old=source['optics'][n]
        a=Matrix(old['transform']); b=Matrix(optic['transform']); wanted=Matrix(D['eye_world_matrices'][n])
        err=max(abs(x-y) for p,q in zip(b,wanted) for x,y in zip(p,q))
        assert err<1e-7
        scales=[b.col[i].to_3d().length/a.col[i].to_3d().length for i in range(3)]
        assert all(abs(r-D['world_eye_scales'])<2e-6 for r in scales)
        assert all((a.col[i].to_3d().normalized()-b.col[i].to_3d().normalized()).length<2e-6 for i in range(3))
        centers_error=(Vector(optic['geometric_center'])-Vector(old['geometric_center'])).length
        assert centers_error<7e-7
        assert optic['local_geometry_uv_and_material']==old['local_geometry_uv_and_material']
        assert optic['evaluated_local_shape']==old['evaluated_local_shape']
        retinal[n]={'exact_matrix_max_error':err,'uniform_scale_axes':scales,'actual_geometric_center_motion_m':centers_error,
                    'original_optic_mesh_uv_and_material_unchanged':True,'exact_evaluated_local_shape':True,
                    'unchanged_gaze_axes':True}
    assert source['active_eye_materials']==active_materials
    assert all(m['image']['color_space']=='sRGB' for m in active_materials.values())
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
                if a is None or a>=.16:continue
                b=T.ray_cast(point,d,.24)[3]
                used+=1
                if b is None or b>a+.017:gaps+=1
                if b is not None:largest=max(largest,abs(b-a))
        mouth[str(m)]={'reference_surface_hits':used,'new_deep_openings':gaps,'largest_depth_displacement_mm':largest*1000}
    from pathlib import Path
    preview_path=Path(transfer_path).with_name('face-native-c162-orbital-scale-study.json')
    variants=json.loads(preview_path.read_text())['ckpt_162']['form']['variants']
    preview=next(r['exact_mouth_lattice'] for r in variants if r['label']==D['selected_study_variant'])
    assert set(preview)==set(mouth)
    for i,measured in mouth.items():
        expected=preview[i]
        actual_difference=abs(measured['largest_depth_displacement_mm']-expected['maximum_depth_change_mm'])
        matches=(measured['reference_surface_hits']==expected['rays'] and
                 actual_difference<.001 and measured['new_deep_openings']==expected['new_deep_mouth_openings']==0)
        measured['matches_verified_preview']=matches
        measured['maximum_difference_from_verified_preview_mm']=actual_difference
    new_intersections=[a for a in intersections if a not in source['new_region_intersections']]
    found={'requested_shape_key_label':name,'reopened_blender_shape_key_label':stored_name,
           'exact_editable_controls':len(delta),'max_native_world_transfer_error_m':max_err,'maximum_outside_change_m':outside,
           'all_outer_meshes_unchanged':static,'mouth_validation':mouth,'exact_scaled_optics':retinal,'active_packed_eye_materials_preserved':active_materials,'added_body_triangle_overlaps':new_intersections,
           'source_topology_uv_groups_preserved':True,'retained_original_shape_keys':len(meta),'edited_triangle_quality':triangle_quality,
           'gate':'PASS' if not new_intersections and not new_degenerate and all(n>0 for n in normals) and all(r['new_deep_openings']==0 and r['matches_verified_preview'] for r in mouth.values()) else 'FAIL'}
with open(report_path,'x') as f:json.dump(found,f,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(coords),'faces':len(polys),'source_only':inspect_source}))
