from array import array
from hashlib import sha256
from pathlib import Path

objects=[scene.objects[f'SM_Eye_Seated_{side}'] for side in ('L','R')]
material=objects[0].material_slots[0].material
assert all(o.material_slots[0].material==material for o in objects)
principled=next(n for n in material.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
source=principled.inputs['Base Color'].links[0].from_node.image
assert source.name=='Tarin_Painted_Amber' and source.packed_file
pixels=array('f',[0.])*len(source.pixels)
source.pixels.foreach_get(pixels)
assert sha256(pixels.tobytes()).hexdigest()==expected_source_hash

def smoothstep(a,b,x):
    t=min(1.,max(0.,(x-a)/(b-a)))
    return t*t*(3-2*t)

modified=array('f',pixels)
mask=[]
for i in range(0,len(pixels),4):
    r,g,b,a=pixels[i:i+4]
    weight=smoothstep(.43,.63,b)*(1.-smoothstep(.13,.25,r-b))
    mask.append(weight)
    if not weight:
        continue
    for channel,shift in enumerate((1.,-.30,-.60)):
        value=pixels[i+channel]
        modified[i+channel]=max(0.,min(1.,value*(1.-.17*weight)+shift*.010*weight))
assert sha256(modified.tobytes()).hexdigest()==expected_preview_hash
outfile=Path(texture_path)
assert not outfile.exists()
outfile.parent.mkdir(parents=True,exist_ok=True)
swatch=bpy.data.images.new('Tarin_Painted_Amber_Muted_Ivory',width=source.size[0],height=source.size[1],alpha=True)
swatch.colorspace_settings.name=source.colorspace_settings.name
swatch.filepath_raw=str(outfile)
swatch.file_format='PNG'
swatch.pixels.foreach_set(modified)
swatch.update()
swatch.save()
reopened=bpy.data.images.load(str(outfile),check_existing=False)
reopened.colorspace_settings.name='sRGB'
packed=array('f',[0.])*len(reopened.pixels)
reopened.pixels.foreach_get(packed)
protected=[i for i,w in enumerate(mask) if not w]
max_error=max(abs(a-b) for a,b in zip(packed,modified,strict=True))
assert max_error<=.002
assert all(packed[4*i:4*i+4]==pixels[4*i:4*i+4] for i in protected)
assert all(a==b for a,b in zip(packed[3::4],pixels[3::4],strict=True))
original_unchanged=array('f',[0.])*len(source.pixels)
source.pixels.foreach_get(original_unchanged)
assert original_unchanged==pixels
reopened.pack()
assert reopened.packed_file and reopened.packed_file.data==outfile.read_bytes()
report={'gate':'PASS','source_image':source.name,'source_live_image_unchanged':True,
        'source_image_pixel_sha256':expected_source_hash,'validated_diagnostic_float_pixel_sha256':expected_preview_hash,
        'reopened_image_pixel_sha256':sha256(packed.tobytes()).hexdigest(),'texture_png_sha256':sha256(outfile.read_bytes()).hexdigest(),
        'protected_iris_pupil_and_border_texels':len(protected),'mask_texels':len(mask)-len(protected),
        'source_alpha_exact':True,'max_8_bit_reopen_channel_error':max_error,
        'dimensions':list(reopened.size),'color_space':reopened.colorspace_settings.name,'packed_roundtrip_ok':True,
        'production_status':'Preparation only. No scene materials or formal checkpoint changed.'}
with open(report_path,'x') as f:json.dump(report,f,indent=2);f.write('\n')
print('__ORCH_JSON__:'+json.dumps({'reopened_texture':True,'protected_texels':len(protected)}))
