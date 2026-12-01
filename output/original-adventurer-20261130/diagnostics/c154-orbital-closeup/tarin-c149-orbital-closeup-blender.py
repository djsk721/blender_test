focus={
    'eyes_front_detail': {'target':[0,-.054,1.655], 'offset':[0,-.29,.008], 'lens':78.},
    'eyes_left_front_detail': {'target':[0,-.054,1.655], 'offset':[.145,-.265,.012], 'lens':78.},
    'eyes_right_front_detail': {'target':[0,-.054,1.655], 'offset':[-.145,-.265,.012], 'lens':78.},
    'eyes_profile_detail': {'target':[.028,-.065,1.653], 'offset':[.295,-.041,.007], 'lens':87.},
}
frame={'min':[-.537,-.2685,0],'max':[.537,.2685,1.79],'center':[0,0,.895],'size':[1.074,.537,1.79]}
report=[]
for mode in ('clay','lookdev'):
    report.extend(bt.render_standard_views(scene,diagnostic_render_dir,
        'orbital_clay' if mode=='clay' else 'orbital_material',
        views=list(focus),res=(768,672),samples=16,focus_boxes=focus,
        use_gpu=True,mode=mode,verify_framing=True,comparison_bounds=frame)['renders'])
with open(report_path,'x') as f:
    json.dump({'source_native_checkpoint_mesh_vertices':len(p),'fixed_renders':report,'camera_specification':focus},f,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'renders':len(report)}))
