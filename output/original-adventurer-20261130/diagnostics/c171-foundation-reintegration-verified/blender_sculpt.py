from collections import defaultdict, deque
from hashlib import sha256
from math import exp, isfinite
from pathlib import Path
from struct import pack

from mathutils import Matrix

bundle=json.loads(Path(surface_path).read_text())
source=bundle['ckpt_170']['form']
donor=bundle['ckpt_134']['form']
receipt=json.loads(Path(plan_receipt_path).read_text())
assert receipt['response']['effective_model_id']=='openai/gpt-6.2-sol#high'
assert set(receipt['response']['native_skills_loaded'])=={'character-artist','sculpting','retopology'}
assert receipt['source_sha256']==expected_sha
assert receipt['registered_surface_sha256']==sha256(Path(surface_path).read_bytes()).hexdigest()
assert receipt['registered_donor']=='ckpt_134'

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
            if 2<=rail<=11:
                assert (p[i]-Vector(loc2)).length<7e-7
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
temp_key_name='TMP Tarin integrated C134 face design'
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
orbital_rows={side:[columns[str(col)]['ids'] for col in range(64)] for side,columns in source['orbital_ring_rows'].items()}
fixed_orbits={row[rail] for rows in orbital_rows.values() for row in rows for rail in range(4,13)}
registered={}
for target_id,record in source['face_vertices'].items():
    old_id=record['stable_c134_id']
    if old_id is None or str(old_id) not in donor['face_vertices']:
        continue
    i=int(target_id)
    registered[i]=Vector(donor['face_vertices'][str(old_id)]['world_m'])-p[i]
old_contact=json.loads(Path(seal_path).read_text())['SM_BaseBody']
seal_ids={int(i) for channel in old_contact.values() for i in channel if int(i) not in orbit}
assert len(seal_ids)==15
surface={}
profile_pins=set(seal_ids)
for idx, point in enumerate(p):
    x,y,z=point
    if not (abs(x)<.064 and 1.542<z<1.682 and -.136<y<-.012):
        continue
    ray=Vector((x,-.24,z))
    hit,n,_,_=origin.ray_cast(ray,Vector((0,1,0)),.245)
    if hit is None or n is None:
        continue
    gap=abs(y-hit.y)*1000
    if gap>9:
        continue
    surface[idx]={'front_gap_mm':gap,'front_normal':list(n)}
    mid=1.5823+.00033*exp(-.5*((abs(x)-.0034)/.0034)**2)-.00036*exp(-.5*((abs(x)-.012)/.0044)**2)
    if (abs(x)<.0195 and abs(z-mid)<.0007) or (.016<abs(x)<.0235 and abs(z-1.58205)<.0019):
        profile_pins.add(idx)
# Keep the existing separate scar seated exactly on its present cut geometry.
scar_meshes=[obj for obj in scene.objects if obj.type=='MESH' and obj.name.startswith('SM_Brow_')]
scar_trees=[mesh_eval(obj)[-1] for obj in scar_meshes]
scar_anchors={i for i in surface if p[i].z>1.661 and
              any((hit:=tree.find_nearest(p[i]))[0] is not None and hit[3]<.0018 for tree in scar_trees)}
locked=fixed_orbits|profile_pins|scar_anchors
assert len(registered)>1500, len(registered)
initial_trees={side:mesh_eval(obj)[-1] for side,obj in eyes.items()}
initial_sight=orbital_sight(origin,initial_trees)
initial_contact,_=contact_report(p,False,initial_trees)

def oral_depth(tree):
    output={}
    for name,orientation in (
            ('front',(0,1,0)),('high',(0,.994,.109)),
            ('quarter_left',(-.4,.902,.146)),('quarter_right',(.4,.902,.146)),
            ('low_left',(-.48,.86,-.11)),('low_right',(.48,.86,-.11))):
        d=Vector(orientation).normalized()
        h=d.cross(Vector((0,0,1))).normalized()
        u=h.cross(d).normalized()
        cam=Vector((0,-.076,1.5821))-d*.14
        kept=deep=0
        differences=[]
        for i in range(-173,174):
            for j in range(-30,31):
                q=cam+(h*i+u*j)*.00016
                before=origin.ray_cast(q,d,.24)[3]
                if before is None or before>=.16:
                    continue
                after=tree.ray_cast(q,d,.24)[3]
                kept+=1
                if after is None or after>before+.017:
                    deep+=1
                if after is not None:
                    differences.append(abs(after-before)*1000)
        output[name]={'reference_samples':kept,'new_deep_openings':deep,'maximum_surface_delta_mm':max(differences)}
    return output

def measured_surfaces(tree):
    groups={'mouth_and_chin':list(range(1540,1605,2)),'dorsum_and_cheek':list(range(1606,1667,2))}
    measurements={}
    for region,samples in groups.items():
        data={}
        for x in (0,6,10,16,22,30,38,46,54):
            data[str(x)]={}
            for z in samples:
                hit,n,_,_=tree.ray_cast(Vector((x*.001,-.24,z*.001)),Vector((0,1,0)),.24)
                if hit is not None and n is not None:
                    data[str(x)][str(z)]={'y_mm':round(hit.y*1000,4),'front_normal':[round(c,5) for c in n]}
        measurements[region]=data
    return measurements

details.update({
    'cheek_far_quarter':{'target':[0.,-.047,1.607],'offset':[-.225,-.253,.015],'lens':75.},
    'muzzle_front':{'target':[0.,-.076,1.584],'offset':[0.,-.298,.009],'lens':79.},
    'muzzle_profile':{'target':[0.,-.076,1.584],'offset':[.303,-.009,.011],'lens':79.},
})
def limit_local_folds(moves):
    # Preserve the full author field except across vertices and immediate neighbors of a folding triangle.
    sampled=[(a,b,c,(p[b]-p[a]).cross(p[c]-p[a])) for a,b,c in tri if {a,b,c}&moves.keys()]
    res=dict(moves)
    changed=set()
    passes=[]
    for _ in range(12):
        areas=[]
        for a,b,c,n in sampled:
            if n.length<2e-12:
                continue
            v0,v1,v2=(p[i]+res.get(i,Vector()) for i in (a,b,c))
            now=(v1-v0).cross(v2-v0)
            if now.length<.12*n.length or n.dot(now)<.12*n.length*now.length:
                areas.append((a,b,c))
        if not areas:
            break
        inner={i for f in areas for i in f if i in res}
        outer={j for i in inner for j in adjacency[i] if j in res}-inner
        changed.update(inner|outer)
        passes.append({'triangles':areas,'affected_vertices':len(inner)+len(outer)})
        for i in inner|outer:
            factor=.59 if i in inner else .84
            res[i]=Vector(round(v*factor*1e6)*1e-6 for v in res[i])
    return {i:v for i,v in res.items() if v.length>5e-7},{'fold_limit_passes':passes,'locally_conditioned_vertex_ids':sorted(changed),
        'untouched_authored_control_count':len(moves)-len(changed)}

report=[]
try:
    for tag,scale in [('saved_c171',0.),('registered_paired_face_structure',1.),('registered_paired_face_structure_moderate',.68)]:
        if scale:
            raw,labels=plan_foundation(p,adjacency,registered,surface,orbital_rows,locked,scale)
            assert raw and set(raw)==set(labels), (tag,len(raw),len(labels))
            assert not (set(raw)&locked)
            assert all(0<=i<len(p) and 1.542<p[i].z<1.682 and abs(p[i].x)<.064 and p[i].y<-.012 for i in raw)
        else:
            raw={}
            labels={}
        world_matrices={obj.name:[list(row) for row in original_eyes[side]] for side,obj in eyes.items()}
        moves={i:Vector(round(a*1e6)*1e-6 for a in v) for i,v in raw.items() if Vector(v).length>5e-7}
        assert all(type(i) is int and 0<=i<len(p) for i in moves)
        assert all(v.length<.012002 and all(isfinite(x) for x in v) for v in moves.values())
        assert set(moves).isdisjoint(locked)
        assert all(1.542<p[i].z<1.682 and abs(p[i].x)<.064 and p[i].y<-.012 for i in moves)
        moves,conditioning=limit_local_folds(moves)
        def apply_field():
            for i,value in enumerate(basis.data):
                key.data[i].co=value.co+inv@moves.get(i,Vector())
            for side,obj in eyes.items():
                obj.matrix_world=Matrix(world_matrices[obj.name])
            body.update_tag(refresh={'DATA'})
            bpy.context.view_layer.update()
            return mesh_eval(body)
        moved=apply_field()
        collision_changes=set()
        contact_passes=[]
        for attempt in range(14):
            pairs=sorted(independent_overlaps(moved)-initial)
            if not pairs:
                break
            focus_faces={i for pair in pairs for i in pair}
            held={v for i in focus_faces for v in faces[i] if v in moves}
            margin={j for i in held for j in adjacency[i] if j in moves}-held
            if not held:
                break
            contact_passes.append({'pairs':pairs,
                                  'affected_face_vertex_loci_mm':{idx:[list(p[j]*1000) for j in faces[idx]] for idx in sorted(focus_faces)},
                                  'limited_vertex_count':len(held),'feathered_vertex_count':len(margin)})
            collision_changes.update(held|margin)
            for i in held|margin:
                attenuation=.48 if i in held else .85
                moves[i]=Vector(round(v*attenuation*1e6)*1e-6 for v in moves[i])
            moves={i:v for i,v in moves.items() if v.length>5e-7}
            moved=apply_field()
        globe_trees={side:mesh_eval(obj)[-1] for side,obj in eyes.items()}
        assert moved[3]==faces and skin_hash==current_skin_configuration() and frozen_meshes()==frozen
        assert all(original_optics[s]==(local_mesh_hash(obj),tuple(slot.material.name for slot in obj.material_slots if slot.material))
                   for s,obj in eyes.items())
        assert all([list(row) for row in obj.matrix_world]==world_matrices[obj.name] for obj in eyes.values())
        lips_now=oral_counts(moved[-1])
        anchor_drift=max((moved[0][i]-p[i]).length for i in locked)
        assert anchor_drift<5e-7
        signed,_=contact_report(moved[0],False,globe_trees)
        penetrations=[]
        for i in moves:
            if i not in orbit:
                continue
            side,col,rail,_=orbit[i]
            tree=globe_trees[side]
            hit,normal,_,_=tree.find_nearest(moved[0][i])
            hit0,n0,_,_=tree.find_nearest(p[i])
            a=(moved[0][i]-hit).dot(normal)
            b=(p[i]-hit0).dot(n0)
            if a<min(-.00004,b-.000075):
                penetrations.append([side,col,rail,b*1000,a*1000])
        locked_rails=max((moved[0][i]-p[i]).length*1000 for i in fixed_orbits)
        quality=triangle_integrity(moved[0],moves.keys())
        collisions=sorted(independent_overlaps(moved)-initial)
        sight=orbital_sight(moved[-1],globe_trees)
        measured_transfer=locked_rails<.001
        measured_visibility=all(len(q['components'])<=len(initial_sight[k]['components']) or max(q['components'][1:],default=0)<=3
                                for k,q in sight.items())
        neutral_contact=all(signed[side]['signed_wet_clearance_mm']==initial_contact[side]['signed_wet_clearance_mm'] and
                            signed[side]['signed_interior_clearance_mm']==initial_contact[side]['signed_interior_clearance_mm']
                            for side in eyes)
        depth=oral_depth(moved[-1])
        closed_lips=max(v['area_mm2'] for v in lips_now.values())<=.04 and not any(v['new_deep_openings'] for v in depth.values())
        technical=measured_transfer and measured_visibility and neutral_contact and not penetrations and not quality['collapsed'] and not quality['reversed'] and not collisions and closed_lips
        row={'label':tag,'body_controls':len(moves),'maximum_locked_orbital_change_mm':locked_rails,'sampled_face_profile_mm':measured_surfaces(moved[-1]),'locked_mouth_and_eye_ids':sorted(locked),'maximum_anchor_drift_mm':anchor_drift*1000,
             'original_scar_support_ids':sorted(scar_anchors),
             'registered_vertex_count':len(set(moves)&registered.keys()),
             'maximum_native_move_mm':1000*max((v.length for v in moves.values()),default=0.),
             'vertices_moved_at_least_1mm':sum(v.length>=.001 for v in moves.values()),
             'circumferential_wet_contact':signed,'new_dry_lid_globe_penetrations':penetrations,
             'new_nonadjacent_polygon_overlaps':collisions,'edit_quality':quality,'eye_visibility':sight,
             'absolute_oral_aperture':lips_now,'oral_depth_by_view':depth,'neutral_mouth_closure_preserved':closed_lips,'aperture_samples_unchanged':lips_now==lips,
             'fixed_outer_meshes':len(frozen),'gaze_rotation_scale_and_local_mesh_preserved':True,
             'technical_pass':technical,'eye_world_matrices':world_matrices,
             'native_local_fold_conditioning':conditioning,'contact_correction_steps':contact_passes,'contact_conditioned_vertex_ids':sorted(collision_changes),'vertex_counts_by_region':{label:sum(v==label for v in labels.values()) for label in set(labels.values())},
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
               'baseline_sections_match_saved_checkpoint':True,'matched_older_face_correspondences':len(registered),'evaluated_midface_source_vertices':len(surface),'seam_control_count':len(seal_ids),'protected_skin_digest':skin_hash,
               'source_restored_in_isolated_probe':True,'variants':report},f,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'variants':len(report)}))
