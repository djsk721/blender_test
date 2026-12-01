from collections import Counter
import math

export=scene.collection.children.get('COL_Export')
pack=export.children.get('COL_Tarin_HookedSword') if export is not None else None
if pack is None:raise RuntimeError('Required sword collection does not exist inside COL_Export')
meshes=sorted((o for o in pack.all_objects if o.type=='MESH'),key=lambda o:o.name)
roots=[o for o in pack.all_objects if o.type=='EMPTY' and o.parent is None]
assert len(roots)==1 and roots[0].location.length<.0001
assert all(o.parent==roots[0] for o in meshes)
assert set(o for o in scene.objects if o.type=='MESH')==set(meshes)
assert any(o.name=='SM_Acc_Tarin_HookedSword' for o in meshes)

dg=bpy.context.evaluated_depsgraph_get()
records={}
bound_points=[]
for ob in meshes:
    bm=bmesh.new()
    try:
        bm.from_mesh(ob.data)
        faces=len(bm.faces)
        boundary=sum(edge.is_boundary for edge in bm.edges)
        nonmanifold=sum(not edge.is_manifold for edge in bm.edges)
        winding=sum(edge.is_manifold and not edge.is_contiguous for edge in bm.edges)
        near_zero=sum(f.calc_area()<1e-12 for f in bm.faces)
        volume=bm.calc_volume(signed=True)
    finally:bm.free()
    mesh=ob.data
    mesh.calc_loop_triangles()
    uv=mesh.uv_layers.active
    bad_uv=len(mesh.loop_triangles) if uv is None else 0
    if uv is not None:
        for face in mesh.loop_triangles:
            a,b,c=(uv.data[i].uv for i in face.loops)
            u=b-a;v=c-a
            if abs(u.x*v.y-u.y*v.x)<1e-11:bad_uv+=1
    evaluated=ob.evaluated_get(dg)
    bound_points.extend(evaluated.matrix_world@Vector(corner) for corner in evaluated.bound_box)
    records[ob.name]={'vertices':len(mesh.vertices),'polygons':faces,'triangles':len(mesh.loop_triangles),
        'boundary_edges':boundary,'non_manifold_edges':nonmanifold,'inconsistent_winding_edges':winding,
        'near_zero_area_faces':near_zero,'signed_volume_m3':volume,'uv_layers':[l.name for l in mesh.uv_layers],
        'uv_zero_area_triangles':bad_uv,'materials':[mat.name for mat in mesh.materials if mat],
        'modifiers':[item.type for item in ob.modifiers]}
bad=[name for name,d in records.items() if
     any(d[k] for k in ('boundary_edges','non_manifold_edges','inconsistent_winding_edges','near_zero_area_faces','uv_zero_area_triangles'))
     or d['signed_volume_m3']<=0 or not d['materials']]
assert not bad, 'Invalid blade/guard/grip topology or UV: '+json.dumps({k:records[k] for k in bad})
assert len(records)>=5
minimum=Vector(tuple(min(p[i] for p in bound_points) for i in range(3)))
maximum=Vector(tuple(max(p[i] for p in bound_points) for i in range(3)))
size=maximum-minimum
assert .55<=size.z<=.64 and .06<=size.x<=.19 and .01<=size.y<=.10,tuple(size)
assets={mat.name:mat for ob in meshes for mat in ob.data.materials if mat}
textures={}
for material in assets.values():
    if material.node_tree:
        for node in material.node_tree.nodes:
            if node.type=='TEX_IMAGE' and node.image is not None:
                image=node.image
                textures[image.name]={'dimensions':list(image.size),'packed':bool(image.packed_file),
                    'source':image.source,'color_space':image.colorspace_settings.name,
                    'used_by':sorted({material.name,*textures.get(image.name,{}).get('used_by',[])})}
assert textures and all(info['packed'] for info in textures.values()),textures

stage=scene.collection.children.get('COL_Studio')
assert stage is not None
world=bpy.data.worlds.new('W_Tarin_Prop_Studio')
world.use_nodes=True
world.node_tree.nodes.get('Background').inputs['Color'].default_value=(.049,.068,.092,1)
world.node_tree.nodes.get('Background').inputs['Strength'].default_value=.40
scene.world=world
focus=(minimum+maximum)*.5
def area(name,location,energy,color,dim):
    light=bpy.data.lights.new(name,'AREA')
    light.energy=energy;light.color=color;light.shape='RECTANGLE';light.size=dim[0];light.size_y=dim[1]
    lamp=bpy.data.objects.new(name,light)
    stage.objects.link(lamp)
    lamp.location=location
    lamp.rotation_euler=(focus-lamp.location).to_track_quat('-Z','Y').to_euler()
area('KEY_LargeSoftbox',(.46,-.70,.60),62,(1,.90,.77),(.85,.63))
area('FILL_CoolBounce',(-.55,-.35,.32),36,(.72,.84,1),(.48,.90))
area('RIM_SteelEdge',(-.12,.47,.41),86,(.80,.90,1),(.52,.82))
area('LOW_LeatherRelief',(.34,.19,-.30),24,(1,.71,.49),(.44,.43))

camera_data=bpy.data.cameras.new('CAM_Prop_Feature')
camera_data.type='ORTHO'
camera=bpy.data.objects.new('CAM_Prop_Feature',camera_data)
stage.objects.link(camera)
scene.camera=camera
scene.render.engine='CYCLES'
scene.cycles.device='CPU'
scene.cycles.samples=28
scene.cycles.use_denoising=True
scene.render.image_settings.file_format='PNG'
scene.render.image_settings.color_mode='RGB'
scene.render.resolution_percentage=100
scene.render.film_transparent=False
scene.view_settings.view_transform='AgX'
from bpy_extras.object_utils import world_to_camera_view

views={
 'front':((0,-1,0),None),
 'rear':((0,1,0),None),
 'edge':((1,0,0),None),
 'three_quarter':((.61,-1,.20),None),
 'guard_detail':((.34,-1,.09),(0,0,.061)),
}
images=[]
for label,(direction,detail) in views.items():
    target=focus if detail is None else Vector(detail)
    camera.location=target+Vector(direction).normalized()*1.38
    camera.rotation_euler=(target-camera.location).to_track_quat('-Z','Y').to_euler()
    scene.render.resolution_x=720 if detail is None else 960
    scene.render.resolution_y=1040 if detail is None else 760
    camera_data.ortho_scale=.51 if detail is None else .20
    bpy.context.view_layer.update()
    if detail is None:
        for _ in range(8):
            corners=[world_to_camera_view(scene,camera,p) for p in bound_points]
            lo=min(min(v.x,v.y) for v in corners);hi=max(max(v.x,v.y) for v in corners)
            if lo>=.075 and hi<=.925:break
            camera_data.ortho_scale*=1.08
        assert lo>=.07 and hi<=.93,(label,float(lo),float(hi))
    filepath=str(render_dir)+'/'+label+'.png'
    scene.render.filepath=filepath
    assert 'FINISHED' in bpy.ops.render.render(write_still=True)
    images.append({'view':label,'path':filepath,'orthographic_scale':camera_data.ortho_scale,
        'resolution':[scene.render.resolution_x,scene.render.resolution_y]})
# Leave the editable source in a full-object three-quarter camera view.
target=focus
camera.location=target+Vector((.61,-1,.20)).normalized()*1.38
camera.rotation_euler=(target-camera.location).to_track_quat('-Z','Y').to_euler()
camera_data.ortho_scale=next(v['orthographic_scale'] for v in images if v['view']=='three_quarter')
scene.render.resolution_x=720
scene.render.resolution_y=1040
scene.render.filepath='//three_quarter.png'
bpy.ops.file.pack_all()
assert 'FINISHED' in bpy.ops.wm.save_as_mainfile(filepath=blend_path,copy=True,relative_remap=False)

for ob in bpy.context.selected_objects:ob.select_set(False)
for ob in pack.all_objects:ob.select_set(True)
bpy.context.view_layer.objects.active=roots[0]
assert 'FINISHED' in bpy.ops.export_scene.gltf(filepath=glb_path,export_format='GLB',use_selection=True,
    export_animations=False,export_texcoords=True,export_normals=True,export_materials='EXPORT')
print('__ORCH_JSON__:'+json.dumps({'asset_root':roots[0].name,'size_m':list(size),'pivot_world_m':list(roots[0].location),
    'mesh_quality':records,'material_count':len(assets),'packed_textures':textures,'images':images}))
