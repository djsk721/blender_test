from collections import defaultdict, deque
from hashlib import sha256
from heapq import heappop, heappush
from math import hypot, isfinite
from pathlib import Path

from mathutils import Vector
from mathutils.geometry import barycentric_transform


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
sight_directions = [Vector((dx,1.,0.)).normalized() for dx in (0.,-.62,.62)]
zones = {'nose': set(), 'cheek': set(), 'muzzle': set()}
for i, (x, y, z) in enumerate(points):
    if i in pinned or not -.111 < y < -.026:
        continue
    x = abs(x)
    if x < .016 and 1.628 < z < 1.668 and y < -.060:
        name = 'nose'
    elif .031 <= x < .067 and 1.555 < z < 1.618:
        name = 'cheek'
    elif x < .026 and 1.565 < z < 1.606 and y < -.050:
        name = 'muzzle'
    else:
        continue
    if visible(points, i, tree):
        zones[name].add(i)
eligible = set.union(*zones.values())
assert all(len(ids_in_zone) >= 15 for ids_in_zone in zones.values()), {k:len(v) for k,v in zones.items()}
ramp_m = .0030
distance = boundary_distances(points, eligible, adjacency, ramp_m)
base_positions = stations(tree)
focus = bc.face_focus_boxes(scene)
frame = {'min':[-.537,-.2685,0.], 'max':[.537,.2685,1.79], 'center':[0.,0.,.895], 'size':[1.074,.537,1.79]}
detail = {
    'muzzle_frontal': {'target':[0.,-.070,1.593], 'offset':[0.,-.330,.012], 'lens':75.},
    'muzzle_oblique': {'target':[0.,-.064,1.593], 'offset':[.186,-.270,.015], 'lens':75.},
    'muzzle_profile': {'target':[0.,-.068,1.603], 'offset':[.327,-.025,.012], 'lens':75.},
    'malar_oblique': {'target':[.028,-.053,1.594], 'offset':[.185,-.270,.018], 'lens':75.},
    'dorsal_profile': {'target':[0.,-.074,1.642], 'offset':[.328,-.037,.008], 'lens':75.},
}
eyes = {side:scene.objects['SM_Eye_Seated_'+side] for side in orbits}
globes = {side:measure_mesh(obj) for side,obj in eyes.items()}
eye_uv = {side:triangle_texture_coordinates(obj,globes[side][1]) for side,obj in eyes.items()}
baseline_sight = sight(tree, globes)
assert baseline_sight
basis = body.data.shape_keys.reference_key
key = body.shape_key_add(name='Tarin Vey dorsal bridge and lower facial definition', from_mix=False)
key.relative_key = basis
key.value = 1.
inverse = body.matrix_world.to_3x3().inverted()
results = []
candidate_snapshot = None
trials = [(selection['label'], selection['strength'])] if selection else [('moderate', .7), ('full', 1.)]
try:
    for label, strength in trials:
        offsets, diagnostics = plan_tarin_dorsal_lower_planes(dict(enumerate(points)), eligible, pinned, strength)
        assert offsets and set(offsets) <= eligible and set(offsets).isdisjoint(pinned)
        assert all(all(map(isfinite, delta)) and Vector(delta).length <= .003401
                   and Vector((delta[0], delta[2])).length <= .001101 for delta in offsets.values())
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
        eye_visibility = sight(changed[-1],globes)
        profile = stations(changed[-1])
        bridge_change_mm = {q:profile['nose'][q]-base_positions['nose'][q] for q in ('0,1642','0,1647','0,1652')}
        protected_nose = all(abs(profile['nose'][q]-base_positions['nose'][q]) < .08
                             for q in ('0,1622','0,1627','-15,1624','15,1624'))
        check_mouth = all(after['area_mm2'] <= source['mouth_aperture'][view]['area_mm2'] + .050001
                          for view, after in oral.items())
        check_eyes = remains_visible(eye_visibility,baseline_sight)
        current_uv = temple_uv_snapshot(scene)
        assert current_uv['body_shape_keys'][:-1] == source['shape_keys']
        checks = {
            'no_new_self_overlaps': not overlap,
            'normal_alignment_no_fold': minimum_normal_dot > .20,
            'preserved_contact_and_mouth_closure': check_mouth,
            'preserved_visible_globe_and_iris': all(check_eyes.values()),
            'dorsal_shape_and_protected_nose_tip': min(bridge_change_mm.values()) < -.55 and protected_nose,
            'protected_chin_contact': abs(profile['muzzle']['0,1554']-base_positions['muzzle']['0,1554']) < .18,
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
                  'bridge_change_mm':bridge_change_mm, 'visibility_checks':check_eyes,
                  'stations_mm':profile, 'offsets_world_mm':{i:list(v*1000.) for i,v in moves.items()}}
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
