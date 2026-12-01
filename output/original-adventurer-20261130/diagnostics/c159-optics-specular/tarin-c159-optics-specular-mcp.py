from array import array
from hashlib import sha256
from pathlib import Path

names=('SM_Eye_Seated_L','SM_Eye_Seated_R')
optic=[scene.objects[n] for n in names]
slots=[obj.material_slots[0] for obj in optic]
original_slots=[(slot.link,slot.material) for slot in slots]
material=original_slots[0][1]
assert all(m==material for _,m in original_slots)
original=next(n for n in material.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
texture_node=original.inputs['Base Color'].links[0].from_node.name
assert original.inputs['Roughness'].default_value>0
f=Path(eye_texture)
assert sha256(f.read_bytes()).hexdigest()==expected_hash
texture=bpy.data.images.load(str(f),check_existing=False)
texture.colorspace_settings.name='sRGB'
texture.pack()
assert texture.packed_file.data==f.read_bytes()
raw=array('f',[0.])*len(texture.pixels)
texture.pixels.foreach_get(raw)
assert sha256(raw.tobytes()).hexdigest()==expected_pixel_hash
views={
    'eyelids_front':{'target':[0,-.052,1.6543], 'offset':[0.,-.239,.009], 'lens':79.},
    'eyelids_three_quarter':{'target':[0,-.052,1.6543], 'offset':[.142,-.24,.012], 'lens':79.},
    'face_three_quarter':{'target':[0,-.010,1.60], 'offset':[.74,-1.32,.027], 'lens':82.},
}
results=[]
try:
    for variant,use_new,roughness,ior_level in (('original_amber_enamel',False,None,None),
                ('muted_ivory_existing_catchlight',True,None,None),
                ('muted_ivory_softer_catchlight',True,.30,.35)):
        override=None
        try:
            if use_new:
                override=material.copy()
                override.name='Tarin amber enamel diagnostic '+variant
                override.node_tree.nodes[texture_node].image=texture
                active=override.node_tree.nodes[original.name]
                if roughness is not None:active.inputs['Roughness'].default_value=roughness
                if ior_level is not None:active.inputs['Specular IOR Level'].default_value=ior_level
                for slot in slots:
                    slot.link='OBJECT'
                    slot.material=override
            else:
                active=original
            bpy.context.view_layer.update()
            report=bt.render_standard_views(scene,diagnostic_render_dir,variant,views=list(views),res=(720,576),
                    samples=14,focus_boxes=views,use_gpu=True,mode='lookdev',verify_framing=True)['renders']
            results.append({'variant':variant,'renders':report,
                'roughness':active.inputs['Roughness'].default_value,
                'specular_ior_level':active.inputs['Specular IOR Level'].default_value})
        finally:
            if override is not None:
                for slot,(link,previous) in zip(slots,original_slots,strict=True):
                    slot.material=previous
                    slot.link=link
                bpy.data.materials.remove(override)
finally:
    bpy.data.images.remove(texture)
with open(report_path,'x') as out:
    json.dump({'original_meshes_and_eye_uvs_unchanged':True,'packed_texture_sha256':expected_hash,
               'reopened_pixel_sha256':expected_pixel_hash,'trials':results},out,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'comparisons':len(results)}))
