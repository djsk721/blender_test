from pathlib import Path
focus=bc.face_focus_boxes(scene)
focus['eyes_three_quarter']={'target':[0,-.054,1.655], 'offset':[.145,-.265,.012], 'lens':78.}
focus['eyes_far_quarter']={'target':[0.,-.053,1.655],'offset':[-.178,-.231,.008],'lens':78.}
box={'min':[-.537,-.2685,0],'max':[.537,.2685,1.79],'center':[0,0,.895],'size':[1.074,.537,1.79]}
output=bt.render_standard_views(scene,diagnostic_render_dir,'saved_checkpoint_170_topology_matched',
    views=list(focus),res=(480,600),samples=8,focus_boxes=focus,use_gpu=True,mode='clay',
    verify_framing=True,comparison_bounds=box)
with open(report_path,'x') as f:json.dump(output,f,indent=2)
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'renders':len(output['renders'])}))
