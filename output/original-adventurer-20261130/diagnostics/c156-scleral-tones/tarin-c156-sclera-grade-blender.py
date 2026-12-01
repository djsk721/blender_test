from array import array
from hashlib import sha256
from statistics import mean

objects=[scene.objects['SM_Eye_Seated_'+suffix] for suffix in ('L','R')]
slots=[obj.material_slots[0] for obj in objects]
original_slots=[(slot.link,slot.material) for slot in slots]
original=original_slots[0][1]
assert all(m==original for _,m in original_slots)
principled=next(n for n in original.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
original_node=principled.inputs['Base Color'].links[0].from_node
image=original_node.image
assert image.packed_file and len(image.pixels)==image.size[0]*image.size[1]*4
pixels=array('f',[0.])*len(image.pixels)
image.pixels.foreach_get(pixels)
original_pixels_hash=sha256(pixels.tobytes()).hexdigest()

def smoothstep(a,b,x):
    t=min(1.,max(0.,(x-a)/(b-a)))
    return t*t*(3-2*t)

weights=[]
for i in range(0,len(pixels),4):
    r,g,b,a=pixels[i:i+4]
    # Brightness and neutrality together isolate the pale sclera and exclude
    # the warm amber iris, pupil, and surrounding dark limbal ring.
    weights.append(smoothstep(.43,.63,b)*(1.-smoothstep(.13,.25,r-b)))
assert any(weights) and any(w==0 for w in weights)
local_views={
    'eyes_front_detail':{'target':[0,-.052,1.6543], 'offset':[0.,-.239,.009], 'lens':79.},
    'eyes_three_quarter_detail':{'target':[0,-.052,1.6543], 'offset':[.142,-.24,.012], 'lens':79.},
    'face_three_quarter':{'target':[0,-.010,1.60], 'offset':[.74,-1.32,.027], 'lens':82.},
}
trial_rows=[]
try:
    for label, multiplier, warm in (('current_packed_optic',1.,0.),('muted_ivory',.83,.010),('warm_umber_bounce',.72,.022)):
        copied_image=copied_material=None
        new_data=array('f',pixels)
        changed=0
        try:
            if multiplier<1:
                for offset,w in enumerate(weights):
                    if not w:continue
                    i=4*offset
                    for channel,m in enumerate((1.,-.30,-.60)):
                        x=pixels[i+channel]
                        new_data[i+channel]=max(0.,min(1.,x*(1.+w*(multiplier-1.))+m*warm*w))
                    changed+=1
                assert all(tuple(new_data[i*4:i*4+4])==tuple(pixels[i*4:i*4+4]) for i,w in enumerate(weights) if w==0)
                copied_image=bpy.data.images.new('Tarin native eye swatch '+label,width=image.size[0],height=image.size[1],alpha=True)
                copied_image.colorspace_settings.name=image.colorspace_settings.name
                copied_image.pixels.foreach_set(new_data)
                copied_image.update()
                copied_material=original.copy()
                copied_material.name='Tarin native eye swatch '+label
                copied_material.node_tree.nodes[original_node.name].image=copied_image
                for slot in slots:
                    slot.link='OBJECT'
                    slot.material=copied_material
                bpy.context.view_layer.update()
            renders=bt.render_standard_views(scene,diagnostic_render_dir,label,views=list(local_views),
                res=(720,576),samples=12,focus_boxes=local_views,use_gpu=True,mode='lookdev',verify_framing=True)['renders']
            active=[i for i,w in enumerate(weights) if w>.85]
            assert active
            trial_rows.append({'variant':label,'preserved_texels_with_zero_sclera_mask':weights.count(0.),
                'texels_with_sclera_mask':len(weights)-weights.count(0.), 'changed_texels':changed,
                'source_and_candidate_masked_mean_rgb':[[mean(a[i*4+j] for i in active) for j in range(3)] for a in (pixels,new_data)],
                'trial_float_pixel_sha256':sha256(new_data.tobytes()).hexdigest(),'renders':renders})
        finally:
            if copied_material:
                for slot,(link,material) in zip(slots,original_slots,strict=True):
                    slot.material=material
                    slot.link=link
                bpy.data.materials.remove(copied_material)
            if copied_image:
                bpy.data.images.remove(copied_image)
finally:
    source_check=array('f',[0.])*len(image.pixels)
    image.pixels.foreach_get(source_check)
    assert source_check==pixels
with open(report_path,'x') as f:
    json.dump({'source_eye_material':original.name,'source_eye_image':image.name,'source_pixels_sha256':original_pixels_hash,
        'source_roughness':principled.inputs['Roughness'].default_value,'color_space':image.colorspace_settings.name,
        'trials':trial_rows},f,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'trials':len(trial_rows)}))
