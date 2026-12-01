from hashlib import sha256
from struct import pack

body=scene.objects['SM_BaseBody']
layout=json.load(open(orbital_transfer))['mesh']
old_start=len(layout['retained_source_vertex_ids'])
assert old_start==10689
if len(body.data.vertices)==12353:
    lookup={i:i for i in range(12353)}
else:
    assert len(body.data.vertices)==13102
    new_layout=json.load(open(ear_transfer))['ckpt_134']['form']['mesh']['retained_source_vertex_ids']
    lookup={original:i for i,original in enumerate(new_layout)}
dg=bpy.context.evaluated_depsgraph_get()
active=body.evaluated_get(dg)
geo=active.to_mesh()
try:
    bands={str(i):{'vertex_id':lookup[i],'world_m':list(active.matrix_world@geo.vertices[lookup[i]].co)} for i in range(old_start,old_start+1664)}
finally:
    active.to_mesh_clear()
optics={}
for side in ('L','R'):
    o=scene.objects['SM_Eye_Seated_'+side]
    e=o.evaluated_get(dg)
    g=e.to_mesh()
    try:
        h=sha256()
        for v in g.vertices:h.update(pack('<3f',*v.co))
        for f in g.polygons:h.update(pack('<'+'I'*(len(f.vertices)+1),len(f.vertices),*f.vertices))
        xyz=[e.matrix_world@v.co for v in g.vertices]
        center=[(max(v[a] for v in xyz)+min(v[a] for v in xyz))*.5 for a in range(3)]
        u=sha256()
        for layer in g.uv_layers:
            for v in layer.uv:u.update(pack('<2f',*v.vector))
        optics[side]={'world_matrix':[list(row) for row in e.matrix_world], 'world_center':center,
                      'local_shape_sha256':h.hexdigest(),'uv_sha256':u.hexdigest(), 'vertex_count':len(g.vertices)}
    finally:e.to_mesh_clear()
with open(report_path,'x') as f:
    json.dump({'band_count':len(bands),'bands':bands, 'optics':optics},f,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'band_count':len(bands),'optic_count':len(optics)}))
