from pathlib import Path
from hashlib import sha256
from struct import pack

layout=json.loads(Path(orbital_transfer).read_text())['mesh']
prior_indices=json.loads(Path(ear_transfer).read_text())['ckpt_134']['form']['mesh']['retained_source_vertex_ids']
is_original=checkpoint_id=='ckpt_134'
assert checkpoint_id in {'ckpt_134','ckpt_170'}
expected=(12353,12677) if is_original else (13102,14398)
assert len(p)==len(body.data.vertices)==expected[0] and len(faces)==expected[1], (checkpoint_id,len(p),len(faces))
from_run={i:i for i in range(len(p))} if is_original else {old:new for new,old in enumerate(prior_indices)}
source_index={new:old for old,new in from_run.items()}
start=len(layout['retained_source_vertex_ids'])
aperture_ids={}
for side,sign in (('L',1),('R',-1)):
    rows=[[from_run[start+(832 if sign<0 else 0)+13*j+rail] for rail in range(13)] for j in range(64)]
    aperture_ids[side]=rows

native=body.data
topology=sha256()
polygons=sha256()
for f in faces:
    topology.update(pack('<I',len(f))+pack('<'+'I'*len(f),*f))
for f in native.polygons:
    polygons.update(pack('<II',f.index,f.material_index))
uv_digest={}
for layer in native.uv_layers:
    hashed=sha256()
    for value in layer.uv:
        hashed.update(pack('<ff',*value.vector))
    uv_digest[layer.name]=hashed.hexdigest()
weights=sha256()
for v in native.vertices:
    weights.update(pack('<II',v.index,len(v.groups)))
    for group in v.groups:
        weights.update(pack('<If',group.group,group.weight))
body_basis=sha256(b''.join(pack('<fff',*v.co) for v in native.shape_keys.reference_key.data)).hexdigest()
opaque=dict()
for name in ('SM_Eye_Seated_L','SM_Eye_Seated_R'):
    gaze=scene.objects[name]
    verts,_,_,_,_=mesh_eval(gaze)
    opaque[name]={'local_mesh_sha256':sha256(b''.join(pack('<fff',*v.co) for v in gaze.data.vertices)).hexdigest(),
                  'optical_materials':[slot.material.name for slot in gaze.material_slots if slot.material],
                  'object_vertices':len(gaze.data.vertices),'matrix_world':[list(r) for r in gaze.matrix_world],
                  'bounds_world':{'min':[min(q[k] for q in verts) for k in range(3)],
                                  'max':[max(q[k] for q in verts) for k in range(3)]},
                  'evaluated_geom_hash':bc.evaluated_mesh_fingerprint(gaze)}
cover={side:{str(j):{'ids':row,'world_m':[list(p[k]) for k in row]} for j,row in enumerate(rows)}
       for side,rows in aperture_ids.items()}
skin={}
controls=set(i for rings in aperture_ids.values() for row in rings for i in row)
ray_dir=Vector((0,1,0))
for i,q in enumerate(p):
    if not (1.531<q.z<1.696 and abs(q.x)<.083 and -.13<q.y<.021):
        continue
    hit,n,polygon,_=origin.ray_cast(Vector((q.x,-.24,q.z)),ray_dir,.295)
    gap=None if hit is None else abs(q.y-hit.y)
    if i in controls or gap is not None and gap<.009:
        skin[i]={'stable_c134_id':source_index.get(i),'world_m':list(q),'outer_gap_mm':None if gap is None else gap*1000,
                 'first_normal':list(n) if n is not None else None,'first_face':tri_ids[polygon] if polygon is not None else None}
grids={}
for x in range(-64,65,2):
    for z in range(1540,1693,2):
        pos,n,idx,_=origin.ray_cast(Vector((x*.001,-.24,z*.001)),ray_dir,.265)
        if pos is not None:
            grids[f'{x},{z}']=[pos.y*1000,*n,tri_ids[idx]]
oral={}
for label,offset in (('front',0.),('right',.25),('left',-.25)):
    d=Vector((offset,1.,0.)).normalized()
    gaps=0
    for x in range(-135,136):
        for z in range(158090,158410,5):
            pos=Vector((x*.0001,-.077,z*1e-5))-d*.145
            hit=origin.ray_cast(pos,d,.240)[0]
            gaps+=hit is None or hit.y>-.044
    oral[label]={'samples':gaps,'projected_gap_area_mm2':gaps*.005}
whole={ob.name:bc.evaluated_mesh_fingerprint(ob) for ob in scene.objects if ob.type=='MESH' and ob.name!='SM_BaseBody'
       and any(c.name=='COL_Export' for c in ob.users_collection)}
with open(report_path,'x') as f:
    json.dump({'vertices':len(p),'faces':len(faces),'basis_sha256':body_basis,'topology_sha256':topology.hexdigest(),
               'material_indices_sha256':polygons.hexdigest(),'uv_sha256_by_name':uv_digest,'weights_sha256':weights.hexdigest(),
               'source_shape_keys':[k.name for k in native.shape_keys.key_blocks],
               'eye_shape':opaque,'face_vertices':skin,'orbital_ring_rows':cover,'external_face_grid_2mm':grids,
               'oral_aperture':oral,'secondary_mesh_fingerprints':whole},f,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'captured_face_vertices':len(skin)}))
