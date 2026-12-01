from collections import Counter
from math import exp
from pathlib import Path

scalp=scene.objects['SM_Hair_CroppedScalp']
original=mesh_eval(scalp)
source=json.load(open(hairline_study))['ckpt_134']['form']
measures=[
    (name,w) for name,value in source.items() for w in value['head_reaches_outside_the_hair']
    if w['cover_mesh']==scalp.name and w['skin_to_cover_depth_mm']<.8
]
target_views={'profile':'face_side','near_three_quarter':'face_three_quarter','front':'face_front'}
camdata=bpy.data.cameras.new('Hair_Rim_Clearance_Diagnostic')
cam=bpy.data.objects.new(camdata.name,camdata)
scene.collection.objects.link(cam)
scene.render.resolution_x=480
scene.render.resolution_y=600
scene.render.resolution_percentage=100
focus=bc.face_focus_boxes(scene)
camera_rays=[]
for username,view in target_views.items():
    spec=focus[view]
    offset=Vector(spec['offset'])
    camdata.lens=float(spec['lens'])
    cam.location=Vector(spec['target'])+offset
    cam.rotation_euler=(-offset).to_track_quat('-Z','Y').to_euler()
    bpy.context.view_layer.update()
    quad=camdata.view_frame(scene=scene)
    x0,x1=min(v.x for v in quad),max(v.x for v in quad)
    y0,y1=min(v.y for v in quad),max(v.y for v in quad)
    rot=cam.matrix_world.to_3x3()
    start=cam.matrix_world.translation.copy()
    for m,w in measures:
        if m!=username:continue
        u,v=w['pixel']
        ray=(rot@Vector((x0+(u+.5)*(x1-x0)/480,y0+(v+.5)*(y1-y0)/600,quad[0].z))).normalized()
        _,_,_,skin=origin.ray_cast(start,ray,1.4)
        hit,_,fid,base=original[-1].ray_cast(start,ray,1.4)
        assert abs((base-skin)*1000-w['skin_to_cover_depth_mm'])<.008
        camera_rays.append((m,(u,v),start,ray,skin,base))
        assert hit is not None
assert len(camera_rays)>=9
seed=[]
for _,w in measures:
    p0=Vector(w['head_world_mm'])*.001
    seed.extend([p0,Vector((-p0.x,p0.y,p0.z))])
added_basis=scalp.data.shape_keys is None
if added_basis:
    scalp.shape_key_add(name='Basis',from_mix=False)
ref=scalp.data.shape_keys.reference_key
assert len(ref.data)==len(original[0])
key=scalp.shape_key_add(name='TMP_ContinuousHairlineCoverage',from_mix=False)
key.value=1.
key.relative_key=ref
inv=scalp.matrix_world.to_3x3().inverted()
zero=Vector()
def nonadj(row):
    ps,tris,ids,polys,T=row
    fs=[set(r) for r in polys]
    return {tuple(sorted((ids[i],ids[j]))) for i,j in T.overlap(T) if ids[i]!=ids[j] and fs[ids[i]].isdisjoint(fs[ids[j]])}
baseline_crossings=nonadj(original)
n0=[(original[0][b]-original[0][a]).cross(original[0][c]-original[0][a]) for a,b,c in original[1]]
frame={'min':[-.537,-.2685,0],'max':[.537,.2685,1.79],'center':[0,0,.895],'size':[1.074,.537,1.79]}
try:
    trials=[]
    for tag,distance,gain in (('temple_and_nape_seat',.0042,1.05),('short_rim_fairing',.0035,.89),('wider_fair_temples',.0052,.95)):
        motion={}
        for i,v in enumerate(original[0]):
            d=min((q-v).length for q in seed)
            q0=ref.data[i].co
            if d>distance*2.1:
                key.data[i].co=q0
                continue
            radial=Vector((v.x,v.y-.027,max(0.,v.z-1.680)*.26))
            radial.normalize()
            strength=gain*.001*exp(-.5*(d/distance)**2)
            vec=[round(x*1e6) for x in radial*strength]
            if any(vec):motion[i]=vec
            key.data[i].co=q0+inv@Vector(vec)*1e-6
        scalp.update_tag(refresh={'DATA'})
        bpy.context.view_layer.update()
        after=mesh_eval(scalp)
        normals=[(after[0][b]-after[0][a]).cross(after[0][c]-after[0][a]) for a,b,c in original[1]]
        area=min((b.length/a.length for a,b in zip(n0,normals) if a.length>1e-11),default=1.)
        dot=min((b.normalized().dot(a.normalized()) for a,b in zip(n0,normals) if a.length>1e-11),default=1.)
        crosses=sorted(nonadj(after)-baseline_crossings)
        clearance=[]
        for name,pixel,start,ray,skin,before in camera_rays:
            _,_,_,dep=after[-1].ray_cast(start,ray,1.4)
            clearance.append({'view':name,'pixel':pixel,'before_skin_beyond_hair_mm':(before-skin)*1000,
                              'after_skin_beyond_hair_mm':(dep-skin)*1000 if dep is not None else None})
        positive=[r for r in clearance if r['after_skin_beyond_hair_mm'] is None or r['after_skin_beyond_hair_mm']>.0005]
        row={'name':tag,'shape_controls':len(motion),'min_area_ratio':area,'min_normal_dot':dot,
             'new_self_overlaps':crosses,'measured_remaining_skin_spikes':len(positive),'measured_clearance_by_ray':clearance}
        if not crosses and area>.7 and dot>.53 and len(positive)<len(camera_rays)*.48:
            row['offsets_world_um']=motion
            row['renders']=[]
            for mode in ('clay','lookdev'):
                row['renders']+=bt.render_standard_views(scene,diagnostic_render_dir,tag if mode=='clay' else tag+'_material',
                    views=['face_front','face_side','face_three_quarter'],res=(480,600),samples=8,focus_boxes=focus,
                    use_gpu=True,mode=mode,verify_framing=True,comparison_bounds=frame)['renders']
        trials.append(row)
    with open(report_path,'x') as f:json.dump({'exact_c134_rays_selected':len(camera_rays),'design_hair_roll_objects_preserved':True,'trials':trials},f,separators=(',',':'))
finally:
    scalp.shape_key_remove(key)
    if added_basis:scalp.shape_key_remove(ref)
    bpy.data.objects.remove(cam,do_unlink=True)
    bpy.data.cameras.remove(camdata)
    bpy.context.view_layer.update()
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'trace_count':len(camera_rays)}))
