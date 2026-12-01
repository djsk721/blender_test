import bmesh
from collections import Counter, defaultdict, deque
from hashlib import sha256
from math import atan2, degrees, hypot, isfinite
from pathlib import Path

from mathutils import Vector
from mathutils.geometry import barycentric_transform


def replacement_plan(mesh, parents, triangle_stations):
    by_edge = {tuple(sorted(key)): i for i,key in parents.items()}
    affected, old_faces, old_triangles = {}, {}, defaultdict(list)
    for face in mesh.polygons:
        data = source_face_data(mesh,face)
        cycle = data['verts']
        edge_ids = [tuple(sorted((x,y))) for x,y in zip(cycle,cycle[1:]+cycle[:1],strict=True)]
        matching = {e:by_edge[e] for e in edge_ids if e in by_edge}
        if matching:
            assert len(cycle)==4 and len(matching)==2
            affected[face.index] = matching
            old_faces[face.index] = data
    old_tris, owners = triangle_stations
    for triangle,owner in zip(old_tris,owners,strict=True):
        if owner in affected:
            old_triangles[owner].append(triangle)
    assert len(affected)==len(parents) and all(len(value)==2 for value in old_triangles.values())
    untouched = Counter(polygon_signature(source_face_data(mesh,f)) for f in mesh.polygons if f.index not in affected)
    return affected,old_faces,old_triangles,untouched


def verify_clone(clone, ids, initial, parents, untouched):
    current = vertex_state(clone)
    index = {source:i for i,source in enumerate(ids)}
    for name in ('coordinates','deforms'):
        assert all(current[name][index[i]]==initial[name][i] for i in range(len(initial[name]))),name
    assert all(current[name]==value for name,value in initial.items() if name not in ('coordinates','deforms'))
    for src,(a,b) in parents.items():
        actual = dict(current['deforms'][index[src]])
        left,right = dict(initial['deforms'][a]),dict(initial['deforms'][b])
        assert actual.keys()==left.keys()|right.keys()
        assert all(abs(w-.5*(left.get(g,0.)+right.get(g,0.)))<1e-7 for g,w in actual.items())
    signatures = Counter(polygon_signature(source_face_data(clone,p),ids) for p in clone.polygons)
    assert not untouched-signatures
    edge_use = Counter(tuple(sorted((ids[a],ids[b]))) for p in clone.polygons
                       for a,b in zip(tuple(p.vertices),tuple(p.vertices)[1:]+tuple(p.vertices)[:1],strict=True))
    checked_edges = 0
    for side in loops.values():
        for role in ('shoulder_control','edge_control'):
            ring = [col[role] for col in side]
            for a,b in zip(ring,ring[1:]+ring[:1],strict=True):
                assert edge_use[tuple(sorted((a,b)))] == 2
                checked_edges += 1
    assert checked_edges == len(parents)
    return checked_edges


def compare_shell_visibility(state, baseline):
    flags = {}
    for name,value in state.items():
        source = baseline[name]
        if name.endswith('/side'):
            flags[name] = value['samples'] <= source['samples']+4 and max(value['components'][1:],default=0)<=3
            continue
        far = name in ('L/other_quarter','R/quarter')
        flags[name] = (
            value['samples'] >= (.73 if far else .77)*source['samples']
            and value['iris'] >= (.76 if far else .80)*source['iris']
            and max(value['components'][1:],default=0)<=3
        )
    return flags


def restored_profile_vertices(source, fitted):
    _, _, owners, faces, source_skin = source
    restored = set()
    spec = focus['face_side']
    for side,sign in (('L',1),('R',-1)):
        globe = source_eyes[side][-1]
        target = Vector((sign*.0319,-.051,1.655))
        offset = Vector(spec['offset'])
        if side=='R':
            offset.x = -offset.x
        camera = Vector(spec['target']) + offset
        direction = (target-camera).normalized()
        horizontal = direction.cross(Vector((0,0,1))).normalized()
        vertical = horizontal.cross(direction).normalized()
        for x in range(-60,61):
            for z in range(-38,39):
                ray = (target-camera+(horizontal*x+vertical*z)*.00032).normalized()
                hit_eye = globe.ray_cast(camera,ray,1.4)[3]
                if hit_eye is None:
                    continue
                _, _, index, original_depth = source_skin.ray_cast(camera,ray,1.4)
                if original_depth is None or original_depth > hit_eye + .00002:
                    continue
                new_depth = fitted.ray_cast(camera,ray,1.4)[3]
                if new_depth is None or new_depth > hit_eye + .00002:
                    restored.update(faces[owners[index]])
    return restored


def apply_moves(body, key, basis, inverse, ids, moves):
    for idx,src in enumerate(ids):
        key.data[idx].co = basis.data[idx].co+inverse@moves.get(src,Vector())
    body.update_tag(refresh={'DATA'})
    bpy.context.view_layer.update()
    return measure_mesh(body)


def lower_roll_witness(positions, controls=None):
    metrics = {}
    for side, rows in orbits.items():
        rim = [positions[row[7]] for row in rows]
        station = min(range(len(rows)),key=lambda c:rim[c].z)
        selected = []
        for c in (station-3,station,station+3):
            c %= len(rows)
            a = rim[c]
            row = rows[c]
            axis = positions[row[4]] - a
            axis.y = 0.
            axis.normalize()
            sampled = {f'rail_{r}':row[r] for r in (4,5,6,7)}
            if controls:
                sampled.update(controls[side][c])
            selected.append({'column':c, 'rail_metrics_mm':{
                name:{'projected_width':(positions[index]-a).dot(axis)*1000.,
                      'anterior_depth':(a.y-positions[index].y)*1000.}
                for name,index in sampled.items()
            }})
        metrics[side] = selected
    return metrics


def render_study(label):
    images = render_views(label)
    if medial:
        views = ('eye_corners','eyes_three_quarter')
        added = bt.render_standard_views(
            scene,render_dir,label+'_medial_lookdev',views=list(views),res=(672,624),samples=12,
            mode='lookdev',focus_boxes={v:detail[v] for v in views},
            use_gpu=True,verify_framing=True,comparison_bounds=frame)['renders']
        images.extend(r | {'sha256':sha256(Path(r['path']).read_bytes()).hexdigest()} for r in added)
    return images


body = scene.objects['SM_BaseBody']
original = body.data
baseline = ear_foundation_snapshot(scene)
assert baseline==expected_geometry and temple_uv_snapshot(scene)==expected_uv
assert skin_finish_snapshot(scene,expected_skin)==expected_skin
original_sample = measure_mesh(body)
points,triangles,owners,polys,tree = original_sample
assert len(points)==13099 and len(polys)==14398
initial = vertex_state(original)
source_keys = shape_key_fingerprint(body)
key_state = [{k:v for k,v in row.items() if k!='coordinates_sha256'} for row in source_keys]
source_positions = dict(enumerate(points))
loops = {}
parents = {}
for side,rows in orbits.items():
    controls = []
    for row in rows:
        control = {}
        for layer,rail in (('shoulder_control',4),('edge_control',6)):
            a,b = row[rail:rail+2]
            index = len(points)+len(parents)
            parents[index] = (a,b)
            control[layer] = index
            source_positions[index] = points[a].lerp(points[b],.5)
        controls.append(control)
    loops[side] = controls
assert len(parents)==256
affected,old_polys,old_tris,untouched = replacement_plan(original,parents,(triangles,owners))
wet = {i:side for side,rows in orbits.items() for row in rows for i in row[7:]}
allowed = set(parents)|{i for rows in orbits.values() for row in rows for i in row[2:10]}
eyes = {side:scene.objects['SM_Eye_Seated_'+side] for side in orbits}
source_eyes = {side:measure_mesh(obj) for side,obj in eyes.items()}
eye_uv = {side:triangle_texture_coordinates(obj,source_eyes[side][1]) for side,obj in eyes.items()}
parts = {n:measure_mesh(scene.objects[n]) for n in baseline['other_meshes'] if n.startswith(('SM_Brow_','SM_Ear_','SM_Hair_'))}
source_parts = {n:ocular_contacts(original_sample,s[-1],list(range(len(points))),allowed) for n,s in parts.items()}
source_crossings = geometrical_overlap(original_sample,list(range(len(points))))
source_contact = {side:ocular_contacts(original_sample,s[-1],list(range(len(points))),allowed)
                  for side,s in source_eyes.items()}
focus = bc.face_focus_boxes(scene)
frame = {'min':[-.537,-.2685,0.], 'max':[.537,.2685,1.79], 'center':[0.,0.,.895], 'size':[1.074,.537,1.79]}
detail = {
    'eyes_three_quarter':{'target':[0.,-.054,1.655],'offset':[.145,-.265,.012],'lens':78.},
    'eyes_far_quarter':{'target':[0.,-.053,1.655],'offset':[-.178,-.231,.008],'lens':78.},
    'orbital_profile':{'target':[.033,-.055,1.657],'offset':[.32,-.028,.01],'lens':77.},
    'eye_corners':{'target':[0.,-.054,1.654],'offset':[0.,-.253,.007],'lens':82.},
}
source_sight = sight(tree,source_eyes)
source_aperture = {side:aperture(points,side) for side in orbits}
source_profile = orbital_profile(points)
medial_scope = set()
if medial:
    for side,rows in orbits.items():
        center = min(range(64),key=lambda c:abs(points[rows[c][7]].x))
        for d in range(-14,15):
            column = (center+d)%64
            medial_scope.update(rows[column][2:10])
            medial_scope.update(loops[side][column].values())
clone,ids = update_mesh_with_support(original,affected,parents,old_polys,old_tris,key_state)
clone.name = 'Tarin body with fitted eyelid shell'
target_index = {src:i for i,src in enumerate(ids)}
cycles = verify_clone(clone,ids,initial,parents,untouched)
results = []
try:
    body.data = clone
    bpy.context.view_layer.update()
    neutral,neutral_tris,_,neutral_polys,_ = measure_mesh(body)
    assert len(neutral)==len(points)+len(parents) and len(neutral_polys)==len(polys)+len(parents)
    assert all(neutral[target_index[i]]==point for i,point in enumerate(points))
    assert max((neutral[target_index[i]]-source_positions[i]).length for i in parents) < .000002
    assert [{k:v for k,v in row.items() if k!='coordinates_sha256'}
            for row in shape_key_fingerprint(body)] == key_state
    dry_sides = {i:side for side,rows in orbits.items() for row in rows for i in row[2:7]}
    dry_sides.update({i:side for side,rows in loops.items() for row in rows for i in row.values()})
    reference_depths = {i:signed_globe(side,neutral[target_index[i]]) for i,side in dry_sides.items()}
    wet_depths = {i:signed_globe(side,points[i]) for i,side in wet.items()}
    basis = body.data.shape_keys.reference_key
    key = body.shape_key_add(name='Tarin Vey fitted upper and lower eyelid shell',from_mix=False)
    key.relative_key = basis
    key.value = 1.
    inverse = body.matrix_world.to_3x3().inverted()
    edges_by_id = defaultdict(set)
    if profile_fit:
        for polygon in neutral_polys:
            cycle = [ids[n] for n in polygon]
            for a,b in zip(cycle,cycle[1:]+cycle[:1],strict=True):
                edges_by_id[a].add(b)
                edges_by_id[b].add(a)
    measured_orbits = {side:[[None if i is None else target_index[i] for i in row] for row in rows]
                       for side,rows in orbits.items()}
    assert all(None not in row[1:] for rows in orbits.values() for row in rows)
    # The producer reads every slot, though the solver never uses the fixed row 0.
    planner_orbits = {side:[[row[1], *row[1:]] if row[0] is None else row for row in rows]
                      for side,rows in orbits.items()}
    for label,strength in (('moderate',.72),('full',1.)):
        offsets,diagnostics = plan_tarin_lid_shell(dict(source_positions),planner_orbits,loops,fit_contact,signed_globe,strength)
        moves = {i:Vector(d) for i,d in offsets.items()}
        assert moves.keys() <= allowed
        if medial:
            assert all(i in medial_scope or d.length < 1e-7 for i,d in moves.items())
        assert all(all(map(isfinite,d)) and d.length <= (.002151 if i in wet else .003801)
                   for i,d in moves.items())
        changed = apply_moves(body,key,basis,inverse,ids,moves)
        adjustment = []
        if profile_fit:
            for _ in range(4):
                previous_sight = sight(changed[-1],source_eyes)
                if all(f for n,f in compare_shell_visibility(previous_sight,source_sight).items() if n.endswith('/side')):
                    break
                blocked = restored_profile_vertices(original_sample,changed[-1])
                guard = (blocked | {i for i,(a,b) in parents.items() if a in blocked or b in blocked}) & moves.keys()
                if not any(moves[i].length > 0 for i in guard):
                    break
                halo = ({n for i in guard for n in edges_by_id[i]} & moves.keys()) - guard
                for i in guard:
                    moves[i] = Vector()
                for i in halo:
                    moves[i] *= .55
                adjustment.append({
                    'profile_globe_samples':{s:previous_sight[s+'/side']['samples'] for s in orbits},
                    'direct_restored_ids':sorted(guard),'feathered_neighbor_ids':sorted(halo),
                })
                changed = apply_moves(body,key,basis,inverse,ids,moves)
        now = changed[0]
        stable_now = {i:now[n] for n,i in enumerate(ids)}
        assert max((now[n]-q-moves.get(src,Vector())).length for n,(q,src) in enumerate(zip(neutral,ids,strict=True))) < 7e-7
        assert all(stable_now[i]==points[i] for i in range(len(points)) if i not in allowed)
        overlaps = sorted(geometrical_overlap(changed,ids)-source_crossings)
        accessory = {name:sorted(ocular_contacts(changed,s[-1],ids,allowed)-source_parts[name])
                     for name,s in parts.items()}
        new_contacts = {side:sorted(pair for pair in ocular_contacts(changed,s[-1],ids,allowed)-source_contact[side]
                                    if set(pair[0]).isdisjoint(wet)) for side,s in source_eyes.items()}
        losses = {i:(reference_depths[i]*1000.,d*1000.)
                  for i,side in dry_sides.items()
                  if (d:=signed_globe(side,stable_now[i])) < min(-.00005,reference_depths[i]-.000075)}
        wet_error = {i:abs(signed_globe(side,stable_now[i])-wet_depths[i])*1000. for i,side in wet.items()}
        aperture_now = {side:aperture(stable_now,side) for side in orbits}
        profile = orbital_profile(stable_now)
        visibility = sight(changed[-1],source_eyes)
        visibility_checks = compare_shell_visibility(visibility,source_sight)
        normal_alignment_min = normal_alignment(neutral,now,neutral_tris,{target_index[i] for i in moves}) if moves else 1.
        live_uv = temple_uv_snapshot(scene)
        if medial:
            extension = {s:abs(r['inner_world_mm'][0])-abs(aperture_now[s]['inner_world_mm'][0])
                         for s,r in source_aperture.items()}
            aperture_fits = all(.30 <= extension[s] <= 1.21 and
                                .97*r['height_mm'] <= aperture_now[s]['height_mm'] <= 1.04*r['height_mm']
                                for s,r in source_aperture.items())
        elif refit:
            aperture_fits = all(aperture_now[s]['width_mm']>=.98*r['width_mm']
                                and 9.20 <= aperture_now[s]['height_mm'] <= 1.04*r['height_mm']
                                for s,r in source_aperture.items())
        else:
            aperture_fits = all(aperture_now[s]['width_mm']>=.92*r['width_mm']
                                and .77*r['height_mm']<=aperture_now[s]['height_mm']<=1.06*r['height_mm']
                                for s,r in source_aperture.items())
        checks = {
            'native_sculpt_present':any(d.length>1e-7 for d in moves.values()),
            'fitted_wet_contacts':max(wet_error.values())<.045,
            'new_dry_lid_and_globe_clearance':not losses and not any(new_contacts.values()),
            'topology_no_self_or_accessory_intersection':not overlaps and not any(accessory.values()),
            'no_flipped_new_or_neighboring_faces':normal_alignment_min>.15,
            'readable_aperture':aperture_fits,
            'maintained_iris_and_globe_visibility':all(visibility_checks.values()),
            'remaining_meshes_exact':all(bc.evaluated_mesh_fingerprint(scene.objects[n])==v
                                         for n,v in baseline['other_meshes'].items()),
            'preserved_mouth_and_skin':oral_counts(changed[-1])==baseline['mouth_aperture']
                                       and skin_finish_snapshot(scene,expected_skin)==expected_skin
                                       and live_uv['packed_image_sha256']==expected_uv['packed_image_sha256'],
        }
        result = {'label':label,'strength':strength,'technical_pass':all(checks.values()),'checks':checks,
                  'max_contact_error_mm':max(wet_error.values()),'wet_errors_mm':{i:v for i,v in wet_error.items() if v>=.045},
                  'new_dry_penetrations_mm':losses,'new_dry_globe_contacts':new_contacts,'new_skin_overlaps':overlaps,
                  'new_accessory_contacts':{n:v for n,v in accessory.items() if v},
                  'visibility_checks':visibility_checks,'visibility':visibility,'aperture':aperture_now,
                  'aperture_profile':profile,'minimum_alignment':normal_alignment_min,
                  'diagnostics':diagnostics,'offsets_mm':{i:list(v*1000.) for i,v in moves.items()}}
        if medial:
            result['medial_extension_mm'] = extension
        if refit:
            result['lower_roll_witness'] = lower_roll_witness(stable_now,loops)
        if profile_fit:
            result['profile_local_adjustments'] = adjustment
        if result['technical_pass']:
            result['renders'] = render_study(label)
        results.append(result)
finally:
    body.data = original
    bpy.context.view_layer.update()
    bpy.data.meshes.remove(clone)
assert shape_key_fingerprint(body)==source_keys and measure_mesh(body)[0]==points
results.insert(0,{'label':'source','technical_pass':True,'visibility':source_sight,'aperture':source_aperture,
                  'aperture_profile':source_profile,'renders':render_study('source')})
if refit:
    results[0]['lower_roll_witness'] = lower_roll_witness(source_positions)
with open(report_path,'x') as stream:
    json.dump({'source_restored':True,'added_vertices':len(parents),'closed_loop_edges_verified':cycles,
               'faces_replaced':len(affected),'preserved_outside_face_count':sum(untouched.values()),
               'retained_original_shape_keys':len(source_keys),'control_loops':loops,'source_vertex_ids':ids,
               'midpoint_parents':parents,'orbital_rows_after_patch':measured_orbits,
               'planner_unused_outer_slots':{s:[i for i,row in enumerate(rows) if row[0] is None] for s,rows in orbits.items()},
               'variants':results},stream)
print('__ORCH_JSON__:'+json.dumps({'source_restored':True,'passing_variants':[r['label'] for r in results if r['technical_pass']]}))
