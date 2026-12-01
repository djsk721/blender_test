import traceback
import bmesh
from hashlib import sha256
from pathlib import Path
from statistics import median
from struct import pack
from math import atan2, sin

layout=json.loads(Path(orbital_transfer).read_text())['mesh']
old_stable=json.loads(Path(ear_transfer).read_text())['ckpt_134']['form']['mesh']['retained_source_vertex_ids']
remap={original:current for current,original in enumerate(old_stable)}
start=len(layout['retained_source_vertex_ids'])
assert len(p)==13102 and len(faces)==14398 and start==10689
original_mesh=body.data
key_stack=original_mesh.shape_keys
assert len(key_stack.key_blocks)==61
cage={tuple(sorted(e.vertices)) for e in original_mesh.edges}
face_sets={frozenset(poly):i for i,poly in enumerate(faces)}
rings={}
edge_map={}
anatomic={}
for side in ('L','R'):
    sign=1 if side=='L' else -1
    begin=start+832*(sign<0)
    rows=[[remap[begin+13*col+j] for j in range(13)] for col in range(64)]
    rings[side]=rows
    for c,row in enumerate(rows):
        following=rows[(c+1)%64]
        pair_key=tuple(sorted((row[5],row[6])))
        assert pair_key in cage
        assert frozenset((row[5],row[6],following[5],following[6])) in face_sets
        edge_map[pair_key]=(side,row[7])
out={'source_counts':{'vertices':len(p),'faces':len(faces),'shape_keys':len(key_stack.key_blocks)},
     'opposite_radial_edges_in_target_quads':len(edge_map),'variants':[]}
uv_names=tuple(v.name for v in original_mesh.uv_layers)
old_by_id={v.index:tuple(sorted((g.group,round(g.weight,7)) for g in v.groups)) for v in original_mesh.vertices}
part_names=tuple(slot.material.name if slot.material else '' for slot in body.material_slots)
keys_info={k.name:(k.relative_key.name,k.value,k.mute) for k in key_stack.key_blocks}

def key_signatures(mesh, indices):
    indices=tuple(indices)
    return {k.name:sha256(b''.join(pack('<3f',*k.data[i].co) for i in indices)).hexdigest() for k in mesh.shape_keys.key_blocks}

prior_keys=key_signatures(original_mesh,range(len(p)))
globes={side:mesh_eval(scene.objects['SM_Eye_Seated_'+side])[-1] for side in rings}
eye_objects={side:scene.objects['SM_Eye_Seated_'+side] for side in rings}
eye_hashes={side:bc.evaluated_mesh_fingerprint(obj) for side,obj in eye_objects.items()}
transform=body.matrix_world.to_3x3()
inverse=transform.inverted()
focus=bc.face_focus_boxes(scene)
frame={'min':[-.537,-.2685,0],'max':[.537,.2685,1.79],'center':[0,0,.895],'size':[1.074,.537,1.79]}
details=dict(focus)
details['eyes_three_quarter']={'target':[0,-.054,1.655], 'offset':[.145,-.265,.012], 'lens':78.}
details['eyes_far_quarter']={'target':[0.,-.053,1.655],'offset':[-.178,-.231,.008],'lens':78.}

def aperture(tree):
    result={}
    for view,dx in [('front',0.),('right',.25),('left',-.25)]:
        direction=Vector((dx,1.,0.)).normalized()
        gaps=0
        for x in range(-135,136):
            for z in range(158090,158410,5):
                q=Vector((x*.00010,-.077,z*1e-5))-direction*.145
                hit=tree.ray_cast(q,direction,.240)[0]
                gaps+=hit is None or hit.y>-.044
        result[view]=gaps
    return result

oral_prior=aperture(origin)
def local_overlap(changed,affected):
    p2,t2,owners,ff,tree=changed
    sets=[set(v) for v in ff]
    found=set()
    for a,b in tree.overlap(tree):
        i,j=owners[a],owners[b]
        if i==j or not sets[i].isdisjoint(sets[j]):
            continue
        if i in affected or j in affected:
            found.add(tuple(sorted((i,j))))
    return sorted(found)

def subdivide(dry_inner,dry_outer):
    mesh=original_mesh.copy()
    assert mesh.shape_keys is not key_stack
    body.data=mesh
    bm=bmesh.new()
    try:
        bm.from_mesh(mesh)
        bm.verts.ensure_lookup_table()
        bm.edges.ensure_lookup_table()
        id_layer=bm.verts.layers.int.new('_tarin_existing_source_vertex')
        originals=set(bm.verts)
        for v in originals:
            v[id_layer]=v.index+1
        shape_layers=bm.verts.layers.shape.values()
        assert len(shape_layers)==61, [layer.name for layer in shape_layers]
        edge_pick=[e for e in bm.edges if tuple(sorted(v[id_layer]-1 for v in e.verts)) in edge_map]
        assert len(edge_pick)==128
        result=bmesh.ops.subdivide_edges(bm,edges=edge_pick,cuts=1,use_grid_fill=True,smooth=0.)
        inserted=[v for v in result['geom_inner'] if isinstance(v,bmesh.types.BMVert)]
        assert len(inserted)==128, {k:[type(v).__name__ for v in values].count('BMVert') for k,values in result.items()}
        for index,v in enumerate(inserted,1):
            v[id_layer]=-index
        new_data={}
        for v in inserted:
            linked={e.other_vert(v)[id_layer]-1 for e in v.link_edges if e.other_vert(v)[id_layer]>0}
            pair=next(p for p in edge_map if set(p)<=linked)
            side,wet_index=edge_map[pair]
            actual=(p[pair[0]]+p[pair[1]])/2
            eye=globes[side]
            nearest,normal,_,_=eye.find_nearest(actual)
            wet=p[wet_index]
            sign=1 if side=='L' else -1
            angle=atan2((wet.z-1.65489-.00077*(sign*wet.x-.03192)/.01293)/.005,(sign*wet.x-.03192)/.01293)
            axial=sin(angle)
            blend_out=(max(0.,-axial)*dry_inner+max(0.,axial)*dry_outer)*(abs(axial)**.52)
            dx=normal*blend_out*.001
            v.co+=inverse@dx
            for layer in shape_layers:
                v[layer]+=inverse@dx
            v[id_layer]=-(len(new_data)+1)
            new_data[v[id_layer]]={'side':side,'source_vertices':list(pair),'world_target_m':list(actual+dx),
                                  'with_world_rounded_rim_offset_m':list(dx)}
        bm.normal_update()
        bm.to_mesh(mesh)
        mesh.update()
    finally:
        bm.free()
    bpy.context.view_layer.update()
    attr=mesh.attributes['_tarin_existing_source_vertex']
    assert attr.domain=='POINT'
    mapping={entry.value-1:i for i,entry in enumerate(attr.data) if entry.value>0}
    inserted={i:new_data[entry.value] for i,entry in enumerate(attr.data) if entry.value<0}
    assert len(mapping)==len(p) and len(inserted)==128
    assert tuple(uv.name for uv in mesh.uv_layers)==uv_names
    assert {k.name:(k.relative_key.name,k.value,k.mute) for k in mesh.shape_keys.key_blocks}==keys_info
    source_by_key={k.name:k for k in original_mesh.shape_keys.key_blocks}
    previous_errors={}
    for destination in mesh.shape_keys.key_blocks:
        source=source_by_key[destination.name]
        previous_errors[destination.name]=max((destination.data[j].co-source.data[i].co).length for i,j in mapping.items())*1e6
        for i,j in mapping.items():
            destination.data[j].co=source.data[i].co
        for output_index,control in inserted.items():
            a,b=control['source_vertices']
            rebound=Vector(control['with_world_rounded_rim_offset_m'])
            destination.data[output_index].co=(source.data[a].co+source.data[b].co)*.5+inverse@rebound
    reference=mesh.shape_keys.reference_key
    for vertex in mesh.vertices:
        vertex.co=reference.data[vertex.index].co
    body.update_tag(refresh={'DATA'})
    bpy.context.view_layer.update()
    retained_keys=key_signatures(mesh,(mapping[i] for i in range(len(p))))
    assert retained_keys==prior_keys, [name for name in prior_keys if retained_keys.get(name)!=prior_keys[name]]
    weight_errors=[i for i,j in mapping.items() if tuple(sorted((g.group,round(g.weight,7)) for g in mesh.vertices[j].groups))!=old_by_id[i]]
    assert not weight_errors, weight_errors[:20]
    assert tuple(slot.material.name if slot.material else '' for slot in body.material_slots)==part_names
    candidate=mesh_eval(body)
    max_original=max((p[i]-candidate[0][j]).length for i,j in mapping.items())
    max_new=max((Vector(row['world_target_m'])-candidate[0][i]).length for i,row in inserted.items())
    assert max_original<7e-7 and max_new<3e-6, (max_original,max_new)
    safe=all((candidate[0][i]-hit).dot(norm)>.00018
             for i,s in inserted.items() for hit,norm,_,_ in [globes[s['side']].find_nearest(candidate[0][i])])
    touched={i for i,f in enumerate(candidate[3]) if set(f)&inserted.keys()}
    overlaps=local_overlap(candidate,touched)
    bad_faces=[i for i in touched if mesh.polygons[i].area<2e-12 or len(mesh.polygons[i].vertices)!=4]
    hole_counts=aperture(candidate[-1])
    result={'retained_original_vertices':len(mapping),'inserted_vertices':len(inserted),
            'protected_old_position_max_drift_um':max_original*1e6,'inserted_position_max_error_um':max_new*1e6,
            'eye_clearance':safe,'new_touched_faces':len(touched),'new_oral_opening_samples':hole_counts,
            'bidirectional_border_contacts':overlaps,'bad_faces':bad_faces,
            'verified_original_shape_key_count':len(keys_info),'bmesh_shape_coordinate_drift_before_exact_transfer_um':previous_errors,'uv_layers':uv_names,
            'controls':inserted,'output_face_count':len(candidate[3]),
            'selected_globe_meshes_preserved':all(bc.evaluated_mesh_fingerprint(obj)==eye_hashes[side] for side,obj in eye_objects.items())}
    result['technical_pass']=safe and not overlaps and not bad_faces and hole_counts==oral_prior and result['selected_globe_meshes_preserved']
    return result

try:
    out['baseline_aperture_samples']=oral_prior
    for tag,lower,upper in (('interpolated_additional_lid_loop',0.,0.),('rounded_supported_additional_lid_loop',.46,.26)):
        try:
            result=subdivide(lower,upper)
            result['label']=tag
            if result['technical_pass']:
                result['renders']=bt.render_standard_views(scene,diagnostic_render_dir,tag,views=list(details),res=(480,600),
                    samples=8,focus_boxes=details,use_gpu=True,mode='clay',verify_framing=True,comparison_bounds=frame)['renders']
            out['variants'].append(result)
        except (AssertionError,RuntimeError,AttributeError,StopIteration,KeyError,ValueError) as error:
            out['variants'].append({'label':tag,'technical_pass':False,'failure':traceback.format_exc(limit=3)})
        finally:
            used=body.data
            body.data=original_mesh
            if used is not original_mesh:
                bpy.data.meshes.remove(used)
            bpy.context.view_layer.update()
finally:
    body.data=original_mesh
    assert len(body.data.vertices)==len(p)
with open(report_path,'x') as stream:json.dump(out,stream,indent=2)
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'variants':len(out['variants'])}))
