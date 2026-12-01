from pathlib import Path

base=Path('/tmp')
src=(base/'tarin-c159-wet-margin-preserved-lid-blender.py').read_text()
a=src.index('def draft('); b=src.index('def triangle_quality(',a)
src=src[:a]+'''from hashlib import sha256
from array import array

parts=json.load(open(component_path))
body_offsets={}
for kind,row in parts['validated_components'].items():
    body_offsets[kind]={int(i):Vector(u)*1e-6 for i,u in row['offsets_world_um'].items()}
assert set(body_offsets)=={'lids','cheek','outer_corner'}

def draft(dry_strength,cheek_strength,corner_strength,unused):
    controls={}
    if not dry_strength:return controls
    for kind,factor in [('lids',dry_strength),('cheek',cheek_strength),('outer_corner',corner_strength)]:
        if not factor:continue
        for i,v in body_offsets[kind].items():
            additions=v*factor
            old=controls.get(i)
            if old is not None and kind=='outer_corner':
                # Where two orbital tests moved the same rail, cap the
                # combined depth contribution while applying the aperture's
                # tested x and z motion to the outer corner.
                depth=old.y+additions.y
                limit=max(abs(old.y),abs(additions.y))*1.20
                additions.y=max(-limit,min(limit,depth))-old.y
            result=controls.get(i,Vector())+additions
            vals=[round(t*1e6) for t in result]
            if any(vals):controls[i]=Vector(vals)*1e-6
            elif i in controls:del controls[i]
    return controls

shape_offsets={}
texture_path=Path(parts['material']['packed_png'])
assert sha256(texture_path.read_bytes()).hexdigest()==parts['material']['png_sha256']
texture=bpy.data.images.load(str(texture_path),check_existing=False)
texture.colorspace_settings.name='sRGB'
texture.pack()
assert texture.packed_file.data==texture_path.read_bytes()
pixels=array('f',[0.])*len(texture.pixels)
texture.pixels.foreach_get(pixels)
assert sha256(pixels.tobytes()).hexdigest()==parts['material']['pixel_sha256']
eye_slots=[scene.objects['SM_Eye_Seated_'+a].material_slots[0] for a in ('L','R')]
prior=[(slot.link,slot.material) for slot in eye_slots]
source_eye=prior[0][1]
assert all(material==source_eye for link,material in prior)
calibrated=source_eye.copy()
calibrated.name='Tarin eye material diagnostic packed muted ivory'
shader=next(n for n in calibrated.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
shader.inputs['Base Color'].links[0].from_node.image=texture
shader.inputs['Roughness'].default_value=parts['material']['roughness']
shader.inputs['Specular IOR Level'].default_value=parts['material']['specular_IOR_level']


def select_material(enabled):
    for slot,(old_link,old_material) in zip(eye_slots,prior,strict=True):
        if enabled:
            slot.link='OBJECT'
            slot.material=calibrated
        else:
            slot.material=old_material
            slot.link=old_link
    bpy.context.view_layer.update()

'''+src[b:]
a=src.index('local_views='); b=src.index('from hashlib',a)
src=src[:a]+'''local_views={
    'muzzle_three_quarter':{'target':[0.,-.076,1.584],'offset':[.142,-.279,.012],'lens':79.},
    'eyes_front':{'target':[0.,-.052,1.655],'offset':[0.,-.275,.006],'lens':86.},
    'eyes_other_three_quarter':{'target':[0.,-.052,1.655],'offset':[-.153,-.255,.008],'lens':85.},
}

'''+src[b:]
a=src.index("('saved_checkpoint_159_face'");b=src.index(':\n        moves=',a)
src=src[:a]+'''('saved_checkpoint_159_face',0.,0.,0.,0.),
        ('integrated_shape_with_selected_material',1.,1.,0.,1.),
        ('integrated_shape_with_rounded_outer_corner',1.,1.,1.,1.))'''+src[b:]
src=src.replace("            row['fixed_renders']=[]","            select_material(bool(jaw))\n            row['fixed_renders']=[]")
src=src.replace("'exact_mouth_lattice':oral,'body_controls':len(moves)}","'exact_mouth_lattice':oral,'body_controls':len(moves),'calibrated_eye_material':bool(jaw)}")
src=src.replace("    body.shape_key_remove(key)","    select_material(False)\n    bpy.data.materials.remove(calibrated)\n    bpy.data.images.remove(texture)\n    body.shape_key_remove(key)")
p=base/'tarin-c159-composite-eye-cheek-study-blender.py';compile(src,str(p),'exec');p.write_text(src)
src=(base/'tarin-native-c159-wet-margin-preserved-lid.py').read_text()
for a,b in [('tarin-c159-wet-margin-preserved-lid-blender.py',p.name),('tarin-c159-wet-margin-preserved-lid-','tarin-c159-composite-eye-cheek-'),('reduce_upper_lid_padding_and_blend_lower_lid_banks_without_moving_the_wet_margin','verify_integrated_cheek_lid_outer_canthus_and_packed_eye_material'),('diagnostics/c159-wet-margin-preserved-lid','diagnostics/c159-composite-eye-cheek'),('face-native-c159-wet-margin-preserved-lid-study.json','face-native-c159-composite-eye-cheek-study.json')]:
    src=src.replace(a,b)
src=src.replace("report_path=str(output),diagnostic_render_dir=", "report_path=str(output),component_path=str(base/'face-native-c159-composite-selected-components.json'),diagnostic_render_dir=")
p=base/'tarin-native-c159-composite-eye-cheek-study.py';compile(src,str(p),'exec');p.write_text(src)
