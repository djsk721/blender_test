from collections import Counter
from hashlib import sha256
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from struct import pack

def native_record(obj):
    eo=obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    m=eo.to_mesh()
    try:
        m.calc_loop_triangles()
        p=[eo.matrix_world@v.co for v in m.vertices]
        tris=[tuple(t.vertices) for t in m.loop_triangles]
        ids=[t.polygon_index for t in m.loop_triangles]
        faces=[tuple(f.vertices) for f in m.polygons]
        sets=[set(q) for q in faces]
        tree=BVHTree.FromPolygons(p,tris,all_triangles=True)
        collisions={tuple(sorted((ids[i],ids[j]))) for i,j in tree.overlap(tree)
            if ids[i]!=ids[j] and sets[ids[i]].isdisjoint(sets[ids[j]])}
        outline=sha256()
        for v in p:
            outline.update(pack('<fff',*v))
        return p,tris,faces,tree,{'vertices':len(p),'polygons':len(faces),'triangles':len(tris),
                'self_collision_polygons':sorted(collisions),'native_uv_layers':list(obj.data.uv_layers.keys()),
                'native_shape_keys':[x.name for x in obj.data.shape_keys.key_blocks] if obj.data.shape_keys else [],
                'evaluated_world_positions_sha256':outline.hexdigest()}
    finally:
        eo.to_mesh_clear()

objects={o.name:o for o in scene.objects if o.name in ('SM_BaseBody','SM_Ear_ConchaHelix_L','SM_Ear_ConchaHelix_R')}
meshes={name:native_record(o) for name,o in objects.items()}
body=meshes['SM_BaseBody']
protected={o.name:bc.evaluated_mesh_fingerprint(o) for o in scene.objects if o.type=='MESH' and o.name not in objects}
assert len(protected)==40
data={'native_meshes':{name:r[-1] for name,r in meshes.items()},'protected_mesh_hashes':protected,
      'head_ear_contact_triangles':{n:len(body[3].overlap(r[3])) for n,r in meshes.items() if n!='SM_BaseBody'}}
if inspect_source:
    data.update(body_world=body[0],body_triangles=body[1])
else:
    ref=json.load(open(snapshot_path))
    assert ref['protected_mesh_hashes']==protected
    original=BVHTree.FromPolygons([Vector(x) for x in ref['body_world']],ref['body_triangles'],all_triangles=True)
    result={}
    for i,m in enumerate(((0,1,0),(0,.994,.109),(-.4,.902,.146),(.4,.902,.146),(-.48,.86,-.11),(.48,.86,-.11))):
        d=Vector(m).normalized()
        h=d.cross(Vector((0,0,1))).normalized();u=h.cross(d).normalized()
        cam=Vector((0,-.076,1.5821))-d*.14
        count=miss=0;error=0.
        for x in range(-173,174):
            for y in range(-30,31):
                q=cam+(h*x+u*y)*.00016
                before=original.ray_cast(q,d,.24)[3]
                if before is None or before>.16:continue
                got=body[3].ray_cast(q,d,.24)[3]
                count+=1
                miss+=got is None or got>before+.017
                if got is not None:error=max(error,abs(got-before))
        result[str(i)]={'rays':count,'new_mouth_openings':miss,'maximum_depth_change_mm':error*1000}
    data['mouth_verification']=result
    data['actual_object_geometry_changed']={n:{'vertices':[ref['native_meshes'][n]['vertices'],r[-1]['vertices']],
        'polygons':[ref['native_meshes'][n]['polygons'],r[-1]['polygons']],
        'prior_uvs_preserved':r[-1]['native_uv_layers']==ref['native_meshes'][n]['native_uv_layers'],
        'prior_shape_keys_preserved':set(ref['native_meshes'][n]['native_shape_keys'])<=set(r[-1]['native_shape_keys']),
        'extra_shape_keys':sorted(set(r[-1]['native_shape_keys'])-set(ref['native_meshes'][n]['native_shape_keys']))}
        for n,r in meshes.items()}
    body_entry=data['native_meshes']['SM_BaseBody']
    expected=body_entry['vertices']==13102 and body_entry['polygons']==14398
    data['required_exact_editable_transfer']='PASS' if expected else 'FAIL'
    assert not expected, 'This report is for the independently detected alternate construction from OpenCode.'
with open(report_path,'x') as f:json.dump(data,f,separators=(',',':'),default=list)
print('__ORCH_JSON__:'+json.dumps({'vertices':len(body[0]),'source_only':inspect_source}))
