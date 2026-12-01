from collections import Counter
from math import atan2, sin
from pathlib import Path

layout=json.load(open(orbital_transfer))['mesh']
ear_layout=json.load(open(ear_transfer))['ckpt_134']['form']['mesh']['retained_source_vertex_ids']
remap={old:new for new,old in enumerate(ear_layout)}
start=len(layout['retained_source_vertex_ids'])
assert len(p)==13102

profiles={}
for n,sign in enumerate((1,-1)):
    for c in range(64):
        ids=[remap[start+n*832+13*c+j] for j in range(13)]
        x=(sign*p[ids[7]].x-.03192)/.01293
        z=(p[ids[7]].z-1.65489-.00077*x)/.005
        top=sin(atan2(z,x))
        span=.27+.73*abs(top)**.66
        opacity=span*(1. if top>=0 else .57)
        rims=(0,0,0,0,.06,.28,.83,1.,.68,.10,0,0,0)
        for i,factor in zip(ids,rims):
            if factor:profiles[i]=factor*opacity
mesh=body.data
src_materials=Counter(poly.material_index for poly in mesh.polygons if any(i in profiles for i in poly.vertices))
mats={i:mesh.materials[i] for i in src_materials}
assert all(m is not None and m.use_nodes for m in mats.values())
attr_name='Tarin_Dry_Eyelid_and_Wet_Line'
assert mesh.attributes.get(attr_name) is None
attr=mesh.attributes.new(attr_name,'FLOAT','POINT')
copies={}
for i,orig in mats.items():
    colored=orig.copy()
    colored.name=orig.name+'_TarinLidFinishStudy'
    mesh.materials[i]=colored
    nt=colored.node_tree
    shader=next(n for n in nt.nodes if n.type=='BSDF_PRINCIPLED')
    source=shader.inputs['Base Color']
    mask=nt.nodes.new('ShaderNodeAttribute')
    mask.attribute_name=attr_name
    mix=nt.nodes.new('ShaderNodeMixRGB')
    mix.blend_type='MULTIPLY'
    mix.inputs[2].default_value=(.27,.18,.16,1.)
    nt.links.new(mask.outputs['Fac'],mix.inputs[0])
    if source.is_linked:nt.links.new(source.links[0].from_socket,mix.inputs[1])
    else:mix.inputs[1].default_value=source.default_value
    nt.links.new(mix.outputs[0],source)
    copies[i]=colored

focus=bc.face_focus_boxes(scene)
frame={'min':[-.537,-.2685,0],'max':[.537,.2685,1.79],'center':[0,0,.895],'size':[1.074,.537,1.79]}
results=[]
try:
    for label,power in (('no_lid_tint',0.),('warm_matte_lid_line',.45),('bolder_upper_lid_crease',.76)):
        for i,value in profiles.items():
            mesh.attributes[attr_name].data[i].value=value*power
        body.update_tag(refresh={'DATA'})
        bpy.context.view_layer.update()
        fixed=bt.render_standard_views(scene,diagnostic_render_dir,label,
            views=['face_front','face_three_quarter','face_side'],res=(480,600),samples=8,focus_boxes=focus,
            use_gpu=True,mode='lookdev',verify_framing=True,comparison_bounds=frame)['renders']
        results.append({'label':label,'mask_gain':power,'fixed_renders':fixed})
    with open(report_path,'x') as f:json.dump({'masks_by_native_vertex':profiles,'base_skin_material_by_slot':{i:m.name for i,m in mats.items()},'variants':results},f,separators=(',',':'))
finally:
    for i,orig in mats.items():
        mesh.materials[i]=orig
        bpy.data.materials.remove(copies[i])
    mesh.attributes.remove(mesh.attributes[attr_name])
    bpy.context.view_layer.update()

print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'variants':len(results)}))
