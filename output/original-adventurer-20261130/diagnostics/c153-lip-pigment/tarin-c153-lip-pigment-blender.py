from pathlib import Path
from array import array
from math import exp
from statistics import median

scene_lips=[]
def surface_y(x,z):
    v=origin.ray_cast(Vector((x*.001,-.23,z*.001)),Vector((0,1,0)),.35)[0]
    return v.y*1000 if v else None

for column in range(-22,23):
    samples=[]
    for i in range(81):
        z=1580.0+i*.06
        center=surface_y(column,z)
        left=surface_y(column,z-.50)
        right=surface_y(column,z+.50)
        if None not in (center,left,right):
            score=center-(left+right)/2-.046*abs(z-1582.2)
            samples.append((score,z))
    assert samples
    scene_lips.append(max(samples)[1])
line=[]
for i in range(45):
    line.append(median(scene_lips[max(0,i-2):min(len(scene_lips),i+3)]))

def seam_height(x):
    k=max(0.,min(43.999,x+22.))
    i=int(k)
    return line[i]*(1-k+i)+line[i+1]*(k-i)

def mask_for(x,z):
    a=abs(x)
    w=max(0.,min(1.,(24.-a)/5.6))
    w=w*w*(3.-2.*w)
    diff=z-seam_height(x)
    upper=2.43+1.30*exp(-.5*((a-5.7)/2.6)**2)
    lower=4.44*(.55+.45*exp(-.5*(a/11.5)**2))
    radius=(upper if diff>=0 else lower)
    distance=abs(diff)/radius
    edge=max(0.,min(1.,(1.18-distance)/.36))
    edge=edge*edge*(3.-2.*edge)
    center_tone=.61+.39*exp(-.5*((a-5.5)/11)**2)
    return w*edge*center_tone*(.8 if diff>=0 else .87)

uv_layer=body.data.uv_layers.new(name='Tarin_Diagnostic_VermilionProjection',do_init=False)
for f in body.data.polygons:
    act=all(-.11<p[i].y<-.048 and 1.567<p[i].z<1.605 and abs(p[i].x)<.033 for i in f.vertices)
    for l in f.loop_indices:
        v=p[body.data.loops[l].vertex_index]
        uv_layer.uv[l].vector=(.5+v.x/.068,(v.z-1.567)/.040) if act else (-1.,-1.)

channels=320,192
im=bpy.data.images.new('TMP_Tarin_VermilionColorMask',width=channels[0],height=channels[1],alpha=True,float_buffer=True)
im.colorspace_settings.name='Linear Rec.709'
pixels=array('f')
for iy in range(channels[1]):
    z=1567.+40.*(iy+.5)/channels[1]
    for ix in range(channels[0]):
        x=68.*((ix+.5)/channels[0]-.5)
        seam=seam_height(x)
        color=(.293,.093,.071) if z>seam else (.346,.136,.111)
        pixels.extend((*color,mask_for(x,z)))
im.pixels.foreach_set(pixels)
im.update()
materials={}
for index,mat in enumerate(body.data.materials):
    if not mat or not mat.use_nodes:continue
    edited=mat.copy()
    body.data.materials[index]=edited
    nodes=edited.node_tree.nodes
    links=edited.node_tree.links
    root=next(n for n in nodes if n.type=='BSDF_PRINCIPLED')
    texture=nodes.new('ShaderNodeTexImage')
    texture.image=im
    texture.extension='CLIP'
    coord=nodes.new('ShaderNodeUVMap')
    coord.uv_map=uv_layer.name
    links.new(coord.outputs['UV'],texture.inputs['Vector'])
    amount=nodes.new('ShaderNodeMath')
    amount.operation='MULTIPLY'
    links.new(texture.outputs['Alpha'],amount.inputs[0])
    mix=nodes.new('ShaderNodeMixRGB')
    links.new(amount.outputs[0],mix.inputs[0])
    value=root.inputs['Base Color']
    if value.is_linked:links.new(value.links[0].from_socket,mix.inputs[1])
    else:mix.inputs[1].default_value=value.default_value
    links.new(texture.outputs['Color'],mix.inputs[2])
    links.new(mix.outputs[0],value)
    materials[index]=(mat,edited,amount)

focus={
    'muzzle_front':{'target':[0.,-.076,1.584],'offset':[0.,-.298,.009],'lens':79.},
    'muzzle_three_quarter':{'target':[0.,-.076,1.584],'offset':[.142,-.279,.012],'lens':79.},
    'muzzle_profile':{'target':[0.,-.076,1.584],'offset':[.303,-.009,.011],'lens':79.},
}
frame={'min':[-.537,-.2685,0],'max':[.537,.2685,1.79],'center':[0,0,.895],'size':[1.074,.537,1.79]}
variants=[]
try:
    for label,strength in (('same_skin_material_without_vermilion',0.),('natural_warm_lip_definition',.48),('cleaner_role_distinction_between_lip_planes',.71)):
        for _,_,factor in materials.values():factor.inputs[1].default_value=strength
        bpy.context.view_layer.update()
        capture=bt.render_standard_views(scene,diagnostic_render_dir,label,views=list(focus),res=(768,672),samples=16,
            focus_boxes=focus,use_gpu=True,mode='lookdev',verify_framing=True,comparison_bounds=frame)['renders']
        q=mesh_eval(body)[0]
        drift=max((a-b).length for a,b in zip(p,q,strict=True))
        assert drift<1e-8
        variants.append({'label':label,'strength':strength,'max_world_vertex_drift_m':drift,'fixed_renders':capture})
    image_path=str(Path(diagnostic_render_dir)/'Tarin_VermilionDiagnostic.png')
    im.filepath_raw=image_path
    im.file_format='PNG'
    im.save()
    with open(report_path,'x') as f:json.dump({'oral_seam_z_mm_by_x_mm':dict(zip(range(-22,23),line)),
        'variants':variants,'blender_texture':image_path,'palette_source':'existing warm umber design'},f,separators=(',',':'))
finally:
    for index,(mat,edited,_) in materials.items():
        body.data.materials[index]=mat
        bpy.data.materials.remove(edited)
    body.data.uv_layers.remove(uv_layer)
    bpy.data.images.remove(im)
    bpy.context.view_layer.update()
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'variants':len(variants)}))
