from mathutils import Vector

def mesh_records(target):
    root=target.objects.get('EMPTY_Tarin_SwordCarrier')
    assert root is not None and root.parent is None
    return {o.name:{'evaluated_fingerprint':bc.evaluated_mesh_fingerprint(o),'materials':sorted(s.material.name for s in o.material_slots if s.material),
                    'uv_layers':sorted(o.data.uv_layers.keys()),'parent':o.parent.name if o.parent else None}
            for o in target.all_objects if o.type=='MESH'}

carrier=bpy.data.collections['COL_Tarin_SwordCarrier']
sword=bpy.data.collections['COL_Tarin_HookedSword']
restored=mesh_records(carrier)
assert set(restored)==set(technical_validation['carrier_native_meshes']) and len(restored)==16
root=next(o for o in sword.all_objects if o.type=='EMPTY' and o.parent is None)
expected=Matrix(source_matrix)
assert max(abs(v-w) for a,b in zip(root.matrix_world,expected) for v,w in zip(a,b))<1e-7
assert all(row['materials'] and row['uv_layers'] and row['parent']=='EMPTY_Tarin_SwordCarrier' for row in restored.values())
sword_fingerprints={o.name:bc.evaluated_mesh_fingerprint(o) for o in sword.all_objects if o.type=='MESH'}
assert len(sword_fingerprints)==len(technical_validation['tested_sword_meshes'])
# Load the carrier collection into a clean scene to verify the editable library is self-contained.
clean=bpy.data.scenes.new('Carrier_Reopen_QA')
bpy.context.window.scene=clean
with bpy.data.libraries.load(library_path,link=False) as (src,dst):
    assert 'COL_Tarin_SwordCarrier' in src.collections
    dst.collections=['COL_Tarin_SwordCarrier']
reopened=dst.collections[0]
clean.collection.children.link(reopened)
bpy.context.view_layer.update()
# Blender suffixes names for the private library copy when a namesake already exists.
copy_root=next(o for o in reopened.all_objects if o.type=='EMPTY')
assert copy_root.parent is None
geometry={}
for ob in reopened.all_objects:
    if ob.type!='MESH':continue
    assert ob.parent==copy_root
    name=ob.name.rsplit('.',1)[0]
    geometry[name]=bc.evaluated_mesh_fingerprint(ob)
assert geometry=={name:v['evaluated_fingerprint'] for name,v in restored.items()}
dependent_image_names={n.image.name for o in reopened.all_objects if o.type=='MESH' for s in o.material_slots if s.material and s.material.node_tree
                       for n in s.material.node_tree.nodes if n.type=='TEX_IMAGE' and n.image}
packed={key:bool(bpy.data.images[key].packed_file or bpy.data.images[key].packed_files) for key in sorted(dependent_image_names)}
assert packed and all(packed.values())
print('__ORCH_JSON__:'+json.dumps({'reopened_assembly_meshes':restored,'independent_carrier_library_meshes_match':len(geometry),
                                  'approved_sword_placement_preserved':True,'approved_sword_meshes_present':sorted(sword_fingerprints),
                                  'native_library_packed_material_images':packed}))
