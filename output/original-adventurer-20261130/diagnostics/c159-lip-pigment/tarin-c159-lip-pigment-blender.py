from math import exp
from mathutils import Vector
from mathutils.bvhtree import BVHTree

body=scene.objects['SM_BaseBody']
obj=body.evaluated_get(bpy.context.evaluated_depsgraph_get())
mesh=obj.to_mesh()
try:
    coords=[obj.matrix_world@v.co for v in mesh.vertices]
    polys=[tuple(p.vertices) for p in mesh.polygons]
    surf=BVHTree.FromPolygons(coords,polys)
    found=surf.ray_cast(Vector((0.,-.25,1.586)),Vector((0.,1.,0.)),.42)
    assert found[2] is not None
    skin_index=mesh.polygons[found[2]].material_index
finally:
    obj.to_mesh_clear()
assert len(coords)==len(body.data.vertices)
slot=body.material_slots[skin_index]
prior=(slot.link,slot.material)
skin=prior[1]
assert skin and skin.use_nodes
layer_name='Tarin Lip Pigment Masks'
assert layer_name not in body.data.color_attributes
attr=body.data.color_attributes.new(name=layer_name,type='FLOAT_COLOR',domain='POINT')

def smoothstep(a,b,x):
    f=min(1.,max(0.,(x-a)/(b-a)))
    return f*f*(3.-2.*f)


def bell(x,m,s):
    return exp(-.5*((x-m)/s)**2)


def srgb(v):
    return v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4

masks=[]
for i,q in enumerate(coords):
    x,y,z=q*1000
    u=abs(x)
    primary=secondary=0.
    if 1570.<z<1593. and u<21. and -100.<y<-66.:
        face=surf.ray_cast(Vector((q.x,-.24,q.z)),Vector((0.,1.,0.)),.4)[0]
        if face is not None and abs(face.y-q.y)<.0017:
            edge=1.-smoothstep(15.8,20.4,u)
            seam=1582.32+.14*bell(u,0.,3.6)+.13*bell(u,18.,4.5)
            top=1587.7+1.15*bell(u,5.1,3.2)-2.30*smoothstep(9.0,18.5,u)
            bottom=1574.7+3.47*smoothstep(7.7,19.7,u)
            primary=edge*smoothstep(bottom,bottom+1.7,z)*(1.-smoothstep(top-1.32,top,z))
            secondary=edge*bell(z,seam,.74)*(.70+.30*bell(u,15.8,3.8))
    attr.data[i].color=(primary,secondary,0.,1.)
    masks.append((primary,secondary))
assert sum(a>0 for a,b in masks)>35
local_views={
   'muzzle_front':{'target':[0.,-.076,1.584],'offset':[0.,-.298,.009],'lens':79.},
   'muzzle_three_quarter':{'target':[0.,-.076,1.584],'offset':[.142,-.279,.012],'lens':79.},
   'face_three_quarter':{'target':[0,-.010,1.60], 'offset':[.74,-1.32,.027], 'lens':82.},
}
trials=[]
try:
    for label,pigment_amt,seam_amt in (('saved_skin_color',0.,0.),('understated_warm_vermilion',.26,.21),('defined_warm_vermilion_with_soft_border',.38,.28)):
        test=None
        try:
            if pigment_amt:
                test=skin.copy()
                test.name='Tarin trial lip pigment '+label
                tree=test.node_tree
                node=next(n for n in tree.nodes if n.type=='BSDF_PRINCIPLED')
                base=node.inputs['Base Color']
                inherited=base.links[0].from_socket if base.is_linked else None
                colors=tree.nodes.new('ShaderNodeVertexColor'); colors.layer_name=layer_name
                channels=tree.nodes.new('ShaderNodeSeparateColor');tree.links.new(colors.outputs['Color'],channels.inputs['Color'])
                wash=tree.nodes.new('ShaderNodeMixRGB'); wash.blend_type='MIX'
                edge=tree.nodes.new('ShaderNodeMixRGB');edge.blend_type='MIX'
                wash.inputs[1].default_value=base.default_value
                if inherited is not None:tree.links.new(inherited,wash.inputs[1])
                for layer,channel,strength,target in ((wash,'Red',pigment_amt,(.51,.30,.258)),(edge,'Green',seam_amt,(.359,.208,.198))):
                    alpha=tree.nodes.new('ShaderNodeMath');alpha.operation='MULTIPLY';alpha.inputs[1].default_value=strength
                    tree.links.new(channels.outputs[channel],alpha.inputs[0])
                    tree.links.new(alpha.outputs[0],layer.inputs[0])
                    layer.inputs[2].default_value=tuple(srgb(v) for v in target)+(1.,)
                tree.links.new(wash.outputs[0],edge.inputs[1]);tree.links.new(edge.outputs[0],base)
                slot.link='OBJECT';slot.material=test
                bpy.context.view_layer.update()
            frames=bt.render_standard_views(scene,diagnostic_render_dir,label,views=list(local_views),res=(720,576),samples=12,
                focus_boxes=local_views,use_gpu=True,mode='lookdev',verify_framing=True)['renders']
            trials.append({'variant':label,'pigment_strength':pigment_amt,'seam_strength':seam_amt,'renders':frames})
        finally:
            if test is not None:
                slot.material=skin;slot.link=prior[0];bpy.data.materials.remove(test)
finally:
    body.data.color_attributes.remove(attr)
with open(report_path,'x') as out:
    json.dump({'native_mesh_and_skin_retained':True,'active_source_skin':skin.name,
               'pigmented_vertex_count':sum(a>0 for a,b in masks),'trials':trials},out,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'comparisons':len(trials)}))
