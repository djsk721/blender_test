from hashlib import sha256
from struct import pack

source=json.load(open(scar_study))['ckpt_150']['form']
trial=next(r for r in source['trials'] if r['label']=='short_healed_brow_scar_with_fitted_ends')
targets={int(i):Vector(v)*1e-6+Vector((0.,-.000455,0.)) for i,v in trial['offsets_world_um'].items()}
scar=scene.objects['SM_Brow_HealedCut_R']
initial,triangles,owners,polygon_faces,old_tree=mesh_eval(scar)
assert len(initial)==len(targets)==192,(len(initial),len(targets))
brow=body.data.uv_layers['AnteriorBrowProjection']
verify=json.load(open(brow_study))['ckpt_150']['form']
assert max((brow.uv[int(i)].vector-Vector(v)).length for i,v in verify['new_uv_values'].items())<1e-7,'stored brow atlas mismatch'
basis=scar.data.shape_keys.reference_key
key=scar.shape_key_add(name='TMP_Tarin_FittedHealedRightBrow',from_mix=False)
key.relative_key=basis
key.value=1.
world_to_local=scar.matrix_world.to_3x3().inverted()

def count_intersections(tree):
    return len(tree.overlap(origin))

def samples(positions, triangles):
    gaps=[]
    bary=[(1.,0.,0.),(.66,.17,.17),(.17,.66,.17),(.17,.17,.66),
          (.50,.50,0.),(.50,0.,.50),(0.,.50,.50),(.33,.33,.34)]
    for tri in triangles:
        a,b,c=(positions[i] for i in tri)
        for w0,w1,w2 in bary:
            q=w0*a+w1*b+w2*c
            h=origin.ray_cast(Vector((q.x,-.23,q.z)),Vector((0,1,0)),.35)[0]
            assert h is not None
            gaps.append((h.y-q.y)*1000)
    return {'sample_count':len(gaps),'min_mm':min(gaps),'max_mm':max(gaps),
            'interior_sample_points_below_skin':sum(d<0 for d in gaps)}
old_clear=samples(initial,triangles)
try:
    for i,entry in enumerate(basis.data):key.data[i].co=entry.co+world_to_local@targets[i]
    bpy.context.view_layer.update()
    output,tris_after,_,f,out_tree=mesh_eval(scar)
    assert polygon_faces==f,'native scar polygon topology changed'
    transfer_error=max((a-b-targets[i]).length for i,(a,b) in enumerate(zip(output,initial,strict=True)))
    validated=samples(output,tris_after)
    before_overlap=count_intersections(old_tree)
    after_overlap=count_intersections(out_tree)
    alt_normal_dot=[]
    area_ratios=[]
    for i,j,k in sorted(set(triangles)|set(tris_after)):
        p0=(initial[j]-initial[i]).cross(initial[k]-initial[i])
        p1=(output[j]-output[i]).cross(output[k]-output[i])
        if p0.length>2e-12:
            area_ratios.append(p1.length/p0.length)
            alt_normal_dot.append(p0.normalized().dot(p1.normalized()) if p1.length>2e-12 else -1.)
    calibrated={'source_uv_exact':True,'tool_checked_mesh_vertices':len(targets),'max_control_transfer_error_m':transfer_error,
       'source_surface_contact_clearance':old_clear,'result_surface_contact_clearance':validated,
       'body_scar_collision_triangles_before_and_after':[before_overlap,after_overlap],
       'fit_shift_anterior_mm':.455,'verified_offsets_world_um':{str(i):[round(c*1e6) for c in q] for i,q in targets.items()},
       'matching_mesh_topology':True,'evaluated_tessellations_identical':triangles==tris_after,'minimum_edited_triangle_area_ratio':min(area_ratios),
       'minimum_original_to_edited_normal_dot':min(alt_normal_dot),'inverted_triangles':sum(d<=0 for d in alt_normal_dot)}
    if transfer_error<7e-7 and not after_overlap and not validated['interior_sample_points_below_skin'] and not calibrated['inverted_triangles']:
        focus=bc.face_focus_boxes(scene)
        focus['brows_right_front_detail']={'target':[0,-.054,1.669], 'offset':[-.150,-.285,.010], 'lens':75.}
        frame={'min':[-.537,-.2685,0],'max':[.537,.2685,1.79],'center':[0,0,.895],'size':[1.074,.537,1.79]}
        calibrated['rendered']=bt.render_standard_views(scene,diagnostic_render_dir,'verified_seated_right_brow_scar',
            views=['face_front','face_three_quarter','brows_right_front_detail'],res=(640,720),samples=12,focus_boxes=focus,use_gpu=True,
            mode='lookdev',verify_framing=True,comparison_bounds=frame)['renders']
        calibrated['status']='PASS'
    else:
        calibrated['status']='FAIL'
    with open(report_path,'x') as f:json.dump(calibrated,f,separators=(',',':'))
finally:
    scar.shape_key_remove(key)
    bpy.context.view_layer.update()
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'status':calibrated['status']}))
