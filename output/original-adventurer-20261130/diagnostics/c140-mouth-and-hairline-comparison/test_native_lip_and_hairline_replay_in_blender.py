from pathlib import Path
from mathutils import Vector

morphs=json.load(open(oral_study))['ckpt_134']['form']['variants']
oral=next(r for r in morphs if r['tag']=='voiced_upper_lip_and_clean_jaw')
assert not oral['new_body_face_triangle_pairs'] and not any(q['new_openings'] for q in oral['tested_mouth'])
hair=json.load(open(hair_study))['ckpt_134']['form']['trials']
short=next(r for r in hair if r['name']=='short_rim_fairing')
assert short['measured_remaining_skin_spikes']==0 and not short['new_self_overlaps']
remap={i:j for j,i in enumerate(json.load(open(ear_mapping))['ckpt_134']['form']['mesh']['retained_source_vertex_ids'])}
mouth_offsets={remap[int(i)]:v for i,v in oral['native_offsets_world_um'].items() if int(i) in remap}
unsupported=sorted(int(i) for i in oral['native_offsets_world_um'] if int(i) not in remap)
assert not unsupported,unsupported
edits={'SM_BaseBody':('Tarin_ContinuousUpperLipAndMandiblePlanes',mouth_offsets),
       'SM_Hair_CroppedScalp':('Tarin_SnugTempleScalpClearance',{int(i):v for i,v in short['offsets_world_um'].items()})}
if Path(root_lock_study).is_file():
    locks=json.load(open(root_lock_study))['ckpt_134']['form']['trials']
    choice=next((r for r in locks if 'editable_world_offsets_um' in r),None)
    if choice:
        for name,offsets in choice['editable_world_offsets_um'].items():
            edits[name]=('Tarin_SeatedTerminalHairTaper',{int(i):v for i,v in offsets.items()})
targ={n:scene.objects[n] for n in edits}
baseline={n:mesh_eval(o) for n,o in targ.items()}
orig={n:bc.evaluated_mesh_fingerprint(o) for n,o in ((o.name,o) for o in scene.objects if o.type=='MESH' and o.name not in targ)}
def overlaps(row):
    vv,tri,ids,polys,tree=row
    f=[set(r) for r in polys]
    return {tuple(sorted((ids[a],ids[b]))) for a,b in tree.overlap(tree) if ids[a]!=ids[b] and f[ids[a]].isdisjoint(f[ids[b]])}
baseline_cross={n:overlaps(v) for n,v in baseline.items()}
keys={}
for n,(name,values) in edits.items():
    o=targ[n]
    temp=o.data.shape_keys is None
    if temp:o.shape_key_add(name='Basis',from_mix=False)
    basis=o.data.shape_keys.reference_key
    key=o.shape_key_add(name=name,from_mix=False)
    key.relative_key=basis
    inv=o.matrix_world.to_3x3().inverted()
    for i,v in enumerate(basis.data):key.data[i].co=v.co+inv@Vector(values.get(i,(0,0,0)))*1e-6
    key.value=1.
    o.update_tag(refresh={'DATA'})
    keys[n]=(temp,basis,key)
bpy.context.view_layer.update()
fields={n:mesh_eval(o) for n,o in targ.items()}
mouth={}
for m,angle in enumerate(((0,1,0),(0,.994,.109),(-.4,.902,.146),(.4,.902,.146),(-.48,.86,-.11),(.48,.86,-.11))):
    d=Vector(angle).normalized()
    h=d.cross(Vector((0,0,1))).normalized();u=h.cross(d).normalized()
    camera=Vector((0,-.076,1.5821))-d*.14
    num=miss=0;shift=0.0
    for i in range(-173,174):
        for j in range(-30,31):
            q=camera+(h*i+u*j)*.00016
            expected=origin.ray_cast(q,d,.24)[3]
            if expected is None or expected>.16:continue
            actual=fields['SM_BaseBody'][-1].ray_cast(q,d,.24)[3]
            miss+=actual is None or actual>expected+.017
            num+=1
            if actual is not None:shift=max(shift,abs(actual-expected))
    mouth[str(m)]={'sample_count':num,'new_deep_openings':miss,'maximum_depth_difference_mm':shift*1000}
protected={n:bc.evaluated_mesh_fingerprint(scene.objects[n]) for n in orig}
record={n:{'measured_control_count':len(edits[n][1]),'new_body_or_hair_mesh_overlaps':sorted(overlaps(r)-baseline_cross[n])}
        for n,r in fields.items()}
assert protected==orig
assert not any(r['new_body_or_hair_mesh_overlaps'] for r in record.values())
assert not any(r['new_deep_openings'] for r in mouth.values())
frame={'min':[-.537,-.2685,0],'max':[.537,.2685,1.79],'center':[0,0,.895],'size':[1.074,.537,1.79]}
renders=[]
try:
    for mode in ('clay','lookdev'):
        renders+=bt.render_standard_views(scene,diagnostic_render_dir,'shaped_lips_and_seated_hair' if mode=='clay' else 'shaped_lips_and_seated_hair_material',
            views=['face_front','face_side','face_three_quarter'],res=(480,600),samples=8,focus_boxes=bc.face_focus_boxes(scene),use_gpu=True,
            mode=mode,verify_framing=True,comparison_bounds=frame)['renders']
    with open(report_path,'x') as f:json.dump({'edits':record,'verified_protected_meshes':sorted(protected),
            'fixed_renders':renders,'six_view_mouth_seal':mouth,'shape_keys':{n:{t:offsets} for n,(t,offsets) in edits.items()}},f,separators=(',',':'))
finally:
    for n,(temp,basis,key) in keys.items():
        targ[n].shape_key_remove(key)
        if temp:targ[n].shape_key_remove(basis)
    bpy.context.view_layer.update()
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'scoped':len(edits)}))
