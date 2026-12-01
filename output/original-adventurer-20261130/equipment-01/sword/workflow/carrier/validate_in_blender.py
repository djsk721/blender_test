from mathutils import Vector
from mathutils.bvhtree import BVHTree

carrier=bpy.data.collections['COL_Tarin_SwordCarrier']
sword=bpy.data.collections['COL_Tarin_HookedSword']
roots=[obj for obj in carrier.all_objects if obj.type=='EMPTY' and obj.parent is None]
assert len(roots)==1 and roots[0].name=='EMPTY_Tarin_SwordCarrier'
asset_meshes={o.name:o for o in carrier.all_objects if o.type=='MESH'}
assert len(asset_meshes)>=8
assert all(o.parent==roots[0] for o in asset_meshes.values())
assert all(o.name in carrier.all_objects for o in asset_meshes.values())

def geometry(o):
    e=o.evaluated_get(bpy.context.evaluated_depsgraph_get())
    m=e.to_mesh()
    try:
        m.calc_loop_triangles()
        points=[e.matrix_world@v.co for v in m.vertices]
        faces=[tuple(t.vertices) for t in m.loop_triangles]
        tree=BVHTree.FromPolygons(points,faces,all_triangles=True)
        return points,faces,tree,list(e.matrix_world.translation)
    finally:e.to_mesh_clear()
stock=[scene.objects[n] for n in measured_obstacles]
approved=[o for o in sword.all_objects if o.type=='MESH']
trees={o.name:geometry(o) for o in [*stock,*approved,*asset_meshes.values()]}

topology={}
for name,o in asset_meshes.items():
    m=o.data
    bm=bmesh.new()
    try:
        bm.from_mesh(m)
        d={'verts':len(bm.verts),'faces':len(bm.faces),'boundary_edges':sum(e.is_boundary for e in bm.edges),
           'non_manifold_edges':sum(not e.is_manifold for e in bm.edges),
           'zero_area_faces':sum(f.calc_area()<1e-12 for f in bm.faces),'volume_m3':bm.calc_volume(signed=True)}
    finally:bm.free()
    d['materials']=[v.name if v else None for v in m.materials]
    uv=m.uv_layers.active
    d['active_uv']=uv.name if uv is not None else None
    d['degenerate_native_uv_triangles']=0
    if uv:
        m.calc_loop_triangles()
        for tri in m.loop_triangles:
            v,u,w=[uv.uv[i].vector for i in tri.loops]
            a=u-v;b=w-v
            d['degenerate_native_uv_triangles']+=abs(a.x*b.y-a.y*b.x)<1e-10
    topology[name]=d

def paired(name,other):
    a=trees[name];b=trees[other]
    crossed=a[2].overlap(b[2])
    d=[]
    for p,t in ((a[0],b[2]),(b[0],a[2])):
        for q in p:
            value=t.find_nearest(q,.32)[3]
            if value is not None:d.append(value)
    return {'overlap_triangle_pairs':len(crossed),'minimum_bidirectional_vertex_distance_mm':min(d)*1000 if d else None}

reports={}
for name in asset_meshes:
    reports[name]={'outfit_overlap':{o.name:len(trees[name][2].overlap(trees[o.name][2])) for o in stock},
                   'sword_overlap':{o.name:len(trees[name][2].overlap(trees[o.name][2])) for o in approved}}
assembly_links={}
errors=[]
for name,d in topology.items():
    if any(d[k] for k in ('boundary_edges','non_manifold_edges','zero_area_faces','degenerate_native_uv_triangles')) or d['volume_m3']<=0:
        errors.append(name+' geometry or UV')
    if not d['active_uv'] or not d['materials']:errors.append(name+' missing UV or material')
for name,row in reports.items():
    for o,n in row['outfit_overlap'].items():
        if n and not (o=='SM_Belt_CrossbodyHarness' and ('Foot' in name or 'Rivet' in name or 'Stud' in name)):
            errors.append(name+' intersects '+o+' ('+str(n)+')')
    for o,n in row['sword_overlap'].items():
        if n:errors.append(name+' intersects approved '+o+' ('+str(n)+')')
for side in ('Upper','Lower'):
    parts={}
    for k in ('Cuff','Web','Foot'):
        names=[name for name in asset_meshes if name.endswith('_'+side+'_'+k)]
        assert len(names)==1,(side,k,names)
        parts[k]=names[0]
    pairs={a+'_'+b:paired(parts[a],parts[b]) for a,b in (('Cuff','Web'),('Web','Foot'))}
    pairs['Foot_Harness']=paired(parts['Foot'],'SM_Belt_CrossbodyHarness')
    for k,row in pairs.items():
        if not row['overlap_triangle_pairs'] and (row['minimum_bidirectional_vertex_distance_mm'] is None or row['minimum_bidirectional_vertex_distance_mm']>.8):
            errors.append(side+' '+k+' gap')
    blade=paired(parts['Cuff'],blade_name)
    if not 0.1<=blade['minimum_bidirectional_vertex_distance_mm']<=4.5:
        errors.append(side+' cuff band opening differs from its blade fit')
    hardware=[n for n in asset_meshes if '_'+side+'_' in n and any(k in n for k in ('Stud','Rivet','Stitch'))]
    if not hardware:errors.append(side+' missing actual fastening detail')
    for h in hardware:
        joint=[paired(h,parts[k]) for k in ('Cuff','Web','Foot')]
        if not any(item['overlap_triangle_pairs']>0 or (item['minimum_bidirectional_vertex_distance_mm'] is not None and item['minimum_bidirectional_vertex_distance_mm']<=.6) for item in joint):
            errors.append(h+' separated from leather')
    assembly_links[side]={'parts':parts,'required_contacts':pairs,'actual_cuff_to_blade':blade,'attached_hardware':hardware}

frame={'min':[-.537,-.2685,0],'max':[.537,.2685,1.79],'center':[0,0,.895],'size':[1.074,.537,1.79]}
focus={'carrier_rear_close':{'target':(0,.146,1.206),'offset':(0,.58,.015),'lens':58},
       'carrier_threequarter_close':{'target':(0,.146,1.206),'offset':(.34,.52,.065),'lens':56},
       'carrier_left_close':{'target':(0,.146,1.206),'offset':(-.32,.53,.052),'lens':56}}
views=bt.render_standard_views(scene,render_dir,'carrier',views=['rear','side',*focus],
    res=(600,760),samples=12,use_gpu=True,mode='lookdev',focus_boxes=focus,verify_framing=True,comparison_bounds=frame)['renders']
bpy.ops.wm.save_as_mainfile(filepath=assembly_blend,copy=True,relative_remap=False)
if not errors:
    bpy.data.libraries.write(carrier_blend,{carrier},fake_user=True,compress=True)
report={'status':'PASS' if not errors else 'REVISE','issues':errors,'carrier_native_meshes':topology,'contacts':assembly_links,
        'unintended_contact_checks':reports,'tested_existing_outfit_meshes':list(measured_obstacles),
        'tested_sword_meshes':sorted(o.name for o in approved),'render_views':views,'animation_clearance':'PENDING_RIG_AND_CLIPS'}
with open(report_path,'x') as f:json.dump(report,f,indent=2)
print('__ORCH_JSON__:'+json.dumps({'technical_gate':report['status'],'mesh_count':len(asset_meshes),'errors':errors}))
