from array import array
from statistics import mean
from math import exp, sqrt

d=json.load(open(brow_study))['ckpt_150']['form']
projection=body.data.uv_layers[d['uv_layer']]
old_uv={int(i):projection.uv[int(i)].vector.copy() for i in d['new_uv_values']}
for index,value in d['new_uv_values'].items():projection.uv[int(index)].vector=value
scar=scene.objects['SM_Brow_HealedCut_R']
image=bpy.data.images['Tarin_BrowArcs_Scar']
w,h=image.size
rgba=array('f',[0.]*(w*h*4))
image.pixels.foreach_get(rgba)
strokes=[]
for row in range(h):
    z=1631+93*(row+.5)/h
    if not 1666<z<1690:continue
    dark=[]
    pale=[]
    for col in range(w//2):
        x=152*((col+.5)/w-.5)
        k=4*(row*w+col)
        r,g,b,a=rgba[k:k+4]
        if not(-47<x<-26) or a<.17:continue
        if r>.35 and g>.22:
            pale.append((x,a))
        elif r<.33:dark.append(x)
    if pale:
        center=sum(x*a for x,a in pale)/sum(a for x,a in pale)
        strokes.append((z,center,sqrt(sum((x-center)**2 for x,a in pale)/len(pale)) if len(pale)>1 else .13,
                        len(dark)))
assert len(strokes)>12,strokes
central=[(z,x) for z,x,sigma,k in strokes if sigma>.15]
if not central:central=[(z,x) for z,x,sigma,k in strokes]
mean_z=mean(z for z,x in central)
mean_x=mean(x for z,x in central)
slope=sum((z-mean_z)*(x-mean_x) for z,x in central)/sum((z-mean_z)**2 for z,x in central)
before=mesh_eval(scar)[0]
basis=scar.data.shape_keys.reference_key
k=scar.shape_key_add(name='TMP_PaleScarOnRightBrow',from_mix=False)
k.relative_key=basis
k.value=1.
invert=scar.matrix_world.to_3x3().inverted()
focus={
    'brows_front_detail': {'target':[0,-.054,1.669], 'offset':[0,-.32,.008], 'lens':75.},
    'brows_left_front_detail': {'target':[0,-.054,1.669], 'offset':[.150,-.285,.010], 'lens':75.},
    'brows_right_front_detail': {'target':[0,-.054,1.669], 'offset':[-.150,-.285,.010], 'lens':75.},
}
frame={'min':[-.537,-.2685,0],'max':[.537,.2685,1.79],'center':[0,0,.895],'size':[1.074,.537,1.79]}
report=[]
try:
    for tag,amount,length in (('scar_after_brow_uv_only',0.,1.),
                       ('subtle_pale_scar_seated_in_brow_gap',.88,.81),
                       ('short_healed_brow_scar_with_fitted_ends',1.,.72)):
        changes={}
        clearances=[]
        for i,point in enumerate(before):
            x,y,z=point*1000
            x_fit=x-(-36.5+.345*(z-1677))
            target_z=1677+(z-1677)*length
            target_x=(1-amount)*x+amount*(mean_x+slope*(target_z-mean_z)+x_fit*.70)
            q=Vector((target_x*.001,point.y,target_z*.001))
            contact=origin.ray_cast(Vector((q.x,-.23,q.z)),Vector((0,1,0)),.35)[0]
            assert contact is not None
            relief=(.095+.18*exp(-.5*((z-1677)/2.3)**2))*.001
            if amount:q.y=contact.y-relief
            clearances.append((contact.y-q.y)*1000)
            edit=tuple(round(a*1e6) for a in q-point)
            if any(edit):changes[i]=edit
            k.data[i].co=basis.data[i].co+invert@(Vector(edit)*1e-6)
        bpy.context.view_layer.update()
        renders=bt.render_standard_views(scene,diagnostic_render_dir,tag,views=list(focus),
          res=(768,672),samples=16,focus_boxes=focus,use_gpu=True,mode='lookdev',verify_framing=True,comparison_bounds=frame)['renders']
        report.append({'label':tag,'offsets_world_um':changes,'surface_clearance_mm':[min(clearances),max(clearances)],'fixed_renders':renders})
    with open(report_path,'x') as f:json.dump({'source_atlas_stroke_samples_mm':strokes,'fit_mid_z_mm':mean_z,
        'fit_mid_x_mm':mean_x,'fit_slope_x_per_z':slope,'trials':report},f,separators=(',',':'))
finally:
    for i,value in old_uv.items():projection.uv[i].vector=value
    scar.shape_key_remove(k)
    bpy.context.view_layer.update()
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'variants':len(report)}))
