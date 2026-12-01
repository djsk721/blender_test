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
assert receipt['fan_analysis_sha256'] == sha256(Path(fan_study_path).read_bytes()).hexdigest()
assert receipt['support_fit_analysis_sha256'] == sha256(Path(fit_study_path).read_bytes()).hexdigest()
fan_measurements = json.loads(Path(fan_study_path).read_text())['ckpt_173']['form']['stitch_fans']
fit_variants = json.loads(Path(fit_study_path).read_text())['ckpt_173']['form']['variants']
measured=json.loads(Path(attribution_path).read_text())['ckpt_173']
assert measured['sha256']==expected_sha
sets=measured['form']['records']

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
            if 4<=rail<=11:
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
temp_key_name='TMP Tarin tangent stitch repair'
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
zones={}
mark_faces={}
available_radii={'near_brow_step':.0075,'near_outer_cheek_mark':.007,'outer_orbit_mark':.0074,'nasal_cheek_mark':.0078}
scar_centers=[]
for found in sets.values():
    for ident,record in found.items():
        q=Vector(record['center_sample']['body_hit_mm'])*.001
        if ident not in available_radii:
            scar_centers.append(q)
            continue
        assert record['first_visible_objects']=={'SM_BaseBody':361}
        center_face=record['center_sample']['body_polygon']
        assert center_face<len(faces)
        mark_faces[ident]=set(map(int,record['supported_body_polygon_faces']))
        zones[ident]={'center':q,'normal':Vector(record['center_sample']['surface_normal']),
                      'seed_vertices':set(faces[center_face]),'radius':available_radii[ident]}
locked.update(i for i in surface if any((q-p[i]).length<.004 for q in scar_centers))

def polygon_unit_normals(points):
    result=[]
    for f in faces:
        n=Vector()
        for a,b in zip(f[1:],f[2:]):
            n+=(points[a]-points[f[0]]).cross(points[b]-points[f[0]])
        result.append(n.normalized() if n.length else n)
    return result

edge_owners=defaultdict(list)
for idx,polygon in enumerate(faces):
    for a,b in zip(polygon,(*polygon[1:],polygon[0])):
        edge_owners[tuple(sorted((a,b)))].append(idx)

def angular_evidence(points):
    normals=polygon_unit_normals(points)
    results={}
    for label,owned in mark_faces.items():
        rows=[]
        for vertices,owners in edge_owners.items():
            if len(owners)!=2 or not (set(owners)&owned):
                continue
            a,b=owners
            degrees=math.degrees(normals[a].angle(normals[b],0.))
            rows.append({'angle_degrees':degrees,'polygons':owners,'vertices':vertices})
        rows.sort(key=lambda r:r['angle_degrees'],reverse=True)
        results[label]={'maximum_connected_edge_angle_degrees':rows[0]['angle_degrees'],
                        'over_65_degrees':sum(row['angle_degrees']>65 for row in rows),
                        'worst_edges':rows[:6]}
    return results

brow_fit = next(row for row in fit_variants if row['label'] == 'orbital_junction_surface_fit_moderate')
assert brow_fit['technical_pass']
brow_zone = zones['near_brow_step']
brow_field = {
    int(i): Vector(v) * 1e-6 for i, v in brow_fit['offsets_world_um'].items()
    if (p[int(i)] - brow_zone['center']).length < brow_zone['radius']
}
assert brow_field and not set(brow_field) & locked

fan_data = {}
original_folds = set()
for label, fan in fan_measurements.items():
    if label == 'near_brow_step':
        continue
    fid = fan['central_face']
    assert tuple(fan['central_vertices']) == faces[fid]
    fan_data[label] = {
        'central_face': fid,
        'central_vertices': faces[fid],
        'local_face_ids': [int(key) for key in fan['local_faces']],
        'neighbor_normal': Vector(fan['neighbor_area_weighted_normal']).normalized(),
        'local_vertex_ids': [int(index) for index in fan['vertices']],
    }
    assert len(faces[fid]) == 3
    assert all(e['triangle_and_neighbor_same_side'] for e in fan['shared_edges'])
    if fan['normal_departure_degrees'] > 90.:
        original_folds.add(fid)
permitted_flip_vertices = {frozenset(faces[fid]) for fid in original_folds}
allowed_vertices = set().union(*(row['local_vertex_ids'] for row in fan_data.values()), brow_field)

def evaluated_fans(points):
    normals = polygon_unit_normals(points)
    findings = {}
    for label, data in fan_data.items():
        face_id = data['central_face']
        reference = data['neighbor_normal']
        polygon = faces[face_id]
        positions = [points[i] for i in polygon]
        area = (positions[1] - positions[0]).cross(positions[2] - positions[0]) * .5
        signed_area = area.dot(reference) * 1e6
        local_normal_departure = math.degrees(normals[face_id].angle(reference, 0.))
        edges = []
        for measurement in fan_measurements[label]['shared_edges']:
            a, b = measurement['edge']
            other = measurement['neighbor']
            apex = measurement['apex']
            rim = [v for v in faces[other] if v not in (a, b)]
            edge = points[b] - points[a]
            mid = (points[a] + points[b]) * .5
            right = edge.normalized().cross(reference).normalized()
            signed_apex = (points[apex] - mid).dot(right) * 1000.
            signed_next = sum((points[j] - mid).dot(right) for j in rim) / len(rim) * 1000.
            edges.append({
                'edge': [a, b], 'neighbor': other, 'apex_mm': signed_apex, 'neighbor_mm': signed_next,
                'opposite_tangent_sides': signed_apex * signed_next < 0.,
                'normal_angle_degrees': math.degrees(normals[face_id].angle(normals[other], 0.)),
            })
        max_angle = max(edge['normal_angle_degrees'] for edge in edges)
        findings[label] = {
            'face': face_id, 'signed_area_mm2': signed_area,
            'normal_departure_degrees': local_normal_departure, 'maximum_edge_angle_degrees': max_angle,
            'shared_edges': edges,
            'unfolded': signed_area > .10 and local_normal_departure < 65. and max_angle < 85.
                and all(e['opposite_tangent_sides'] and abs(e['apex_mm']) >= .05 for e in edges),
        }
    return findings

baseline_fans = evaluated_fans(p)
assert all(item['signed_area_mm2'] < 0 and not item['unfolded'] for item in baseline_fans.values())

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

report = []
try:
    for tag, strength, with_brow in (
        ('saved_c173', 0., False),
        ('unfold_stitch_fans', 1., False),
        ('unfold_stitch_fans_with_brow', 1., True),
        ('unfold_stitch_fans_lower_strength', .80, False),
    ):
        if strength:
            proposed, diagnostics = plan_stitch_fan(dict(enumerate(p)), dict(enumerate(faces)), fan_data, locked, strength)
            assert isinstance(diagnostics, dict)
        else:
            proposed, diagnostics = {}, {}
        assert not set(proposed) & locked
        assert set(proposed) <= allowed_vertices
        if with_brow:
            assert set(proposed).isdisjoint(brow_field)
            proposed = {**proposed, **brow_field}
        moves = {i: Vector(round(d * 1e6) * 1e-6 for d in v) for i, v in proposed.items() if Vector(v).length > 5e-7}
        assert all(type(i) is int and 0 <= i < len(p) for i in moves)
        assert all(v.length < .002402 and all(isfinite(value) for value in v) for v in moves.values())
        assert not set(moves) & locked
        assert all(1.60 < p[i].z < 1.699 and abs(p[i].x) < .071 and p[i].y < -.012 for i in moves)
        world_matrices = {obj.name: [list(row) for row in original_eyes[side]] for side, obj in eyes.items()}
        def apply_field():
            for i,value in enumerate(basis.data):
                key.data[i].co=value.co+inv@moves.get(i,Vector())
            for side,obj in eyes.items():
                obj.matrix_world=Matrix(world_matrices[obj.name])
            body.update_tag(refresh={'DATA'})
            bpy.context.view_layer.update()
            return mesh_eval(body)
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
        fan_findings = evaluated_fans(moved[0])
        repaired = {label for label, finding in fan_findings.items() if finding['unfolded']}
        intentional_reversals = {frozenset(faces[fan_data[label]['central_face']])
                                 for label in repaired} & permitted_flip_vertices
        genuine_reversals = [triple for triple in quality['reversed'] if frozenset(triple) not in intentional_reversals]
        incomplete_not_worse = all(
            row['maximum_edge_angle_degrees'] <= baseline_fans[label]['maximum_edge_angle_degrees'] + .15
            and row['signed_area_mm2'] >= baseline_fans[label]['signed_area_mm2'] - .02
            for label, row in fan_findings.items() if label not in repaired
        )
        boundary_pass = bool(repaired) and incomplete_not_worse if strength else True
        technical = (measured_transfer and measured_visibility and neutral_contact and not penetrations and
                     not quality['collapsed'] and not genuine_reversals and not collisions and closed_lips and boundary_pass)
        row={'label':tag,'body_controls':len(moves),'maximum_locked_orbital_change_mm':locked_rails,'sampled_face_profile_mm':measured_surfaces(moved[-1]),'locked_mouth_and_eye_ids':sorted(locked),'maximum_anchor_drift_mm':anchor_drift*1000,
             'original_scar_support_ids':sorted(scar_anchors),
             'edge_angular_evidence':angular_evidence(moved[0]),
             'maximum_native_move_mm':1000*max((v.length for v in moves.values()),default=0.),
             'vertices_moved_at_least_1mm':sum(v.length>=.001 for v in moves.values()),
             'circumferential_wet_contact':signed,'new_dry_lid_globe_penetrations':penetrations,
             'new_nonadjacent_polygon_overlaps':collisions,'edit_quality':quality,'eye_visibility':sight,
             'absolute_oral_aperture':lips_now,'oral_depth_by_view':depth,'neutral_mouth_closure_preserved':closed_lips,'aperture_samples_unchanged':lips_now==lips,
             'fixed_outer_meshes':len(frozen),'gaze_rotation_scale_and_local_mesh_preserved':True,
             'technical_pass':technical,'eye_world_matrices':world_matrices,
             'stitch_author_diagnostics':diagnostics,'tangent_fan_measurements':fan_findings,
             'confirmed_unfolded_fans':sorted(repaired),'unchanged_unrepaired_fans':incomplete_not_worse,
             'corrected_source_inversions':sorted(sorted(v) for v in intentional_reversals),
             'new_unintentional_reversals':genuine_reversals,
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
               'baseline_sections_match_saved_checkpoint':True,'source_fan_analysis_sha256':sha256(Path(fan_study_path).read_bytes()).hexdigest(),'actual_attributed_mark_centers_mm':{n:list(z['center']*1000) for n,z in zones.items()},'evaluated_midface_source_vertices':len(surface),'seam_control_count':len(seal_ids),'protected_skin_digest':skin_hash,
               'source_restored_in_isolated_probe':True,
               'variants':report},f,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'variants':len(report)}))
