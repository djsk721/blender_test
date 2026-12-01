from hashlib import sha256
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from pathlib import Path
from struct import pack

if reopen_saved_file:
    assert bpy.data.filepath!=target_file
    reply=bpy.ops.wm.open_mainfile(filepath=target_file)
    assert 'FINISHED' in reply and Path(bpy.data.filepath).resolve()==Path(target_file).resolve()
    scene=bpy.data.scenes['SCENE_Tarin_Vey']
    if bpy.context.window:
        bpy.context.window.scene=scene
body=scene.objects['SM_BaseBody']
mesh=body.data
key_name='Tarin measured profile refinement'
evaluated=body.evaluated_get(bpy.context.evaluated_depsgraph_get())
temp=evaluated.to_mesh()
try:
    temp.calc_loop_triangles()
    world=[evaluated.matrix_world@v.co for v in temp.vertices]
    triangles=[tuple(t.vertices) for t in temp.loop_triangles]
finally:
    evaluated.to_mesh_clear()
frozen={obj.name:bc.evaluated_mesh_fingerprint(obj) for obj in scene.objects if obj.type=='MESH' and obj!=body}
matrices={name:[list(row) for row in scene.objects[name].matrix_world] for name in ('SM_Eye_Seated_L','SM_Eye_Seated_R')}
tree=BVHTree.FromPolygons(world,triangles,all_triangles=True)
def geometry_signatures(indices):
    result={}
    for channel in mesh.shape_keys.key_blocks:
        if channel.name==key_name:
            continue
        h=sha256()
        for i in indices:
            h.update(pack('<fff',*channel.data[i].co))
        result[channel.name]={'shape_sha256':h.hexdigest(),'strength':channel.value,'muted':channel.mute,
                              'relative_key':channel.relative_key.name,'vertex_group':channel.vertex_group}
    return result
def lip_aperture():
    counts={}
    for name,offset in (('front',0.),('left',-.25),('right',.25)):
        ray=Vector((offset,1.,0.)).normalized()
        gaps=[]
        for i in range(-135,136):
            for z in range(158090,158410,5):
                q=Vector((i*.0001,-.077,z*1e-5))-ray*.145
                hit=tree.ray_cast(q,ray,.24)[0]
                if hit is None or hit.y>-.044:
                    gaps.append((i,z))
        counts[name]={'samples':len(gaps),'gap_map_sha256':sha256(repr(gaps).encode()).hexdigest(),'mm2':len(gaps)*.005}
    return counts
if not reopen_saved_file:
    assert len(world)==13102 and len(mesh.shape_keys.key_blocks)==62
    with open(snapshot,'x') as f:
        json.dump({'positions':[list(v) for v in world],'shape_keys':geometry_signatures(tuple(range(len(world)))),
                   'mouth':lip_aperture(),'unmodified_meshes':frozen,'eye_matrices':matrices},f,separators=(',',':'))
else:
    prior=json.loads(Path(snapshot).read_text())
    record=json.loads(Path(saved_report).read_text())['ckpt_171']['form']
    variant=record['variants'][0]
    topology=record['support_topology'][0]
    assert topology['technical_pass'] and variant['technical_pass']
    refs=mesh.attributes['_tarin_nasal_patch_original_vertex']
    mapping={row.value-1:i for i,row in enumerate(refs.data) if row.value>0}
    new_vertices={i for i,row in enumerate(refs.data) if row.value<0}
    assert len(world)==13270 and len(mesh.polygons)==variant['face_count']
    assert len(mesh.shape_keys.key_blocks)==63 and key_name in mesh.shape_keys.key_blocks
    key=mesh.shape_keys.key_blocks[key_name]
    assert key.value==1. and key.relative_key==mesh.shape_keys.reference_key
    assert geometry_signatures(tuple(mapping[i] for i in range(len(mapping))))==prior['shape_keys']
    assert frozen==prior['unmodified_meshes'] and matrices==prior['eye_matrices']
    deltas={int(i):Vector(q)*1e-6 for i,q in variant['offsets_world_um'].items()}
    targets={mapping[i]:Vector(q) for i,q in enumerate(prior['positions'])}
    inserted={int(i):Vector(correction)+Vector(p) for i,(_,_,correction,p) in topology['affected_point_samples'].items()}
    assert set(inserted)==new_vertices and not (set(targets)&new_vertices)
    targets.update(inserted)
    assert len(targets)==len(world)
    error=max((world[i]-target-deltas.get(i,Vector())).length for i,target in targets.items())
    max_older=max((world[i]-targets[i]).length for i in mapping.values() if i not in deltas)
    assert error<1.3e-6 and max_older<7e-7
    assert lip_aperture()==prior['mouth']
    result={'scope':'editable diagnostic source','source_sha256':sha256(Path(target_file).read_bytes()).hexdigest(),
            'actual_reopened_vertex_count':len(world),'actual_reopened_face_count':len(mesh.polygons),
            'retained_shape_key_count':len(prior['shape_keys']),'new_editable_shape_key':key_name,
            'max_actual_transfer_error_mm':error*1000,'max_old_untouched_drift_mm':max_older*1000,
            'protected_other_mesh_count':len(frozen),'preserved_mouth_aperture':prior['mouth']}
    assert result['source_sha256']==variant['saved_source_sha256']
    with open(report_out,'x') as f:
        json.dump(result,f,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(world),'verified_diagnostic_reopen':reopen_saved_file}))
