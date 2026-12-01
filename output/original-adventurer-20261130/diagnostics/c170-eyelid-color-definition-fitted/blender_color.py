from collections import Counter
from hashlib import sha256
from math import exp, sqrt
from pathlib import Path

layout=json.loads(Path(orbital_transfer).read_text())['mesh']
ear=json.loads(Path(ear_transfer).read_text())['ckpt_134']['form']['mesh']['retained_source_vertex_ids']
remap={old:new for new,old in enumerate(ear)}
start=len(layout['retained_source_vertex_ids'])
geometry_digest=bc.evaluated_mesh_fingerprint(body)
sphere_ids=('SM_Eye_Seated_L','SM_Eye_Seated_R')
sphere_hashes={name:bc.evaluated_mesh_fingerprint(scene.objects[name]) for name in sphere_ids}
weights={}
for side,sign in (('L',1),('R',-1)):
    for col in range(64):
        indices=[remap[start+832*(sign<0)+13*col+rail] for rail in range(13)]
        wet=p[indices[7]]
        x=(sign*wet.x-.03192)/.01293
        z=(wet.z-1.65489-.00077*x)/.005
        tr=max(.000001,sqrt(x*x+z*z))
        axial=z/tr
        top=max(0.,axial)
        bottom=max(0.,-axial)
        upper=(top**.64)*(.86+.14*min(1.,max(0.,x+.6)))
        lower=(bottom**.91)*.095
        for rail,upper_profile,lower_profile in ((4,.03,0.),(5,.18,0.),(6,.68,.26),(7,1.,1.),(8,.74,.66),(9,.41,.24),(10,.14,0.)):
            strength=upper_profile*upper+lower_profile*lower
            if strength>.002:weights[indices[rail]]=strength
mesh=body.data
painted_polygons=[f for f in mesh.polygons if set(f.vertices)&weights.keys()]
used_materials=Counter(mesh.polygons[f.index].material_index for f in painted_polygons)
assert used_materials and len(weights)>500
observed_band={name:[min(q),max(q)] for name,q in (
    ('world_z_m',[p[i].z for i in weights]),('absolute_world_x_m',[abs(p[i].x) for i in weights]))}
assert all(p[i].z>1.642 and p[i].z<1.673 and abs(p[i].x)>.015 and abs(p[i].x)<.050 for i in weights), observed_band
before={i:body.material_slots[i].material for i in used_materials}
attribute=mesh.attributes.new('_Tarin_EyelidProbe','FLOAT','POINT')
graphs={}
active_materials={}
try:
    for index,source in before.items():
        assert source and source.use_nodes
        mat=source.copy()
        mat.name='TMP Tarin original eyelid tint '+source.name
        body.material_slots[index].material=mat
        active_materials[index]=mat
        tree=mat.node_tree
        bsdf=[n for n in tree.nodes if n.type=='BSDF_PRINCIPLED']
        assert len(bsdf)==1,(mat.name,[n.type for n in tree.nodes])
        base=bsdf[0].inputs['Base Color']
        direct=tuple(base.default_value)
        existing=base.links[0].from_socket if base.is_linked else None
        readout=tree.nodes.new('ShaderNodeAttribute')
        readout.attribute_type='GEOMETRY'
        readout.attribute_name=attribute.name
        tint=tree.nodes.new('ShaderNodeMixRGB')
        tint.blend_type='MULTIPLY'
        tint.inputs[1].default_value=direct
        tint.inputs[2].default_value=(.23,.13,.095,1.)
        if existing is not None:
            tree.links.new(existing,tint.inputs[1])
        tree.links.new(readout.outputs['Fac'],tint.inputs[0])
        tree.links.new(tint.outputs['Color'],base)
        graphs[index]={'material':source.name,'base_color_direct_rgba':direct,
                       'source_was_linked':existing is not None,'affected_polygons':used_materials[index]}
    frame={'min':[-.537,-.2685,0],'max':[.537,.2685,1.79],'center':[0,0,.895],'size':[1.074,.537,1.79]}
    focus=bc.face_focus_boxes(scene)
    detail={'eyes_near_quarter':{'target':[0,-.054,1.655], 'offset':[.145,-.265,.012], 'lens':78.},
            'eyes_far_quarter':{'target':[0.,-.053,1.655],'offset':[-.178,-.231,.008],'lens':78.}}
    trials=[]
    for tag,scale in (('saved_checkpoint_170_color',0.),('subtle_warm_upper_lash_root_definition',.39),
                      ('clear_warm_upper_lash_root_definition',.68)):
        data=[0.]*len(mesh.vertices)
        for i,strength in weights.items():data[i]=strength*scale
        attribute.data.foreach_set('value',data)
        mesh.update()
        body.update_tag(refresh={'DATA'})
        bpy.context.view_layer.update()
        active_expected=tuple(mesh.materials[i] for i in active_materials)
        fixed=bt.render_standard_views(scene,diagnostic_render_dir,tag,views=['face_front','face_side','face_three_quarter'],
                    res=(480,600),samples=8,focus_boxes=focus,use_gpu=True,mode='lookdev',verify_framing=True,comparison_bounds=frame)['renders']
        close=bt.render_standard_views(scene,diagnostic_render_dir,tag+'_detail',views=list(detail),
                    res=(672,624),samples=12,focus_boxes=detail,use_gpu=True,mode='lookdev',verify_framing=True,comparison_bounds=frame)['renders']
        assert active_expected==tuple(mesh.materials[i] for i in active_materials)
        assert bc.evaluated_mesh_fingerprint(body)==geometry_digest
        assert all(bc.evaluated_mesh_fingerprint(scene.objects[name])==sphere_hashes[name] for name in sphere_ids)
        trials.append({'label':tag,'strength':scale,'defined_points':len(weights) if scale else 0,
                       'fixed_renders':fixed,'detail_renders':close,'geometry_unchanged':True})
finally:
    for index,material in before.items():
        body.material_slots[index].material=material
    mesh.attributes.remove(attribute)
    for temporary in active_materials.values():
        bpy.data.materials.remove(temporary)
    mesh.update()
    bpy.context.view_layer.update()
assert bc.evaluated_mesh_fingerprint(body)==geometry_digest
with open(report_path,'x') as out:
    json.dump({'original_mesh_and_globes_preserved':True,'material_probes':graphs,
               'attribute_weights':weights,'controlled_coordinate_band':observed_band,'variants':trials,'post_probe_original_materials_restored':True},out,indent=2)
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'variants':len(trials)}))
