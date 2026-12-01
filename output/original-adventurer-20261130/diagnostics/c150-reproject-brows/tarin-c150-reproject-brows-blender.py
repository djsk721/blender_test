projection=body.data.uv_layers.get('AnteriorBrowProjection')
assert projection is not None
stored={l.index:projection.uv[l.index].vector.copy() for l in body.data.loops}
changes={}
by_face={}
for poly in body.data.polygons:
    locations=[p[k] for k in poly.vertices]
    # Re-evaluate the original projection only on the anterior face. Leave
    # the shared albedo, skin texture UVs and full body atlas intact.
    if not all(q.y<-.021 and abs(q.x)<.076 for q in locations):continue
    if not all(1.629<q.z<1.725 for q in locations):continue
    for li in poly.loop_indices:
        q=p[body.data.loops[li].vertex_index]
        uv=Vector((.5+q.x/.152,(q.z-1.631)/.093))
        if (uv-stored[li]).length>1e-7:
            changes[li]=uv
            by_face[li]=poly.index
assert len(changes)>50
focus={
    'brows_front_detail': {'target':[0,-.054,1.669], 'offset':[0,-.32,.008], 'lens':75.},
    'brows_left_front_detail': {'target':[0,-.054,1.669], 'offset':[.150,-.285,.010], 'lens':75.},
    'brows_right_front_detail': {'target':[0,-.054,1.669], 'offset':[-.150,-.285,.010], 'lens':75.},
}
frame={'min':[-.537,-.2685,0],'max':[.537,.2685,1.79],'center':[0,0,.895],'size':[1.074,.537,1.79]}
report={}
try:
    for label,data in (('source_brow_projection',{}),('brow_projection_registered_to_saved_face',changes)):
        for index,uv in data.items():projection.uv[index].vector=uv
        body.update_tag(refresh={'DATA'})
        bpy.context.view_layer.update()
        q=mesh_eval(body)[0]
        assert sum((a-b).length_squared for a,b in zip(q,p))<1e-12
        report[label]=bt.render_standard_views(scene,diagnostic_render_dir,label,views=list(focus),
           res=(768,672),samples=16,focus_boxes=focus,use_gpu=True,mode='lookdev',verify_framing=True,comparison_bounds=frame)['renders']
    record={'uv_layer':projection.name,'edited_corners':len(changes),
            'faces_with_edited_corner_count':len(set(by_face.values())),
            'rms_uv_change':(sum((uv-stored[index]).length_squared for index,uv in changes.items())/len(changes))**.5,
            'maximum_uv_change':max((uv-stored[index]).length for index,uv in changes.items()),
            'new_uv_values':{str(i):list(v) for i,v in changes.items()},'renders':report}
    with open(report_path,'x') as f:json.dump(record,f,separators=(',',':'))
finally:
    for index in changes:projection.uv[index].vector=stored[index]
    body.update_tag(refresh={'DATA'})
    bpy.context.view_layer.update()
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'uv_changed':len(changes)}))
