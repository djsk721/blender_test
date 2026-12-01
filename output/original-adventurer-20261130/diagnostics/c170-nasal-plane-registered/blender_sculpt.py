from collections import defaultdict, deque
from hashlib import sha256
from math import isfinite
from pathlib import Path
from struct import pack

from mathutils import Matrix

bundle=json.loads(Path(surface_path).read_text())
source=bundle['ckpt_170']['form']
donor=bundle['ckpt_134']['form']
receipt=json.loads(Path(plan_receipt_path).read_text())
assert receipt['response']['effective_model_id']=='openai/gpt-6.2-sol#high'
assert set(receipt['response']['native_skills_loaded'])=={'character-artist','sculpting','retopology'}
assert receipt['numeric_capture_sha256']==sha256(Path(surface_path).read_bytes()).hexdigest()
assert bundle['ckpt_170']['sha256']==expected_sha

adjacency=defaultdict(set)
for face in faces:
    for one,two in zip(face,(*face[1:],face[0])):
        adjacency[one].add(two)
        adjacency[two].add(one)
face_sets=[set(f) for f in faces]
orbit={}
core={}
for side,columns in source['orbital_ring_rows'].items():
    other=donor['orbital_ring_rows'][side]
    for col,row in columns.items():
        target=other[col]
        for rail,(i,loc,loc2) in enumerate(zip(row['ids'],row['world_m'],target['world_m'],strict=True)):
            assert (p[i]-Vector(loc)).length<5e-7
            orbit[i]=(side,int(col),rail,Vector(loc2))
            if 2<=rail<=11:
                core[i]=Vector(loc2)

def local_mesh_hash(obj):
    return sha256(b''.join(pack('<fff',*v.co) for v in obj.data.vertices)).hexdigest()

def current_skin_configuration(include_shape_keys=True):
    digest=sha256()
    native=body.data
    for v in native.vertices:
        digest.update(pack('<Ifff',v.index,*v.co))
        for group in v.groups:
            digest.update(pack('<If',group.group,group.weight))
    for face in native.polygons:
        digest.update(pack('<II',face.index,face.material_index))
        digest.update(pack('<'+'I'*len(face.vertices),*face.vertices))
    for layer in native.uv_layers:
        digest.update(layer.name.encode())
        for record in layer.uv:
            digest.update(pack('<ff',*record.vector))
    for mat in native.materials:
        digest.update(mat.name.encode())
    if include_shape_keys:
        for old in native.shape_keys.key_blocks:
            if old.name==temp_key_name:
                continue
            digest.update(old.name.encode()+old.relative_key.name.encode())
            digest.update(pack('<f?',old.value,old.mute))
            for point in old.data:
                digest.update(pack('<fff',*point.co))
    return digest.hexdigest()

def contact_report(shape,candidate_mode,globes):
    stats={}
    penetrations=[]
    for side, sign in (('L',1),('R',-1)):
        eye=globes[side]
        wet=[]
        interior=[]
        edge_dist_errors=[]
        dry=defaultdict(list)
        for idx,(s,col,rail,wanted) in orbit.items():
            if s!=side:
                continue
            q=shape[idx]
            hit,normal,_,_=eye.find_nearest(q)
            signed=(q-hit).dot(normal)
            wanted_hit,wanted_normal,_,_=eye.find_nearest(wanted)
            expected=(wanted-wanted_hit).dot(wanted_normal)
            if rail==7:
                wet.append((q,signed))
                edge_dist_errors.append(abs(signed-expected))
            elif rail==8:
                interior.append(signed)
            elif 1<=rail<=6:
                dry[rail].append(signed)
                if candidate_mode and signed<min(-.00004,expected-.000075):
                    penetrations.append([side,col,rail,expected*1000,signed*1000])
        assert len(wet)==len(interior)==64
        stats[side]={'signed_wet_clearance_mm':[min(v for _,v in wet)*1000,max(v for _,v in wet)*1000],
                     'signed_interior_clearance_mm':[min(interior)*1000,max(interior)*1000],
                     'wet_seat_max_diff_from_donor_surface_mm':max(edge_dist_errors)*1000,
                     'wet_extents_mm':{'width':(max(v.x for v,_ in wet)-min(v.x for v,_ in wet))*1000,
                                       'height':(max(v.z for v,_ in wet)-min(v.z for v,_ in wet))*1000},
                     'signed_dry_minima_mm_by_rail':{rail:min(v)*1000 for rail,v in dry.items()}}
    return stats,penetrations

def independent_overlaps(sample):
    _,_,owners,_,tree=sample
    return {tuple(sorted((owners[a],owners[b]))) for a,b in tree.overlap(tree)
            if owners[a]!=owners[b] and face_sets[owners[a]].isdisjoint(face_sets[owners[b]])}

def triangle_integrity(shape,moved):
    operations=[]
    for i,j,k in tri:
        if not ({i,j,k}&moved):
            continue
        old=(p[j]-p[i]).cross(p[k]-p[i])
        new=(shape[j]-shape[i]).cross(shape[k]-shape[i])
        if old.length<2e-12:
            continue
        operations.append((new.length/old.length,old.normalized().dot(new.normalized()),(i,j,k)))
    return {'sample_count':len(operations),'minimum_area_ratio':min((v[0] for v in operations),default=1.),
            'collapsed':[v[2] for v in operations if v[0]<.005],
            'reversed':[v[2] for v in operations if v[1]<=0.]}

def oral_counts(tree):
    counts={}
    for name,angle in (('front',0.),('right',.25),('left',-.25)):
        d=Vector((angle,1.,0.)).normalized()
        gaps=[]
        for x in range(-135,136):
            for z in range(158090,158410,5):
                pos=Vector((x*.0001,-.077,z*1e-5))-d*.145
                hit=tree.ray_cast(pos,d,.24)[0]
                if hit is None or hit.y>-.044:
                    gaps.append((x,z))
        counts[name]={'gap_samples':len(gaps),'area_mm2':len(gaps)*.005,
                      'sample_signature':sha256(repr(gaps).encode()).hexdigest()}
    return counts

def orbital_sight(tree,globe_trees):
    evidence={}
    for side,sign in (('L',1),('R',-1)):
        eye=globe_trees[side]
        target=Vector((sign*.032,-.055,1.655))
        viewsets=[('front',focus['face_front']),('quarter',focus['face_three_quarter']),
                  ('other_quarter',focus['face_three_quarter'])]
        for label,spec in viewsets:
            offset=Vector(spec['offset'])
            if label=='other_quarter':
                offset.x=-offset.x
            cam=Vector(spec['target'])+offset
            direct=(target-cam).normalized()
            horizontal=direct.cross(Vector((0,0,1))).normalized()
            vertical=horizontal.cross(direct).normalized()
            visible=set()
            for x in range(-57,58):
                for z in range(-35,36):
                    d=(target-cam+(horizontal*x+vertical*z)*.00035).normalized()
                    globe_depth=eye.ray_cast(cam,d,1.4)[3]
                    if globe_depth is None:
                        continue
                    skin_depth=tree.ray_cast(cam,d,1.4)[3]
                    if skin_depth is None or globe_depth+.00002<skin_depth:
                        visible.add((x,z))
            components=[]
            remaining=set(visible)
            while remaining:
                seed=remaining.pop()
                todo=deque([seed])
                size=1
                while todo:
                    x,z=todo.popleft()
                    for pt in ((x+1,z),(x-1,z),(x,z+1),(x,z-1)):
                        if pt in remaining:
                            remaining.remove(pt)
                            todo.append(pt)
                            size+=1
                components.append(size)
            evidence[f'{side}/{label}']={'visible_samples':len(visible),'components':sorted(components,reverse=True)}
    return evidence

def eye_state_objects():
    return {side:scene.objects['SM_Eye_Seated_'+side] for side in ('L','R')}

def frozen_meshes():
    return {obj.name:bc.evaluated_mesh_fingerprint(obj) for obj in scene.objects
            if obj.type=='MESH' and obj.name not in eye_names and obj!=body
            and any(c.name=='COL_Export' for c in obj.users_collection)}

eyes=eye_state_objects()
eye_names={obj.name for obj in eyes.values()}
original_eyes={side:obj.matrix_world.copy() for side,obj in eyes.items()}
original_optics={side:(local_mesh_hash(obj),tuple(slot.material.name for slot in obj.material_slots if slot.material))
                 for side,obj in eyes.items()}
for side,obj in eyes.items():
    assert all(a[:3]==b[:3] for a,b in zip(source['eye_shape'][obj.name]['matrix_world'],donor['eye_shape'][obj.name]['matrix_world']))
    assert original_optics[side][0]==source['eye_shape'][obj.name]['local_mesh_sha256']==donor['eye_shape'][obj.name]['local_mesh_sha256']
temp_key_name='TMP Tarin connected nasal form'
skin_hash=current_skin_configuration()
frozen=frozen_meshes()
initial=independent_overlaps((p,tri,tri_ids,faces,origin))
lips=oral_counts(origin)
focus=bc.face_focus_boxes(scene)
frame={'min':[-.537,-.2685,0.],'max':[.537,.2685,1.79],'center':[0.,0.,.895],'size':[1.074,.537,1.79]}
details={'eyes_three_quarter':{'target':[0,-.054,1.655], 'offset':[.145,-.265,.012], 'lens':78.},
         'eyes_far_quarter':{'target':[0.,-.053,1.655],'offset':[-.178,-.231,.008],'lens':78.},
         'nose_profile':{'target':[0.,-.084,1.640],'offset':[.312,-.012,.007],'lens':83.},
         'muzzle_three_quarter':{'target':[0.,-.076,1.584],'offset':[.142,-.279,.012],'lens':79.}}
key=body.shape_key_add(name=temp_key_name,from_mix=False)
basis=body.data.shape_keys.reference_key
key.relative_key=basis
key.value=1.
inv=body.matrix_world.to_3x3().inverted()
def nasal_sections(tree):
    result={}
    for x in (0,6,10,14,18,22):
        measurements={}
        for z4 in range(6432,6670,2):
            q=Vector((x*.001,-.235,z4*.00025))
            hit,normal,face,_=tree.ray_cast(q,Vector((0,1,0)),.27)
            if hit is not None:
                measurements[str(z4*.25)]={'world_y_mm':hit.y*1000,'normal':list(normal),'triangle':face}
        result[str(x)]=measurements
    return result

report=[]
try:
    for tag,scale in [('saved_c170',0.),('authored_nasal_planes',1.),('authored_nasal_planes_moderate',.65)]:
        if scale:
            raw,labels=plan_nose(p,adjacency,source['face_vertices'],scale)
            assert set(raw)==set(labels) and len(raw)>15
        else:
            raw={}
            labels={}
        world_matrices={obj.name:[list(row) for row in original_eyes[side]] for side,obj in eyes.items()}
        moves={i:Vector(round(a*1e6)*1e-6 for a in v) for i,v in raw.items() if Vector(v).length>5e-7}
        assert all(type(i) is int and 0<=i<len(p) for i in moves)
        assert all(v.length<.008001 and all(isfinite(x) for x in v) for v in moves.values())
        assert all(1.608<=p[i].z<=1.667 and abs(p[i].x)<=.02201 and p[i].y<-.039 for i in moves)
        protected_lip_ids={i for i,v in enumerate(p) if v.z<1.608}
        touched_eye_ids=sorted(set(moves)&set(core))
        assert not (protected_lip_ids&set(moves))
        for i,value in enumerate(basis.data):
            key.data[i].co=value.co+inv@moves.get(i,Vector())
        for side,obj in eyes.items():
            obj.matrix_world=Matrix(world_matrices[obj.name])
        body.update_tag(refresh={'DATA'})
        bpy.context.view_layer.update()
        moved=mesh_eval(body)
        globe_trees={side:mesh_eval(obj)[-1] for side,obj in eyes.items()}
        assert moved[3]==faces and skin_hash==current_skin_configuration() and frozen_meshes()==frozen
        assert all(original_optics[s]==(local_mesh_hash(obj),tuple(slot.material.name for slot in obj.material_slots if slot.material))
                   for s,obj in eyes.items())
        assert all([list(row) for row in obj.matrix_world]==world_matrices[obj.name] for obj in eyes.values())
        lips_now=oral_counts(moved[-1])
        assert max((moved[0][i]-p[i]).length for i in protected_lip_ids)<5e-7
        signed,_=contact_report(moved[0],False,globe_trees)
        original_signed,_=contact_report(p,False,globe_trees)
        penetrations=[]
        for i in touched_eye_ids:
            side,col,rail,_=orbit[i]
            eye=globe_trees[side]
            hit,n,_,_=eye.find_nearest(moved[0][i])
            hit0,n0,_,_=eye.find_nearest(p[i])
            new=(moved[0][i]-hit).dot(n)
            old=(p[i]-hit0).dot(n0)
            if new<min(-.00004,old-.000075):
                penetrations.append((side,col,rail,new*1000))
        core_max=max((moved[0][i]-p[i]).length for i in core)*1000
        quality=triangle_integrity(moved[0],moves.keys())
        collisions=sorted(independent_overlaps(moved)-initial)
        sight=orbital_sight(moved[-1],globe_trees)
        measured_transfer=not scale or core_max<.002
        neutral_contact=signed==original_signed
        technical=measured_transfer and neutral_contact and not penetrations and not quality['collapsed'] and not quality['reversed'] and not collisions and lips_now==lips
        row={'label':tag,'body_controls':len(moves),'maximum_protected_orbital_change_mm':core_max,'orbit_controls_touched':touched_eye_ids,'nasal_sections':nasal_sections(moved[-1]),
             'circumferential_wet_contact':signed,'new_dry_lid_globe_penetrations':penetrations,
             'new_nonadjacent_polygon_overlaps':collisions,'edit_quality':quality,'eye_visibility':sight,
             'absolute_oral_aperture':lips_now,'mouth_and_lip_surface_kept':lips_now==lips,
             'fixed_outer_meshes':len(frozen),'gaze_rotation_scale_and_local_mesh_preserved':True,
             'technical_pass':technical,'eye_world_matrices':world_matrices,
             'vertex_counts_by_region':{label:sum(v==label for v in labels.values()) for label in set(labels.values())},
             'offsets_world_um':{idx:[round(x*1e6) for x in v] for idx,v in moves.items()}}
        if technical:
            row['fixed_renders']=[]
            for mode in ('clay','lookdev'):
                row['fixed_renders']+=bt.render_standard_views(scene,diagnostic_render_dir,tag if mode=='clay' else tag+'_color',
                    views=list(focus),res=(480,600),samples=8,focus_boxes=focus,use_gpu=True,
                    mode=mode,verify_framing=True,comparison_bounds=frame)['renders']
            row['detail_renders']=bt.render_standard_views(scene,diagnostic_render_dir,tag+'_detail',views=list(details),
                    res=(672,624),samples=12,focus_boxes=details,use_gpu=True,mode='clay',
                    verify_framing=True,comparison_bounds=frame)['renders']
        report.append(row)
finally:
    for side,obj in eyes.items():
        obj.matrix_world=original_eyes[side]
    body.shape_key_remove(key)
    bpy.context.view_layer.update()
assert frozen_meshes()==frozen and skin_hash==current_skin_configuration()
with open(report_path,'x') as f:
    json.dump({'face_source':expected_sha,'model_author_session':receipt['response']['session_id'],
               'geometry_is_derived_from_own_editable_original':True,'protected_skin_digest':skin_hash,
               'source_restored_in_isolated_probe':True,'variants':report},f,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'variants':len(report)}))
