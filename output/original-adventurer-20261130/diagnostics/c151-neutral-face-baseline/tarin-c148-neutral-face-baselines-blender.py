focus=bc.face_focus_boxes(scene)
frame={'min':[-.537,-.2685,0],'max':[.537,.2685,1.79],'center':[0,0,.895],'size':[1.074,.537,1.79]}
report=[]
for mode in ('clay','lookdev'):
    report.extend(bt.render_standard_views(scene,diagnostic_render_dir,
        'saved_checkpoint' if mode=='clay' else 'saved_checkpoint_material',
        views=['face_front','face_side','face_three_quarter'],res=(480,600),samples=8,
        focus_boxes=focus,use_gpu=True,mode=mode,verify_framing=True,comparison_bounds=frame)['renders'])
with open(report_path,'x') as f:
    json.dump({'source_native_checkpoint_mesh_vertices':len(p),'fixed_renders':report},f,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'renders':len(report)}))
