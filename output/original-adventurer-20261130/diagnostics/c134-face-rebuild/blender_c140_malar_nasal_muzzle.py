from collections import defaultdict, deque
from hashlib import sha256
from heapq import heappop, heappush
from math import isfinite
from pathlib import Path

from mathutils import Vector


def visible(points, index, tree):
    position = points[index]
    for direction in sight_directions:
        hit, normal, _, _ = tree.ray_cast(position - .13 * direction, direction, .132)
        if hit is not None and (hit - position).length < .00032 and normal.dot(direction) < -.12:
            return True
    return False


def boundary_distances(points, eligible, adjacency, radius):
    distance = {}
    queue = []
    for index in eligible:
        neighbor_distances = [(points[index]-points[n]).length for n in adjacency[index] if n not in eligible]
        if neighbor_distances:
            value = min(neighbor_distances)
            distance[index] = value
            heappush(queue, (value, index))
    while queue:
        value, index = heappop(queue)
        if value > distance[index]:
            continue
        for neighbor in adjacency[index] & eligible:
            candidate = value + (points[index]-points[neighbor]).length
            if candidate < distance.get(neighbor, radius):
                distance[neighbor] = candidate
                heappush(queue, (candidate, neighbor))
    return distance


def normal_alignment(original, changed, triangles, moved):
    dots = []
    for a, b, c in triangles:
        if {a, b, c}.isdisjoint(moved):
            continue
        reference = (original[b]-original[a]).cross(original[c]-original[a])
        result = (changed[b]-changed[a]).cross(changed[c]-changed[a])
        if reference.length_squared > 1e-20:
            dots.append(reference.normalized().dot(result.normalized()))
    return min(dots)


def stations(tree):
    regions = {
        'nose': [(0, z) for z in (1622, 1627, 1632, 1637, 1642, 1647, 1652)] + [(-15,1624),(15,1624)],
        'muzzle': [(0, z) for z in (1554, 1564, 1569, 1574, 1578, 1581, 1584, 1587, 1593, 1597)]
                  + [(-17,1583),(17,1583)],
        'cheek': [(x, z) for x in (-48,-40,-32,32,40,48) for z in (1602,1612,1622,1632,1642)],
    }
    result = {}
    for region, samples in regions.items():
        readings = {}
        for x, z in samples:
            hit, _, _, _ = tree.ray_cast(Vector((x*.001, -.245, z*.001)), Vector((0., 1., 0.)), .28)
            if hit is not None:
                readings[f'{x},{z}'] = round(hit.y*1000., 5)
        result[region] = readings
    return result


def render_views(label):
    images = []
    for mode in ('clay', 'lookdev'):
        images.extend(bt.render_standard_views(
            scene, render_dir, label+'_'+mode, views=list(focus), res=(480,600), samples=12,
            focus_boxes=focus, use_gpu=True, mode=mode, verify_framing=True, comparison_bounds=frame)['renders'])
    images.extend(bt.render_standard_views(
        scene, render_dir, label+'_detail', views=list(detail), res=(672,624), samples=12,
        focus_boxes=detail, use_gpu=True, mode='clay', verify_framing=True, comparison_bounds=frame)['renders'])
    return [row | {'sha256': sha256(Path(row['path']).read_bytes()).hexdigest()} for row in images]


body = scene.objects['SM_BaseBody']
source = ear_foundation_snapshot(scene)
assert source == expected_geometry
assert temple_uv_snapshot(scene) == expected_uv
assert skin_finish_snapshot(scene, expected_skin) == expected_skin
sample = measure_mesh(body)
points, triangles, _, faces, tree = sample
assert len(points) == len(body.data.vertices) == 13099
ids = list(range(len(points)))
source_overlaps = geometrical_overlap(sample, ids)
orbit_ids = {i for rows in orbits.values() for row in rows for i in row if i is not None}
lip_key = body.data.shape_keys.key_blocks['Tarin Vey neutral lip contact']
lip_contact = {i for i, v in enumerate(lip_key.data) if (v.co-lip_key.relative_key.data[i].co).length > 3e-7}
assert len(lip_contact) == 15
adjacency = defaultdict(set)
for face in faces:
    for a,b in zip(face, face[1:]+face[:1], strict=True):
        adjacency[a].add(b)
        adjacency[b].add(a)
contact_guard = unsafe_ids | {n for i in unsafe_ids for n in adjacency[i]}
pinned = orbit_ids | lip_contact | {n for i in lip_contact for n in adjacency[i]} | contact_guard
sight_directions = [Vector((dx,1.,0.)).normalized() for dx in (0.,-.45,.45)]
zones = {'nose': set(), 'cheek': set(), 'muzzle': set()}
for i, (x, y, z) in enumerate(points):
    if i in pinned or not -.111 < y < -.026:
        continue
    x = abs(x)
    if x < .019 and 1.622 < z < 1.662 and y < -.059:
        name = 'nose'
    elif .019 <= x < .065 and 1.587 < z < 1.647:
        name = 'cheek'
    elif x < .032 and 1.566 < z < 1.607 and y < -.050:
        name = 'muzzle'
    else:
        continue
    if visible(points, i, tree):
        zones[name].add(i)
eligible = set.union(*zones.values())
assert all(len(ids_in_zone) >= 15 for ids_in_zone in zones.values()), {k:len(v) for k,v in zones.items()}
ramp_m = .0035
distance = boundary_distances(points, eligible, adjacency, ramp_m)
base_positions = stations(tree)
focus = bc.face_focus_boxes(scene)
frame = {'min':[-.537,-.2685,0.], 'max':[.537,.2685,1.79], 'center':[0.,0.,.895], 'size':[1.074,.537,1.79]}
detail = {
    'muzzle_frontal': {'target':[0.,-.070,1.593], 'offset':[0.,-.330,.012], 'lens':75.},
    'muzzle_oblique': {'target':[0.,-.064,1.593], 'offset':[.186,-.270,.015], 'lens':75.},
    'muzzle_profile': {'target':[0.,-.068,1.603], 'offset':[.327,-.025,.012], 'lens':75.},
    'malar_oblique': {'target':[.026,-.055,1.627], 'offset':[.185,-.270,.019], 'lens':75.},
}
globes = {side:measure_mesh(scene.objects['SM_Eye_Seated_'+side])[-1] for side in orbits}
baseline_sight = orbital_sight(tree, globes)
assert baseline_sight
basis = body.data.shape_keys.reference_key
key = body.shape_key_add(name='Tarin Vey malar nasal and perioral planes', from_mix=False)
key.relative_key = basis
key.value = 1.
inverse = body.matrix_world.to_3x3().inverted()
results = []
candidate_snapshot = None
trials = [(selection['label'], selection['strength'])] if selection else [('moderate', .7), ('full', 1.)]
try:
    for label, strength in trials:
        offsets, diagnostics = plan_tarin_malar_nasal_muzzle(dict(enumerate(points)), eligible, pinned, strength)
        assert offsets and set(offsets) <= eligible and set(offsets).isdisjoint(pinned)
        assert all(all(map(isfinite, delta)) and Vector(delta).length <= .005001
                   and Vector((delta[0], delta[2])).length <= .002001 for delta in offsets.values())
        moves = {}
        for i, offset in offsets.items():
            x = min(1., distance.get(i, ramp_m)/ramp_m)
            weight = x*x*(3.-2.*x)
            moves[i] = Vector(offset) * weight
        assert max(v.length for v in moves.values()) > .00075
        for i, vertex in enumerate(key.data):
            vertex.co = basis.data[i].co + inverse @ moves.get(i, Vector())
        body.update_tag(refresh={'DATA'})
        bpy.context.view_layer.update()
        changed = measure_mesh(body)
        measured = changed[0]
        assert max((actual-old-moves.get(i, Vector())).length
                   for i, (old, actual) in enumerate(zip(points, measured, strict=True))) < 7e-7
        assert all(measured[i] == points[i] for i in pinned)
        moved_ids = set(moves)
        overlap = sorted(geometrical_overlap(changed, ids)-source_overlaps)
        minimum_normal_dot = normal_alignment(points, measured, triangles, moved_ids)
        oral = oral_counts(changed[-1])
        eye_visibility = orbital_sight(changed[-1], globes)
        check_mouth = all(after['area_mm2'] <= source['mouth_aperture'][view]['area_mm2'] + .050001
                          for view, after in oral.items())
        check_eyes = all(
            len(view['components']) <= len(baseline_sight[name]['components'])
            and abs(view['visible_samples'] - baseline_sight[name]['visible_samples'])
                <= max(2, .005 * baseline_sight[name]['visible_samples'])
            for name, view in eye_visibility.items())

        current_uv = temple_uv_snapshot(scene)
        assert current_uv['body_shape_keys'][:-1] == source['shape_keys']
        checks = {
            'no_new_self_overlaps': not overlap,
            'normal_alignment_no_fold': minimum_normal_dot > .20,
            'preserved_contact_and_mouth_closure': check_mouth,
            'preserved_visible_globe': check_eyes,
            'preserved_unrelated_geometry': all(bc.evaluated_mesh_fingerprint(scene.objects[name]) == value
                                                 for name, value in source['other_meshes'].items()),
            'unchanged_skin_and_brow': all(current_uv[name] == expected_uv[name]
                                           for name in ('uv_layer_sha256', 'packed_image_sha256'))
                                      and skin_finish_snapshot(scene, expected_skin) == expected_skin,
            'same_topology': changed[3] == faces,
        }
        result = {'label':label, 'strength':strength, 'technical_pass':all(checks.values()), 'checks':checks,
                  'affected_vertices': len(moves), 'max_offset_mm': max(v.length for v in moves.values())*1000.,
                  'min_affected_triangle_normal_alignment':minimum_normal_dot, 'new_overlap':overlap,
                  'overlap_positions_world_mm':{i:list(points[i]*1000.) for pair in overlap for face in pair for i in face},
                  'mouth_aperture':oral, 'visibility':eye_visibility, 'native_diagnostics':diagnostics,
                  'stations_mm':stations(changed[-1]), 'offsets_world_mm':{i:list(v*1000.) for i,v in moves.items()}}
        if selection:
            assert result['technical_pass']
            compared = json.loads(json.dumps(result))
            assert all(selection[name] == value for name, value in compared.items())
            candidate_snapshot = ear_foundation_snapshot(scene)
            candidate_snapshot['temple_uv'] = current_uv
            candidate_snapshot['skin_finish'] = skin_finish_snapshot(scene, expected_skin)
            assert not Path(save_path).exists()
            bpy.ops.wm.save_as_mainfile(filepath=save_path, copy=True, compress=True)
        elif result['technical_pass']:
            result['renders'] = render_views(label)
        results.append(result)
finally:
    body.shape_key_remove(key)
    bpy.context.view_layer.update()
assert shape_key_fingerprint(body) == source['shape_keys'] and measure_mesh(body)[0] == points
if not selection:
    results.insert(0, {'label':'source','technical_pass':True,'renders':render_views('source'),
                       'stations_mm':base_positions, 'visibility':baseline_sight})
with open(report_path,'x') as output:
    json.dump({'source_restored':True, 'eligible_counts':{k:len(v) for k,v in zones.items()},
               'contact_guard_ids':sorted(contact_guard),
               'pinned_count':len(pinned), 'transition_distance_mm':ramp_m*1000., 'variants':results,
               'candidate_snapshot':candidate_snapshot},output)
print('__ORCH_JSON__:' + json.dumps({'source_restored':True, 'passing_variants':[r['label'] for r in results if r['technical_pass']]}))
