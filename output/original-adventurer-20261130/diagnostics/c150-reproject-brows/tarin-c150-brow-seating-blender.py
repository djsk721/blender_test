from statistics import median

results={}
for ob in sorted(scene.objects,key=lambda x:x.name):
    if ob.type!='MESH' or not ob.name.startswith('SM_Brow'):continue
    coords,ts,ids,ps,tree=mesh_eval(ob)
    ray_clearance={}
    for k,v in enumerate(coords):
        h=origin.ray_cast(Vector((v.x,-.23,v.z)),Vector((0,1,0)),.35)[0]
        if h is not None:ray_clearance[k]=round((h.y-v.y)*1000,4)
    order=sorted(ray_clearance.values())
    mats=[m.name for m in ob.data.materials if m]
    results[ob.name]={'verts':len(coords),'faces':len(ps),'raw_geometry':[list(q*1000) for q in coords],
                      'faces_native_indices':ps,'materials':mats,'shape_keys':[k.name for k in ob.data.shape_keys.key_blocks] if ob.data.shape_keys else [],
                      'positive_front_clearance_mm':ray_clearance,'below_surface_vertex_count':sum(x<0 for x in order),
                      'clearance_range_mm':[min(order),max(order)] if order else [],
                      'median_clearance_mm':median(order) if order else None}
with open(report_path,'x') as f:json.dump(results,f,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'brow_meshes':len(results)}))
