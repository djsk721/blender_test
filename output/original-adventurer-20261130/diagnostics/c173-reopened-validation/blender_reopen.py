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
assert not D['eye_world_matrices']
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
assert len(coords)==13102 and len(polys)==14398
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
inner={n:{'transform':[list(row) for row in o.matrix_world],'local_geometry_uv_and_material':mesh_native_hash(o),
          'evaluated_local_shape':optic_deformation_signature(o)} for n,o in optics.items()}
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

def closure_metrics(tree):
    report={}
    for camera,delta in [('front',0.),('right',.25),('left',-.25)]:
        direction=Vector((delta,1.,0.)).normalized()
        total=0
        gaps=[]
        for xi in range(-135,136):
            for zi in range(158090,158410,5):
                intended=Vector((xi*.00010,-.077,zi*1e-5))
                contact=tree.ray_cast(intended-direction*.145,direction,.240)[0]
                total+=1
                if contact is None or contact.y>-.044:
                    gaps.append((xi,zi))
        report[camera]={'rays':total,'deep_hit_or_miss_count':len(gaps),
                        'projected_gap_area_mm2':round(len(gaps)*.005,6),
                        'gap_x_mm':None if not gaps else [min(q[0] for q in gaps)*.10,max(q[0] for q in gaps)*.10]}
    return report

if inspect_source:
    found={'absolute_oral_aperture':closure_metrics(T),'coords':[list(v) for v in coords],'triangles':[r[0] for r in tris],'stack':meta,'protected':static,'optics':inner,'active_eye_materials':active_materials,'new_region_intersections':intersections,'topology_uv_and_weights':outline_hash(native)}
else:
    source=json.load(open(snapshot_path))
    assert source['protected']==static and source['stack']==meta and outline_hash(native)==source['topology_uv_and_weights']
    assert len(native.shape_keys.key_blocks)==63 and len(meta)==62 and native.shape_keys.key_blocks.get(stored_name) is not None
    k=native.shape_keys.key_blocks[stored_name]; assert k.relative_key==native.shape_keys.reference_key and abs(k.value-1.)<1e-7
    vertex_deltas={i:(v-Vector(q)) for i,(v,q) in enumerate(zip(coords,source['coords'],strict=True))}
    max_err=max((vertex_deltas[i]-v).length for i,v in delta.items())
    outside=max(q.length for i,q in vertex_deltas.items() if i not in delta)
    assert max_err<7e-7 and outside<7e-7
    retinal={}
    for n,_dict in inner.items():
        prior=source['optics'][n]
        actual=_dict['transform']
        expected=prior['transform']
        assert max(abs(x-y) for a,b in zip(actual,expected) for x,y in zip(a,b))<1e-7
        assert _dict['local_geometry_uv_and_material']==prior['local_geometry_uv_and_material']
        assert _dict['evaluated_local_shape']==prior['evaluated_local_shape']
        assert [r[:3] for r in actual]==[r[:3] for r in prior['transform']]
        retinal[n]={'exact_unchanged_world_transform':True,'original_optic_mesh_uv_and_material_unchanged':True,
                    'exact_evaluated_local_shape':True,'same_gaze_rotation_and_scale':True,
                    'world_translation_delta_mm':[(actual[k][3]-prior['transform'][k][3])*1000 for k in range(3)]}
    assert source['active_eye_materials']==active_materials
    assert all(m['active_material']=='Tarin amber eye enamel with muted ivory' and
               m['image']['color_space']=='sRGB' for m in active_materials.values())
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
    directory=Path(transfer_path).parent
    variants=json.loads((directory/'face-native-c171-foundation-reintegration-verified-study.json').read_text())['ckpt_171']['form']['variants']
    preview=next(r for r in variants if r['label']==D['selected_study_variant'])
    assert preview['technical_pass'] and preview['neutral_mouth_closure_preserved']
    new_intersections=[a for a in intersections if a not in source['new_region_intersections']]
    absolute=closure_metrics(T)
    assert all(v['projected_gap_area_mm2']<=.04 for v in absolute.values())
    assert all(abs(v['projected_gap_area_mm2']-preview['absolute_oral_aperture'][k]['area_mm2'])<1e-6 for k,v in absolute.items())
    registered=json.loads((directory/'face-native-c134-c170-registered-surface-mapped-study.json').read_text())
    fixed={row['ids'][rail] for rows in registered['ckpt_170']['form']['orbital_ring_rows'].values() for row in rows.values() for rail in range(4,13)}
    fixed.update(preview['locked_mouth_and_eye_ids'])
    locked_rail_max=max(vertex_deltas[i].length for i in fixed)*1000
    assert locked_rail_max<.001 and abs(locked_rail_max-preview['maximum_anchor_drift_mm'])<.001
    measured_depth={}
    for x,z in ((0,1656),(0,1642),(0,1624),(38,1626),(38,1582),(46,1626),(46,1582),(0,1574)):
        P=Vector((x*.001,-.240,z*.001))
        start=base_tree.ray_cast(P,Vector((0,1,0)),.24)[0]
        finish=T.ray_cast(P,Vector((0,1,0)),.24)[0]
        assert start is not None and finish is not None
        group='mouth_and_chin' if z<=1604 else 'dorsum_and_cheek'
        expected=preview['sampled_face_profile_mm'][group][str(x)][str(z)]['y_mm']
        assert abs(finish.y*1000-expected)<.001
        measured_depth[f'{x},{z}']={'source_y_mm':start.y*1000,'current_y_mm':finish.y*1000,
                                  'depth_change_mm':(finish.y-start.y)*1000}
    found={'requested_shape_key_label':name,'reopened_blender_shape_key_label':stored_name,
           'exact_editable_controls':len(delta),'max_native_world_transfer_error_m':max_err,'maximum_outside_change_m':outside,
           'all_outer_meshes_unchanged':static,'mouth_validation':mouth,'protected_optics':retinal,'active_packed_eye_materials_preserved':active_materials,'added_body_triangle_overlaps':new_intersections,
           'absolute_oral_aperture':absolute,'baseline_absolute_oral_aperture':source['absolute_oral_aperture'],'source_topology_uv_groups_preserved':True,'retained_original_shape_keys':len(meta),'edited_triangle_quality':triangle_quality,
           'locked_orbital_rail_drift_mm':locked_rail_max,'registered_face_depth_stations_mm':measured_depth,'gate':'PASS' if not new_intersections and not new_degenerate and all(n>0 for n in normals) and all(r['new_deep_openings']==0 for r in mouth.values()) else 'FAIL'}
with open(report_path,'x') as f:json.dump(found,f,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(coords),'faces':len(polys),'source_only':inspect_source}))
