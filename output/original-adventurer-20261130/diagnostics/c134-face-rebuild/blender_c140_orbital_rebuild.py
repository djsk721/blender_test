from collections import defaultdict, deque
from hashlib import sha256
from math import atan2, degrees, hypot, isfinite
from pathlib import Path

from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree


body = scene.objects['SM_BaseBody']
original = measure_mesh(body)
p, tri, owners, faces, original_tree = original
assert len(p) == 13102 and len(faces) == 14398
assert bc.evaluated_mesh_fingerprint(body) == expected_body
if expected_temple_uv:
    assert temple_uv_snapshot(scene) == expected_temple_uv
face_sets = [set(face) for face in faces]
adjacency = defaultdict(set)
for face in faces:
    for a, b in zip(face, (*face[1:], face[0])):
        adjacency[a].add(b)
        adjacency[b].add(a)

wet = {i for rows in orbits.values() for ring in rows for i in ring[7:]}
dry = {i for rows in orbits.values() for ring in rows for i in ring[:7]}
secondary = {
    obj.name: measure_mesh(obj) for obj in scene.objects
    if obj.type == 'MESH' and obj.name.startswith(('SM_Brow_', 'SM_Hair_', 'SM_Ear_', 'SM_Eye_Seated_'))
}
eye_trees = {side: secondary['SM_Eye_Seated_' + side][-1] for side in orbits}
eyes = {side: scene.objects['SM_Eye_Seated_' + side] for side in orbits}
eye_origins = {side: obj.matrix_world.copy() for side, obj in eyes.items()}
eye_materials = {side: tuple(slot.material for slot in obj.material_slots) for side, obj in eyes.items()}
globes = eye_trees
other_mesh_facts = {name: bc.evaluated_mesh_fingerprint(scene.objects[name]) for name in secondary}

def component_pairs(body_sample, component):
    return {(body_sample[2][i], component[2][j]) for i, j in body_sample[-1].overlap(component[-1])}

baseline_contacts = {name: component_pairs(original, sample) for name, sample in secondary.items()}
rim_support = set()
for name, pairs in baseline_contacts.items():
    if name.startswith('SM_Brow_'):
        rim_support.update(i for face, _ in pairs for i in faces[face])
locked = wet | rim_support
visible = set(dry)
mobile_contact = {}
full_wet_reseat = structural_orbital_frame or facial_reblock
moving_optics = reseat or full_wet_reseat
deforming_optics = eye_shape_warp or optic_profile
changing_optics = moving_optics or deforming_optics
if moving_optics or eye_shape_warp:
    visible.update(wet)
    locked.difference_update(wet)
    locked.update(rim_support)
    contact_end = 13 if full_wet_reseat or eye_shape_warp else 9
    mobile_contact = {i: side for side, rows in orbits.items() for row in rows for i in row[7:contact_end]}
if optic_profile:
    mobile_contact = {i: side for side, rows in orbits.items() for row in rows for i in row[7:]}
    visible.clear()
if midface:
    # Refit only at the inner and outer attachments of each lid.
    for side, rows in orbits.items():
        xs = [p[row[7]].x for row in rows]
        center, radius = (min(xs)+max(xs))/2, (max(xs)-min(xs))/2
        mobile_contact.update({i: side for row in rows if abs(p[row[7]].x-center) > .80*radius for i in row[7:9]})
    locked.difference_update(mobile_contact.keys() - rim_support)
    visible.update(mobile_contact)
if midface or facial_reblock:
    keys = body.data.shape_keys.key_blocks
    lip_contact = keys['Tarin Vey neutral lip contact']
    lip_seam = {i for i, v in enumerate(lip_contact.data) if (v.co-lip_contact.relative_key.data[i].co).length > 3e-7}
    locked.update(lip_seam)
if contacting_lids or tapered_aperture or canthal_overlap:
    last_mobile_rail = 11 if tapered_aperture else 9
    mobile_contact = {i: side for side, rows in orbits.items() for row in rows for i in row[7:last_mobile_rail]}
    locked.difference_update(mobile_contact.keys() - rim_support)
    visible.update(mobile_contact)
if (midface or changing_optics or muzzle or contacting_lids or bridge_flanks or lower_orbit_flow or
        upper_orbit_form or outer_orbit_fan or lid_junction_form or tapered_aperture or lacrimal_transition or lamella or brow_transition or canthal_overlap or surface_fairing):
    for name, (_, _, _, _, tree) in secondary.items():
        if not name.startswith('SM_Brow_'):
            continue
        for i, pos in enumerate(p):
            if not (1.663 <= pos.z <= 1.694 and pos.y < -.034 and abs(pos.x) < .063):
                continue
            nearest, _, _, distance = tree.find_nearest(pos, .0018)
            if nearest is not None and distance <= .0018:
                rim_support.add(i)
    locked.update(rim_support)

view_directions = [Vector((dx, 1., 0.)).normalized() for dx in (0., -.40, .40)]
oral = set()
canthal_corners = {}
if mandibular_turn:
    visible.clear()
    locked.update(dry)
    for name, pairs in baseline_contacts.items():
        if name.startswith('SM_Ear_'):
            locked.update(i for f, _ in pairs for i in faces[f])
    view_directions.extend((Vector((-1., 0., 0.)), Vector((1., 0., 0.))))
if structural_orbital_frame or lid_junction_form:
    visible.intersection_update(wet | {i for i in dry if
        .015 < abs(p[i].x) < .066 and -.104 < p[i].y < -.022 and 1.613 < p[i].z < 1.698})
if outer_orbit_fan:
    locked.update(i for rows in orbits.values() for row in rows for i in row[2:])
    if outer_mirror_guide:
        locked.update(i for i, point in enumerate(p) if point.x < 0.)
    visible.clear()
if lower_orbit_flow or upper_orbit_form:
    for side, rows in orbits.items():
        anchors = [p[row[7]] for row in rows]
        a, b = min(anchors, key=lambda q: q.x), max(anchors, key=lambda q: q.x)
        canthal_corners[side] = a, b
        for row in rows:
            q = p[row[7]]
            level = a.z + (q.x-a.x)*(b.z-a.z)/(b.x-a.x)
            if (q.z > level) != upper_orbit_form or q.z == level:
                locked.update(row[:7])
    visible.clear()
fairing_regions = {}
if surface_fairing:
    visible.clear()
    first_fixed_rail = 3 if expanded_fairing else 1
    locked.update(i for rows in orbits.values() for row in rows for i in row[first_fixed_rail:])
    for label, pair in {'outer_lower_left': (10447, 5116), 'outer_upper_right': (11404, 5786),
                        'nasal_right': (11352, 5772)}.items():
        edge = tuple(sorted(face_sets[pair[0]] & face_sets[pair[1]]))
        assert len(edge) == 2, (label, pair, edge)
        core = face_sets[pair[0]] | face_sets[pair[1]]
        around = core | {j for i in core for j in adjacency[i]}
        region = around | {j for i in around for j in adjacency[i]}
        center = (p[edge[0]] + p[edge[1]]) * .5
        region = {i for i in region if (p[i]-center).length <= .0095} - locked
        assert len(region) >= 5 and not region.intersection(visible)
        fairing_regions[label] = {'edge': edge, 'faces': pair, 'neighborhood': sorted(region)}
        visible.update(region)
if lacrimal_transition or brow_transition:
    visible.clear()
if brow_transition:
    for rows in orbits.values():
        anchors = [p[row[7]] for row in rows]
        start, end = min(anchors, key=lambda q: q.x), max(anchors, key=lambda q: q.x)
        for row, q in zip(rows, anchors, strict=True):
            chord = start.z + (q.x-start.x) * (end.z-start.z) / (end.x-start.x)
            locked.update(row[4:] if q.z > chord else row)
    for name, pairs in baseline_contacts.items():
        if name.startswith('SM_Hair_'):
            locked.update(i for f, _ in pairs for i in faces[f])
if muzzle or bridge_flanks:
    locked.update(dry)
    visible.clear()
for i, pos in enumerate(p):
    x, y, z = pos
    if brow_transition:
        in_scope = .006 < abs(x) < .064 and -.111 < y < -.020 and 1.658 < z < 1.710
    elif facial_reblock:
        in_scope = abs(x) < .065 and -.112 < y < -.018 and 1.552 < z < 1.695
        if in_scope and abs(x) <= .028 and y < -.048 and 1.568 < z < 1.608:
            oral.add(i)
    elif lacrimal_transition:
        in_scope = .009 < abs(x) < .032 and -.091 < y < -.037 and 1.638 < z < 1.676
    elif mandibular_turn:
        in_scope = .026 < abs(x) < .073 and -.058 < y < .025 and 1.544 < z < 1.612
    elif structural_orbital_frame or lid_junction_form:
        in_scope = .015 < abs(x) < .066 and -.104 < y < -.022 and 1.613 < z < 1.698
    elif outer_orbit_fan:
        center = Vector((.04566 if x > 0 else -.04566, -.05727, 1.64098))
        in_scope = (pos-center).length < .009
    elif lower_orbit_flow or upper_orbit_form:
        a, b = canthal_corners['L' if x > 0 else 'R']
        fraction = min(1., max(0., (x-a.x)/(b.x-a.x)))
        canthal_level = a.z + fraction*(b.z-a.z)
        in_scope = .018 < abs(x) < .061 and 1.629 < z < min(1.664, canthal_level+.003) and y < -.025
        if upper_orbit_form:
            in_scope = .014 < abs(x) < .063 and canthal_level < z < 1.687 and -.111 < y < -.021
    elif bridge_flanks:
        in_scope = .002 < abs(x) < .019 and 1.640 < z < 1.674 and y < -.050
    elif muzzle:
        in_scope = abs(x) <= .059 and -.112 < y < -.018 and 1.550 < z < 1.663
        if in_scope and abs(x) <= .025 and y < -.046 and 1.572 < z < 1.596:
            oral.add(i)
        if in_scope and ((abs(x) < .020 and z < 1.557) or
                         (.008 < abs(x) < .021 and y < -.063 and 1.608 < z < 1.623)):
            locked.add(i)
    elif midface:
        in_scope = abs(x) <= .063 and -.109 < y < -.016 and 1.572 < z < 1.682
    else:
        in_scope = .010 <= abs(x) <= .063 and -.109 < y < -.016 and 1.620 < z < 1.682
    if tapered_aperture or lamella or deforming_optics or canthal_overlap or surface_fairing or not in_scope:
        continue
    if not (midface or facial_reblock or muzzle or bridge_flanks or lower_orbit_flow or upper_orbit_form or outer_orbit_fan or
            structural_orbital_frame or lid_junction_form or lacrimal_transition or brow_transition) and abs(x) < .016 and y < -.071:
        locked.add(i)
        continue
    if (lacrimal_transition or facial_reblock) and i in dry:
        visible.add(i)
        continue
    for ray in view_directions:
        hit, _, _, _ = original_tree.ray_cast(pos - ray*.197, ray, .285)
        if hit is not None and (pos-hit).length < .00105:
            visible.add(i)
            break
if muzzle or facial_reblock:
    visible.update(oral)
    oral.difference_update(locked)
    scope_measurements = {'oral': len(oral)}
    for side, sign in (('L', 1.), ('R', -1.)):
        scope_measurements['malar_' + side] = sum(.026 < sign*p[i].x < .055 and 1.609 < p[i].z < 1.641
                                                   for i in visible-locked)
    scope_measurements['dorsum'] = sum(abs(p[i].x) < .015 and 1.635 < p[i].z < 1.657 for i in visible-locked)
    assert all(scope_measurements.values()), scope_measurements
elif bridge_flanks:
    scope_measurements = {'bridge_flank_vertices': len(visible-locked)}
    assert visible-locked
elif surface_fairing:
    scope_measurements = {label: len(row['neighborhood']) for label, row in fairing_regions.items()}
elif canthal_overlap:
    scope_measurements = {'editable_dry_vertices': len(visible & dry - locked),
                          'editable_wet_vertices': len(mobile_contact.keys()-locked)}
    assert all(scope_measurements.values())
elif brow_transition:
    scope_measurements = {'registered_editable_support': len((visible-locked) & dry),
                          'adjacent_editable_skin': len((visible-locked) - dry)}
    assert all(scope_measurements.values())
elif optic_profile:
    scope_measurements = {'fixed_wet_vertices': len(mobile_contact)}
    assert not visible and set(mobile_contact) == wet and wet <= locked
elif eye_shape_warp:
    scope_measurements = {'registered_editable_lid': len(visible-locked), 'wet_vertices': len(wet)}
    assert wet <= visible-locked and visible == (wet | dry)
elif lamella:
    scope_measurements = {'registered_editable_lid': len(visible-locked)}
    assert len(visible-locked) >= 700 and visible <= dry
elif lacrimal_transition:
    scope_measurements = {'registered_dry': len((visible-locked) & dry),
                          'visible_support': len((visible-locked) - dry)}
    assert all(scope_measurements.values()), scope_measurements
elif mandibular_turn:
    scope_measurements = {'mandibular_skin_vertices': len(visible-locked)}
    assert visible-locked
elif lower_orbit_flow or upper_orbit_form:
    key_name = 'upper_orbit_vertices' if upper_orbit_form else 'lower_orbit_vertices'
    scope_measurements = {key_name: len(visible-locked)}
    assert visible-locked
elif outer_orbit_fan:
    scope_measurements = {'outer_orbit_vertices': len(visible-locked)}
    assert {10226, 9530, 11043} <= visible-locked
else:
    scope_measurements = {}
    assert len(visible-locked) >= 800

focus = bc.face_focus_boxes(scene)
detail_focus = {
    'eyes_three_quarter': {'target': [0., -.054, 1.655], 'offset': [.145, -.265, .012], 'lens': 78.},
    'eyes_far_quarter': {'target': [0., -.053, 1.655], 'offset': [-.178, -.231, .008], 'lens': 78.},
}
if midface or muzzle or facial_reblock:
    detail_focus['nose_profile'] = {'target': [0., -.078, 1.637], 'offset': [.31, -.017, .01], 'lens': 83.}
    detail_focus['muzzle_three_quarter'] = {'target': [0., -.068, 1.596], 'offset': [.159, -.267, .012], 'lens': 77.}
if bridge_flanks:
    detail_focus['nose_profile'] = {'target': [0., -.078, 1.637], 'offset': [.31, -.017, .01], 'lens': 83.}
if structural_orbital_frame or lid_junction_form or facial_reblock or lamella or deforming_optics or brow_transition or canthal_overlap or surface_fairing:
    detail_focus['orbital_profile'] = {'target': [.033, -.055, 1.657], 'offset': [.32, -.028, .01], 'lens': 77.}
if mandibular_turn:
    detail_focus['mandible_three_quarter'] = {'target': [0., -.036, 1.574], 'offset': [.226, -.215, .013], 'lens': 77.}
    detail_focus['mandible_profile'] = {'target': [0., -.032, 1.574], 'offset': [.33, -.018, .006], 'lens': 77.}
if muzzle:
    detail_focus['muzzle_profile'] = {'target': [0., -.068, 1.603], 'offset': [.327, -.025, .012], 'lens': 75.}
frame = {'min': [-.537, -.2685, 0.], 'max': [.537, .2685, 1.79],
         'center': [0., 0., .895], 'size': [1.074, .537, 1.79]}
baseline_sight = orbital_sight(original_tree, eye_trees)
baseline_skin_crossings = independent_overlaps(original)
if bridge_flanks or lacrimal_transition:
    metrics, fixed_globe_samples = trace_canthus_occlusion(scene, original, orbits)
    if bridge_flanks:
        assert json.loads(json.dumps(metrics)) == expected_occlusion
if lower_orbit_flow:
    lower_metrics = lower_orbit_sections(scene, original, orbits)
    assert json.loads(json.dumps(lower_metrics)) == expected_lower_orbit_sections
baseline_openings = {side: aperture(p, side) for side in orbits}
assert oral_counts(original_tree) == expected_mouth
signed = {side: {i: signed_clearance(eye_trees[side], p[i])[0] for ring in rows for i in ring[:7]}
          for side, rows in orbits.items()}
baseline_wet = {i: signed_clearance(eye_trees[side], p[i])[0] for i, side in mobile_contact.items()}
old_key_names = tuple(body.data.shape_keys.key_blocks.keys())
expected_key = ('Tarin Vey shaped midface and seated canthi' if reseat or muzzle else
                'Tarin Vey rounded eyelid wrap' if midface else 'Tarin Vey neutral lip contact')
if lamella or deforming_optics or brow_transition or canthal_overlap or surface_fairing:
    assert old_key_names[-1] == 'Tarin Vey shaped orbits and connected facial planes' and len(old_key_names) == 45
    base_snapshot = ear_foundation_snapshot(scene) if save_path else None
elif lid_junction_form:
    assert old_key_names[-1] == 'Tarin Vey continuous orbital frame' and len(old_key_names) == 45
    base_snapshot = ear_foundation_snapshot(scene) if save_path else None
elif contacting_lids or bridge_flanks or lower_orbit_flow or upper_orbit_form or outer_orbit_fan or expected_temple_uv:
    assert old_key_names[-1] == 'Tarin Vey cheek and muzzle planes' and len(old_key_names) == 44
    base_snapshot = ear_foundation_snapshot(scene) if save_path else None
elif muzzle and save_path:
    assert old_key_names[-2:] == (expected_key, 'Tarin Vey concha and ear attachment')
    assert len(old_key_names) == 43
    base_snapshot = ear_foundation_snapshot(scene)
else:
    assert old_key_names[-1] == expected_key
    assert len(old_key_names) == (42 if reseat or muzzle else 41 if midface else 40)
    base_snapshot = oral_foundation_snapshot(scene) if save_path else None
def skin_finish_snapshot(scene, expected_skin_finish):
    mesh = scene.objects['SM_BaseBody'].data
    material = mesh.materials[mesh.polygons[257].material_index]
    node = material.node_tree.nodes['Principled BSDF']
    return {
        'principled': {name: node.inputs[name].default_value for name in expected_skin_finish['principled']},
        'material': material.name,
        'material_links': sorted([link.from_node.name, link.from_socket.identifier, link.to_node.name, link.to_socket.identifier]
                                 for link in material.node_tree.links),
    }


if expected_skin_finish:
    expected_shader = {'principled': expected_skin_finish['principled'],
                       'material': expected_skin_finish['material']['material'],
                       'material_links': expected_skin_finish['material']['material_links']}
    assert skin_finish_snapshot(scene, expected_skin_finish) == expected_shader
basis = body.data.shape_keys.reference_key
key = body.shape_key_add(name='Temporary Tarin lid recovery test', from_mix=False)
key.relative_key = basis
key.value = 1.
inverse = body.matrix_world.to_3x3().inverted()

def evaluate(moves):
    zero = Vector()
    converted = {i: inverse @ d for i, d in moves.items()}
    for i, vertex in enumerate(key.data):
        vertex.co = basis.data[i].co + converted.get(i, zero)
    body.update_tag(refresh={'DATA'})
    bpy.context.view_layer.update()
    return measure_mesh(body)

def render_views(label):
    renders = []
    for mode in ('clay', 'lookdev'):
        renders.extend(bt.render_standard_views(
            scene, render_dir, f'{label}_{mode}', views=list(focus), res=(480, 600), samples=12,
            focus_boxes=focus, use_gpu=True, mode=mode, verify_framing=True, comparison_bounds=frame,
        )['renders'])
    renders.extend(bt.render_standard_views(
        scene, render_dir, f'{label}_detail', views=list(detail_focus), res=(672, 624), samples=12,
        focus_boxes=detail_focus, use_gpu=True, mode='clay', verify_framing=True, comparison_bounds=frame,
    )['renders'])
    for image in renders:
        image['sha256'] = sha256(Path(image['path']).read_bytes()).hexdigest()
    return renders

def midface_stations(tree):
    stations = (
        ('nasal_tip', 0., 1626.), ('supratip', 0., 1634.), ('lower_bridge', 0., 1641.),
        ('mid_bridge', 0., 1648.), ('root', 0., 1659.),
        ('alar_L', 15., 1624.), ('alar_R', -15., 1624.),
        ('lower_orbital_L', 28., 1645.), ('lower_orbital_R', -28., 1645.),
        ('upper_lip', 6., 1587.), ('mouth_corner_L', 17., 1583.), ('mouth_corner_R', -17., 1583.),
    )
    if muzzle or facial_reblock:
        stations += (
            ('lower_lip_peak', 0., 1578.), ('upper_lip_peak', 0., 1584.), ('above_chin', 0., 1564.),
            ('chin_landmark', 0., 1554.), ('cheek_bone_L', 42., 1630.), ('cheek_bone_R', -42., 1630.),
            ('lower_cheek_L', 36., 1601.), ('lower_cheek_R', -36., 1601.),
        )
    result = {}
    forward = Vector((0., 1., 0.))
    for name, x, z in stations:
        hit, _, _, _ = tree.ray_cast(Vector((x*.001, -.25, z*.001)), forward, .28)
        if hit is not None:
            result[name] = hit.y*1000.
    return result

baseline_stations = midface_stations(original_tree) if midface or muzzle or facial_reblock else {}

def retain_lower_lid_projection(authored, setback):
    revised = dict(authored)
    reduced = {}
    cap = {3: .87, 4: .86, 5: .94, 6: 1.0}
    for rows in orbits.values():
        end_at_min_x = min((p[row[7]] for row in rows), key=lambda q: q.x)
        end_at_max_x = max((p[row[7]] for row in rows), key=lambda q: q.x)
        for row in rows:
            point = p[row[7]]
            fraction = (point.x-end_at_min_x.x)/(end_at_max_x.x-end_at_min_x.x)
            level = end_at_min_x.z + fraction*(end_at_max_x.z-end_at_min_x.z)
            weight = min(1., max(0., (level-point.z)/.0032))
            weight = weight*weight*(3.-2.*weight)
            for rail, scale in cap.items():
                index = row[rail]
                if index not in authored:
                    continue
                delta = Vector(authored[index])
                correction = max(0., delta.y-setback*scale)*weight
                if correction > 1e-6:
                    delta.y -= correction
                    revised[index] = delta
                    reduced[index] = correction*1000.
    return revised, reduced

def lid_profile_deltas(moved):
    stats = {}
    for side, rows in orbits.items():
        low_x = min((p[row[7]] for row in rows), key=lambda pos: pos.x)
        high_x = max((p[row[7]] for row in rows), key=lambda pos: pos.x)
        arcs = {'upper': [], 'lower': []}
        for row in rows:
            point = p[row[7]]
            fraction = (point.x-low_x.x)/(high_x.x-low_x.x)
            if .25 <= fraction <= .75:
                level = low_x.z + fraction*(high_x.z-low_x.z)
                arcs['upper' if point.z > level else 'lower'].append(row)
        side_stats = {}
        for arc, sections in arcs.items():
            assert sections
            side_stats[arc] = {
                'dry_depth_by_rail_mm': {
                    rail: sum((moved[row[rail]].y-p[row[rail]].y)*1000. for row in sections)/len(sections)
                    for rail in range(3, 7)
                },
                'wet_height_mm': sum((moved[row[7]].z-p[row[7]].z)*1000. for row in sections)/len(sections),
            }
        stats[side] = side_stats
    return stats

def canthal_opening_profiles(points):
    result = {}
    for side, rows in orbits.items():
        sign = 1. if side == 'L' else -1.
        loop = [(sign * points[row[7]].x, points[row[7]].z) for row in rows]
        edges = list(zip(loop, loop[1:] + loop[:1]))
        inward = min(x for x, _ in loop)
        outward = max(x for x, _ in loop)
        heights = {}
        for fraction in (.10, .20, .50, .80, .90):
            station = inward + fraction * (outward - inward)
            crossings = [z + (other_z-z) * (station-x) / (other_x-x)
                         for (x, z), (other_x, other_z) in edges
                         if min(x, other_x) <= station < max(x, other_x)]
            assert len(crossings) >= 2, (side, fraction)
            heights[fraction] = 1000. * (max(crossings)-min(crossings))
        result[side] = heights
    return result


def globe_signed(side, point):
    return signed_clearance(eye_trees[side], point)[0]

def refit_seated_contact(side, point, dx, dz):
    tree = eye_trees[side]
    target, _ = signed_clearance(tree, point)
    guess = point + Vector((dx, 0., dz))
    # Track the nearby shell sheet, including the posterior part of the lid fold.
    # A pure anterior ray may instead select the opposite sheet of the globe.
    for _ in range(12):
        clearance, normal = signed_clearance(tree, guess)
        error = target - clearance
        if abs(error) < 1.5e-6:
            return guess
        if abs(normal.y) < .055:
            break
        update = max(-.00038, min(.00038, error/normal.y))
        guess.y += update
        if (guess-point).length > .001801:
            break
    return project_contact(side, point, dx, dz)


def orbital_corners_profile(section):
    return {
        side: {row['x_mm']: max(
            (point['change_from_previous_normal_degrees'] or 0.
             for point in row['profile'] if row['first_visible_globe_z_mm'] - point['z_mm'] <= 7),
            default=0.,
        ) for row in rows}
        for side, rows in section.items()
    }

def shared_triangle_turn(sample, edge):
    points, triangles, owners, _, _ = sample
    normals = []
    for vertices, face in zip(triangles, owners):
        if edge.issubset(vertices):
            a, b, c = (points[i] for i in vertices)
            normals.append((face, (b-a).cross(c-a).normalized()))
    if len(normals) != 2:
        return None
    return {'facets': [face for face, _ in normals],
            'angle_degrees': degrees(normals[0][1].angle(normals[1][1]))}

def lateral_jaw_widths(tree):
    samples = {}
    for side, sign in (('L', 1.), ('R', -1.)):
        bank = {}
        for y in (-48, -32, -16, -8, 0, 8, 16):
            for z in (1550, 1554, 1558, 1562, 1570, 1578, 1586, 1594, 1602):
                start = Vector((sign*.15, y*.001, z*.001))
                hit, _, _, _ = tree.ray_cast(start, Vector((-sign, 0., 0.)), .3)
                if hit is not None:
                    bank[f'{y},{z}'] = 1000.*abs(hit.x)
        samples[side] = bank
    return samples

def stabilize_frame_offsets(moves):
    # The broad form remains active outside the skin vertices next to
    # measured intersections and triangles that turned past their source orientation.
    history = []
    scar_names = [name for name in secondary if name.startswith('SM_Brow_')]
    for _ in range(10):
        sample = evaluate(moves)
        reversed_faces = triangle_integrity(sample[0], set(moves))['reversed']
        contacts = {f for name in scar_names
                    for f, _ in component_pairs(sample, secondary[name])-baseline_contacts[name]}
        history.append({'reversed_triangles': len(reversed_faces), 'new_scar_contact_faces': len(contacts)})
        if not reversed_faces and not contacts:
            break
        correction = {}
        groups = (({i for t in reversed_faces for i in t}, .005, .50),
                  ({i for f in contacts for i in faces[f]}, .008, .68))
        for core, radius, reduction in groups:
            seeds = [p[i] for i in core if i in moves and i not in wet]
            if not seeds:
                continue
            for i in moves.keys()-wet:
                d = min((p[i]-seed).length for seed in seeds)
                if d < radius:
                    t = 1.-d/radius
                    damping = 1.-reduction*t*t*(3.-2.*t)
                    correction[i] = min(damping, correction.get(i, 1.))
        if not correction:
            break
        quantized = {i: Vector(round(value*correction.get(i, 1.)*1e6)*1e-6 for value in delta)
                     for i, delta in moves.items()}
        moves = {i: delta for i, delta in quantized.items() if delta.length >= 1e-6}
    return moves, history

if outer_orbit_fan:
    seam_edges = {'L': {10226, 9530}}
    seam_edges['R'] = {min(visible, key=lambda j: (p[j]-Vector((-p[i].x, p[i].y, p[i].z))).length_squared)
                       for i in seam_edges['L']}
    source_turns = {side: shared_triangle_turn(original, edge) for side, edge in seam_edges.items()}
    assert set(source_turns['L']['facets']) == {10447, 5116}
    assert source_turns['L']['angle_degrees'] > 55.
    if outer_evaluated_donor:
        quad_owners = {'L': 5116, 'R': 5954}
        evaluated_hinge_corners = {}
        for side, edge in seam_edges.items():
            face = quad_owners[side]
            matches = [set(t)-edge for t, owner in zip(tri, owners) if owner == face and edge <= set(t)]
            assert len(matches) == 1 and len(matches[0]) == 1
            evaluated_hinge_corners[face] = matches[0].pop()
        assert source_turns['R']['angle_degrees'] < 7.

def fair_reblock_offsets(moves, control=None):
    history = []
    for _ in range(12):
        sample = evaluate(moves)
        new_pairs = independent_overlaps(sample) - baseline_skin_crossings
        faults = triangle_integrity(sample[0], set(moves))
        bent = faults['reversed'] + faults['collapsed']
        history.append({
            'skin_crossings': sorted(new_pairs),
            'inverted_or_collapsed_triangles': len(bent),
        })
        if not new_pairs and not bent:
            break
        core = {i for pair in new_pairs for f in pair for i in faces[f]}
        core.update(i for triangle in bent for i in triangle)
        mobile = moves.keys() - wet
        if control is not None:
            mobile = {i for i in mobile if i not in dry and (moves[i] - control[i]).length > 1e-6}
        center = core & mobile
        if not center:
            break
        ring = {j for i in center for j in adjacency[i]} & mobile
        for region, amount in ((ring - center, .88), (center, .52)):
            for i in region:
                if control is None:
                    moves[i] *= amount
                else:
                    moves[i] = control[i].lerp(moves[i], amount)
    return {i: Vector(round(value * 1e6) * 1e-6 for value in delta)
            for i, delta in moves.items() if delta.length > 1e-6}, history


def checked_warp(side, point, amount):
    bounds = optical_patches[side]['iris_rect']
    delta = Vector(tarin_eye_shape_offset(side, point, bounds, amount)) if amount else Vector()
    assert all(map(isfinite, delta))
    assert abs(delta.x) <= .002301 and abs(delta.z) <= .000901 and abs(delta.y) < 1e-8
    if bounds[0] <= point.x <= bounds[1] and bounds[2] <= point.z <= bounds[3]:
        assert delta.length < 1e-8
    return delta


def warped_lid_offsets(amount):
    falloff = (0., .03, .13, .30, .48, .69, .88, 1., 1., 1., 1., 1., 1.)
    return {i: checked_warp(side, p[i], amount) * falloff[rail]
            for side, rows in orbits.items() for row in rows for rail, i in enumerate(row)
            if i in visible-locked and falloff[rail]}


def iris_texture_faces(obj):
    mesh = obj.data
    material = obj.material_slots[0].material
    image_node = material.node_tree.nodes['Principled BSDF'].inputs['Base Color'].links[0].from_node
    image = image_node.image
    assert image.name == 'Tarin_Painted_Amber' and tuple(image.size) == (128, 128) and image.packed_file
    assert not image_node.inputs['Vector'].is_linked and mesh.uv_layers.active.name == 'UVMap'
    uv = mesh.uv_layers.active.data
    width, height = .036, .020
    radius = .00574 + hypot(width, height) / 128.
    protected = set()
    for face in mesh.polygons:
        coords = [((uv[i].uv.x-.5) * width, (uv[i].uv.y-.5) * height) for i in face.loop_indices]
        nearest = []
        for axis in (0, 1):
            low, high = min(q[axis] for q in coords), max(q[axis] for q in coords)
            nearest.append(max(low, -high, 0.))
        if hypot(*nearest) <= radius:
            protected.update(face.vertices)
    assert protected
    return protected, image


optical_patches = {}
if deforming_optics:
    for side, obj in eyes.items():
        mesh = obj.data
        points = secondary[obj.name][0]
        assert len(points) == len(mesh.vertices)
        protected, image = iris_texture_faces(obj)
        xmin, xmax = min(points[i].x for i in protected), max(points[i].x for i in protected)
        zmin, zmax = min(points[i].z for i in protected), max(points[i].z for i in protected)
        assert 0.003 < xmax-xmin < 0.016 and .003 < zmax-zmin < .016
        original_basis = obj.data.shape_keys is None
        if original_basis:
            obj.shape_key_add(name='Basis', from_mix=False)
        eye_basis = obj.data.shape_keys.reference_key
        eye_key = obj.shape_key_add(name='Temporary Tarin coupled eye-shape test', from_mix=False)
        eye_key.relative_key = eye_basis
        eye_key.value = 1.
        optical_patches[side] = {
            'iris_rect': (xmin, xmax, zmin, zmax), 'protected_ids': sorted(protected), 'basis_added': original_basis,
            'basis': eye_basis, 'shape_key': eye_key,
            'packed_texture': image, 'packed_texture_sha256': sha256(image.packed_file.data).hexdigest(),
            'uv_sha256': sha256(repr([tuple(x.uv) for x in mesh.uv_layers.active.data]).encode()).hexdigest(),
        }


def projected_aperture_clearance(side, point):
    boundary = [p[row[7]] for row in orbits[side]]
    smallest_squared = float('inf')
    inside = False
    for a, b in zip(boundary, boundary[1:] + boundary[:1]):
        lx, lz = b.x-a.x, b.z-a.z
        point_x, point_z = point.x-a.x, point.z-a.z
        t = max(0., min(1., (point_x*lx+point_z*lz)/(lx*lx+lz*lz)))
        smallest_squared = min(smallest_squared, (point_x-t*lx)**2+(point_z-t*lz)**2)
        if (a.z > point.z) != (b.z > point.z) and point.x < a.x + lx * (point.z-a.z)/lz:
            inside = not inside
    distance = smallest_squared ** .5
    return distance if inside else -distance


def checked_optic_profile(side, point, amount):
    clearance = projected_aperture_clearance(side, point)
    shift = tarin_optic_profile_offset(side, point, clearance, amount) if amount else 0.
    assert isfinite(shift) and 0. <= shift <= .002601
    if clearance <= .0005 or point.y >= -.040:
        assert shift < 1e-8, (point, clearance, shift)
    return Vector((0., shift, 0.))


def apply_optic_warp(amount):
    diagnostics = {}
    for side, obj in eyes.items():
        patch = optical_patches[side]
        native = secondary[obj.name]
        to_local = obj.matrix_world.to_3x3().inverted()
        move_eye = checked_optic_profile if optic_profile else checked_warp
        shifts = [move_eye(side, q, amount) for q in native[0]]
        for i, d in enumerate(shifts):
            patch['shape_key'].data[i].co = patch['basis'].data[i].co + to_local @ d
        obj.update_tag(refresh={'DATA'})
        bpy.context.view_layer.update()
        actual = measure_mesh(obj)
        assert tuple(slot.material for slot in obj.material_slots) == eye_materials[side]
        assert sha256(patch['packed_texture'].packed_file.data).hexdigest() == patch['packed_texture_sha256']
        assert sha256(repr([tuple(x.uv) for x in obj.data.uv_layers.active.data]).encode()).hexdigest() == patch['uv_sha256']
        assert actual[3] == native[3] and obj.matrix_world == eye_origins[side]
        max_error = max((old + shift - q).length for old, shift, q in zip(native[0], shifts, actual[0], strict=True))
        protected_differences = [actual[0][i]-native[0][i] for i in patch['protected_ids']]
        support_error = max(hypot(v.x, v.z) if optic_profile else v.length for v in protected_differences)
        assert max(max_error, support_error) < 7e-7
        if optic_profile:
            for a, b, c in native[1]:
                old = (native[0][b]-native[0][a]).cross(native[0][c]-native[0][a])
                new = (actual[0][b]-actual[0][a]).cross(actual[0][c]-actual[0][a])
                assert old.dot(new) > 0. and new.length > .1*old.length
        diagnostics[side] = {
            'translated_mesh': actual,
            'iris_rect_mm': [value * 1000. for value in patch['iris_rect']],
            'protected_vertex_count': len(patch['protected_ids']),
            'packed_texture_sha256': patch['packed_texture_sha256'], 'uv_sha256': patch['uv_sha256'],
            'maximum_iris_vertex_drift_mm': support_error * 1000.,
            'iris_drift_axes': 'XZ projection' if optic_profile else 'XYZ',
            'maximum_posterior_delta_mm': max(d.y * 1000. for d in shifts),
            'front_pole_y_delta_mm': 1000. * (min(q.y for q in actual[0])-min(q.y for q in native[0])),
            'maximum_pair_mapping_error_mm': max_error * 1000.,
            'maximum_xz_change_mm': [max(abs(d[axis])*1000. for d in shifts) for axis in (0, 2)],
        }
    return diagnostics


def region_triangle_turns(sample, membership):
    coords, triangles, _, _, _ = sample
    normals = defaultdict(list)
    for a, b, c in triangles:
        if not {a, b, c}.intersection(membership):
            continue
        normal = (coords[b]-coords[a]).cross(coords[c]-coords[a])
        if normal.length <= 1e-11:
            continue
        normal.normalize()
        for i, j in ((a, b), (b, c), (c, a)):
            if i in membership or j in membership:
                normals[tuple(sorted((i, j)))].append(normal)
    return {edge: degrees(values[0].angle(values[1])) for edge, values in normals.items() if len(values) == 2}


if surface_fairing:
    original_neighborhood_turns = region_triangle_turns(original, visible-locked)
    source_hinges = {label: shared_triangle_turn(original, set(row['edge']))
                     for label, row in fairing_regions.items()}
    assert all(set(source_hinges[label]['facets']) == set(row['faces']) for label, row in fairing_regions.items())
    assert all(30. < data['angle_degrees'] < 48. for data in source_hinges.values())


def trial(label, amount):
    setback = amount if reseat else 0.
    if save_path:
        moves = {int(i): Vector(delta)*1e-6 for i, delta in selected['offsets_world_um'].items()}
        assert set(moves) <= visible-locked
        diagnostics = selected['native_diagnostics']
        if full_wet_reseat:
            setback = selected['setback_mm']*.001
    elif balance_reblock:
        control = {int(i): Vector(v) * 1e-6 for i, v in balanced_base['offsets_world_um'].items()}
        moves, diagnostics = dict(control), {}
        setback = balanced_base['setback_mm'] * .001
        if amount:
            moves, diagnostics = rebalance_tarin_cheek_and_muzzle(
                dict(enumerate(p)), control, orbits, wet, locked, amount,
            )
            assert set(moves) == set(control)
            assert all((Vector(v) - control[i]).length < 7e-9 for i, v in moves.items() if i in wet or i in dry)
            assert all(Vector(v).length <= control[i].length + 1e-9 for i, v in moves.items())
            assert all(Vector(v).cross(control[i]).length < 1e-10 for i, v in moves.items())
            assert all(Vector(v).dot(control[i]) > -1e-11 for i, v in moves.items())
            assert any((Vector(v) - control[i]).length > 1e-5 for i, v in moves.items())
            if fair_balanced:
                moves, history = fair_reblock_offsets(moves, control)
                diagnostics['localized_overlap_fairing'] = history
            moves = {i: Vector(round(value * 1e6) * 1e-6 for value in delta)
                     for i, delta in moves.items() if delta.length > 1e-6}
    elif optic_profile:
        moves, diagnostics = {}, {}
    elif eye_shape_warp:
        moves, diagnostics = warped_lid_offsets(amount), {}
        moves = {i: Vector(round(v * 1e6) * 1e-6 for v in d) for i, d in moves.items() if d.length >= 1e-6}
    elif amount:
        if lid_junction_form:
            authored, diagnostics = plan_c140_lid_junction(
                dict(enumerate(p)), orbits, adjacency, visible-locked, locked, globe_signed, amount,
            )
        elif facial_reblock:
            authored, setback, diagnostics = plan_c140_reblock_face(
                dict(enumerate(p)), orbits, adjacency, visible-locked, locked, oral, globe_signed, amount,
            )
            assert isfinite(setback) and 0. <= setback <= .002500001
            setback = round(setback * 1e6) * 1e-6
            expected_delta = Vector((0., setback, 0.))
            assert all((Vector(authored.get(i, Vector()))-expected_delta).length < 5.1e-7 for i in wet)
        elif surface_fairing:
            authored, diagnostics = plan_tarin_surface_fairing(
                dict(enumerate(p)), dict(enumerate(faces)), list(zip(tri, owners, strict=True)),
                adjacency, fairing_regions, visible-locked, locked, amount,
            )
        elif canthal_overlap:
            authored, diagnostics = plan_tarin_canthal_overlap(
                dict(enumerate(p)), orbits, adjacency, visible-locked, locked,
                refit_seated_contact, globe_signed, amount,
            )
        elif brow_transition:
            authored, diagnostics = plan_tarin_brow_transition(
                dict(enumerate(p)), orbits, adjacency, visible-locked, locked, amount,
            )
        elif lamella:
            authored, diagnostics = plan_tarin_lamella(
                dict(enumerate(p)), orbits, adjacency, visible-locked, locked, globe_signed, amount,
            )
        elif lacrimal_transition:
            authored, diagnostics = plan_c140_lacrimal_transition(
                dict(enumerate(p)), orbits, adjacency, visible-locked, locked, globe_signed, amount,
            )
        elif mandibular_turn:
            authored, diagnostics = plan_c140_mandibular_turn(dict(enumerate(p)), adjacency, visible-locked, locked, amount)
        elif structural_orbital_frame:
            authored, setback, diagnostics = plan_c140_orbital_frame(
                dict(enumerate(p)), orbits, adjacency, visible-locked, locked, globe_signed, amount,
            )
            assert isfinite(setback) and 0. <= setback <= .001600001
            expected_delta = Vector((0., setback, 0.))
            assert all((Vector(authored.get(i, Vector()))-expected_delta).length < 7e-9 for i in wet)
        elif outer_orbit_fan:
            authored, diagnostics = plan_c140_outer_orbit(
                dict(enumerate(p)), dict(enumerate(faces)), adjacency, visible, locked, amount,
            )
        elif upper_orbit_form:
            authored, diagnostics = plan_c140_upper_orbit(
                dict(enumerate(p)), orbits, adjacency, visible, locked, globe_signed, amount,
            )
        elif lower_orbit_flow:
            authored, diagnostics = plan_c140_lower_orbit_flow(
                dict(enumerate(p)), orbits, adjacency, visible, locked, globe_signed, amount,
            )
        elif bridge_flanks:
            authored, diagnostics = plan_c140_bridge_flanks(dict(enumerate(p)), adjacency, visible, locked, amount)
        elif tapered_aperture:
            authored, diagnostics = plan_c140_tapered_aperture(
                dict(enumerate(p)), orbits, adjacency, visible-locked, locked,
                refit_seated_contact if seated_contact_refit else project_contact, globe_signed, amount,
            )
        elif contacting_lids:
            authored, diagnostics = plan_refined_contacting_lids(
                dict(enumerate(p)), orbits, adjacency, visible, locked, project_contact, amount,
            )
        elif muzzle:
            authored, diagnostics = plan_c140_muzzle_planes(
                dict(enumerate(p)), adjacency, visible, locked, oral, amount,
            )
        elif midface:
            authored, diagnostics = plan_c140_midface(
                dict(enumerate(p)), orbits, adjacency, visible, locked, project_contact, amount,
            )
        elif reseat:
            authored, diagnostics = plan_c140_reseat(dict(enumerate(p)), orbits, adjacency, visible, locked, amount)
            offset = Vector((0., amount, 0.))
            assert all((Vector(authored.get(i, Vector()))-offset).length < 6e-8 for i in mobile_contact)
            if retain_lower_lid:
                authored, reduced = retain_lower_lid_projection(authored, amount)
                diagnostics['lower_lid_recession_recovered_mm'] = reduced
        else:
            authored, diagnostics = plan_c140_lid_form(dict(enumerate(p)), orbits, visible, locked, adjacency, amount)
        assert isinstance(authored, dict) and isinstance(diagnostics, dict)
        assert (authored or outer_orbit_fan or structural_orbital_frame or mandibular_turn or lid_junction_form
                or tapered_aperture or lacrimal_transition or facial_reblock or lamella or brow_transition or canthal_overlap or surface_fairing), diagnostics
        assert set(authored) <= visible-locked
        bound = (.003601 if lid_junction_form else .004201 if mandibular_turn else .007001 if full_wet_reseat else .005501 if brow_transition else
                 .002101 if outer_orbit_fan else .002801 if bridge_flanks else
                 .004801 if contacting_lids or lower_orbit_flow or upper_orbit_form else
                 .005501 if reseat else .005001 if midface or muzzle else .004201)
        assert all(Vector(v).length <= bound and all(map(isfinite, v)) for v in authored.values())
        if facial_reblock:
            assert all(hypot(v[0], v[2]) <= .003001 for v in authored.values() if v is not None)
        if surface_fairing:
            assert all(Vector(v).length <= .002201 for v in authored.values())
        if canthal_overlap:
            assert all(Vector(v).length <= (.001851 if i in mobile_contact else .003501)
                       for i, v in authored.items())
        if brow_transition:
            assert all(hypot(v[0], v[2]) <= .000901 for v in authored.values())
        if lamella:
            assert all(Vector(v).length <= .003101 and hypot(v[0], v[2]) <= .001501 for v in authored.values())
        if lacrimal_transition:
            assert all(Vector(v).length <= .002901 and hypot(v[0], v[2]) <= .001001 for v in authored.values())
        if bridge_flanks:
            assert all(hypot(v[0], v[2]) <= .000351 for v in authored.values())
        if lower_orbit_flow:
            assert all(hypot(v[0], v[2]) <= .001201 for v in authored.values())
        if upper_orbit_form:
            assert all(hypot(v[0], v[2]) <= .001801 for v in authored.values())
        if structural_orbital_frame:
            assert all(hypot(v[0], v[2]) <= .002801 for v in authored.values())
        if mandibular_turn:
            assert all(abs(v[2]) <= 1e-8 for v in authored.values())
        if tapered_aperture:
            assert all(Vector(v).length <= .003801 for v in authored.values())
            assert all(Vector(v).length <= .001801 and hypot(v[0], v[2]) <= .001651
                       for i, v in authored.items() if i in mobile_contact)
        if lid_junction_form:
            assert all(hypot(v[0], v[2]) <= .001001 for v in authored.values())
        if outer_orbit_fan:
            assert all(hypot(v[0], v[2]) <= .000801 for v in authored.values())
        if muzzle:
            assert all(hypot(delta[0], delta[2]) < 1e-7 for i, delta in authored.items()
                       if ((abs(p[i].x) < .027 and 1.572 < p[i].z < 1.607)
                           or (abs(p[i].x) < .022 and 1.607 <= p[i].z < 1.663)))
        moves = {i: Vector(round(v*1e6)*1e-6 for v in offset) for i, offset in authored.items()
                 if Vector(offset).length >= 1e-6}
    else:
        moves, diagnostics = {}, {}
    if stabilize_orbital_frame and amount and not save_path:
        moves, recovery = stabilize_frame_offsets(moves)
        diagnostics['stabilization_by_iteration'] = recovery
    if fair_reblock and amount and not save_path and not balance_reblock:
        moves, history = fair_reblock_offsets(moves)
        diagnostics['localized_overlap_fairing'] = history
    optical = {}
    if moving_optics:
        delta = Vector((0., setback, 0.))
        for side, obj in eyes.items():
            obj.matrix_world = Matrix.Translation(delta) @ eye_origins[side]
        bpy.context.view_layer.update()
        for side, obj in eyes.items():
            native = secondary[obj.name]
            actual = measure_mesh(obj)
            drift = max((a-(b+delta)).length for a, b in zip(actual[0], native[0], strict=True))
            assert drift <= 7e-7 and actual[3] == native[3]
            assert tuple(slot.material for slot in obj.material_slots) == eye_materials[side]
            optical[side] = {'translated_mesh': actual, 'max_rigid_fit_delta_mm': drift*1000.,
                             'matrix_world': [list(row) for row in obj.matrix_world]}
    if deforming_optics:
        optical = apply_optic_warp(amount)
    trial_eye_trees = {side: data['translated_mesh'][-1] for side, data in optical.items()} if optical else eye_trees
    sample = evaluate(moves)
    moved = sample[0]
    assert sample[3] == faces
    assert all((a-b).length < 7e-7 for i, (a,b) in enumerate(zip(moved,p)) if i not in moves)
    assert all((moved[i]-p[i]).length < 7e-7 for i in locked)
    assert all(bc.evaluated_mesh_fingerprint(scene.objects[name]) == value
               for name, value in other_mesh_facts.items() if not (changing_optics and name.startswith('SM_Eye_Seated_')))
    crossings = sorted(independent_overlaps(sample) - baseline_skin_crossings)
    triangles = triangle_integrity(moved, set(moves))
    component_crossings = {}
    for name, part in secondary.items():
        if changing_optics and name.startswith('SM_Eye_Seated_'):
            part = optical[name.rsplit('_', 1)[1]]['translated_mesh']
        added = component_pairs(sample, part) - baseline_contacts[name]
        if name.startswith('SM_Eye_Seated_'):
            added = {pair for pair in added if face_sets[pair[0]].isdisjoint(wet)}
        if added:
            component_crossings[name] = sorted(added)
    new_penetration = {side: [i for i, previous in values.items()
                             if signed_clearance(trial_eye_trees[side], moved[i])[0] < min(-.00004, previous-.000075)]
                       for side, values in signed.items()}
    sight = orbital_sight(sample[-1], trial_eye_trees)
    sight_ok = all(data['visible_samples'] >= .85*baseline_sight[name]['visible_samples']
                   and (len(data['components']) <= len(baseline_sight[name]['components'])
                        or max(data['components'][1:], default=0) <= 3) for name, data in sight.items())
    if reseat_visibility or contacting_lids or full_wet_reseat:
        # Far-eye visibility changes with orbit depth. Check for continuity in
        # every view and compare projected area in the front and near views.
        far_side = {'L/other_quarter', 'R/quarter'}
        sight_ok = all(
            data['visible_samples'] > 0 and len(data['components']) == 1
            and (name in far_side or data['visible_samples'] >= .85*baseline_sight[name]['visible_samples'])
            for name, data in sight.items()
        )
    aperture_now = {side: aperture(moved, side) for side in orbits}
    lips = oral_counts(sample[-1])
    aperture_ok = aperture_now == baseline_openings
    mouth_ok = lips == expected_mouth
    if fair_reblock:
        seam_drift = max((p[i] - moved[i]).length for i in lip_seam)
        mouth_ok = seam_drift < 7e-7 and all(lips[name]['area_mm2'] <= source['area_mm2']
                                              for name, source in expected_mouth.items())
    contact_errors = {}
    rigid_contact = None
    if midface or contacting_lids:
        aperture_ok = all(
            abs(aperture_now[side][name]-baseline_openings[side][name]) <=
            (.35 if contacting_lids else .45)
            for side in orbits for name in ('width_mm', 'height_mm')
            if not contacting_lids or name == 'width_mm'
        )
        for i, side in mobile_contact.items():
            if i in moves:
                contact_errors[i] = {
                    'tangential_mm': 1000.*hypot(moves[i].x, moves[i].z),
                    'signed_depth_delta_mm': 1000.*abs(signed_clearance(eye_trees[side], moved[i])[0]-baseline_wet[i]),
                }
        contact_limit = 1.501 if contacting_lids else .751
        aperture_ok = aperture_ok and all(r['tangential_mm'] <= contact_limit and r['signed_depth_delta_mm'] <= .03
                                          for r in contact_errors.values())
    if contacting_lids and amount:
        aperture_ok = aperture_ok and all(
            .5 <= baseline_openings[side]['height_mm']-aperture_now[side]['height_mm'] <= 1.45
            for side in orbits
        )
    if midface:
        mouth_ok = all(lips[angle]['area_mm2'] <= old['area_mm2'] + .050001 for angle, old in expected_mouth.items())
    if muzzle:
        mouth_ok = all(lips[angle]['area_mm2'] <= old['area_mm2'] + .050001 for angle, old in expected_mouth.items())
    if tapered_aperture:
        corner_height = canthal_opening_profiles(moved)
        aperture_changes = {
            side: {name: aperture_now[side][name]-baseline_openings[side][name]
                   for name in ('width_mm', 'height_mm', 'tilt_degrees')}
            for side in orbits
        }
        contact_errors = {
            i: 1000.*abs(signed_clearance(eye_trees[side], moved[i])[0]-baseline_wet[i])
            for i, side in mobile_contact.items() if i in moves
        }
        aperture_ok = all(error <= .03 for error in contact_errors.values())
        if amount:
            aperture_ok = aperture_ok and bool(contact_errors) and all(
                (.3 if assess_taper else .45) <= changes['width_mm'] <= 2.15
                and abs(changes['height_mm']) <= .65
                for changes in aperture_changes.values()
            )
        if assess_taper and amount:
            original_corners = canthal_opening_profiles(p)
            aperture_ok = aperture_ok and all(
                original_corners[side][station] - corner_height[side][station] >= .35
                for side in orbits for station in (.1, .9)
            )
    if canthal_overlap:
        contact_errors = {i: 1000.*abs(signed_clearance(eye_trees[side], moved[i])[0]-baseline_wet[i])
                          for i, side in mobile_contact.items() if i in moves}
        aperture_ok = all(value <= .035 for value in contact_errors.values())
        temporal_rise = {}
        for side, rows in orbits.items():
            sign = 1 if side == 'L' else -1
            anchors = [p[row[7]] for row in rows]
            inner = min(anchors, key=lambda q: sign*q.x)
            outer = max(anchors, key=lambda q: sign*q.x)
            dz = []
            for row, q in zip(rows, anchors, strict=True):
                fraction = (q.x-inner.x)/(outer.x-inner.x)
                height = inner.z + fraction*(outer.z-inner.z)
                if .65 <= fraction <= .92 and q.z < height:
                    dz.append((moved[row[7]].z-q.z)*1000.)
            temporal_rise[side] = max(dz)
            if amount:
                aperture_ok = aperture_ok and bool(contact_errors) and (
                    abs(aperture_now[side]['height_mm']-baseline_openings[side]['height_mm']) <= .55
                    and abs(aperture_now[side]['width_mm']-baseline_openings[side]['width_mm']) <= 1.15
                    and .38 <= temporal_rise[side] <= 1.65
                )
    if optic_profile:
        contact_errors = {
            i: 1000.*abs(trial_eye_trees[side].find_nearest(moved[i])[3]
                         - eye_trees[side].find_nearest(p[i])[3])
            for i, side in mobile_contact.items()
        }
        aperture_ok = aperture_ok and max(contact_errors.values()) <= .06
        if amount:
            aperture_ok = aperture_ok and all(row['front_pole_y_delta_mm'] >= .6 for row in optical.values())
    if eye_shape_warp:
        contact_errors = {}
        depth_sign_ok = True
        for i, side in mobile_contact.items():
            current = signed_clearance(trial_eye_trees[side], moved[i])[0]
            contact_errors[i] = abs(current-baseline_wet[i])*1000.
            depth_sign_ok &= abs(baseline_wet[i]) <= .00005 or current * baseline_wet[i] > 0.
        aperture_widths = {side: aperture_now[side]['width_mm']-baseline_openings[side]['width_mm'] for side in orbits}
        aperture_ok = depth_sign_ok and max(contact_errors.values()) < .35
        if amount:
            aperture_ok = aperture_ok and all(
                1.05 <= aperture_widths[side] <= 3.6 and
                abs(aperture_now[side]['height_mm']-baseline_openings[side]['height_mm']) <= .45 for side in orbits
            )
    if moving_optics:
        aperture_ok = all(
            abs(aperture_now[side][name]-baseline_openings[side][name]) < .001
            for side in orbits for name in ('width_mm', 'height_mm', 'tilt_degrees')
        )
        contact_errors = {i: abs(signed_clearance(trial_eye_trees[side], moved[i])[0]-baseline_wet[i])*1000.
                          for i, side in mobile_contact.items()}
        if stabilize_orbital_frame or facial_reblock:
            # A tiny translation can change which triangle is returned from
            # an equal-distance edge. Compare the relative position and nearest distance.
            delta = Vector((0., setback, 0.))
            rigid_contact = {
                'max_coordinate_error_mm': 1000.*max((moved[i]-p[i]-delta).length for i in wet),
                'max_nearest_surface_distance_error_mm': 1000.*max(
                    abs(trial_eye_trees[side].find_nearest(moved[i])[3] - eye_trees[side].find_nearest(p[i])[3])
                    for i, side in mobile_contact.items()),
            }
            aperture_ok = aperture_ok and max(rigid_contact.values()) < .001
        else:
            aperture_ok = aperture_ok and max(contact_errors.values()) < .001
    checks = {
        'contact_and_aperture_within_design' if contacting_lids or tapered_aperture or canthal_overlap else 'wet_aperture_and_globes_preserved': aperture_ok,
        'no_new_detached_or_obscured_globe': sight_ok,
        'preserved_neutral_mouth': mouth_ok,
        'no_new_exterior_overlap': not crossings and not component_crossings,
        'no_new_dry_lid_penetration': not any(new_penetration.values()),
        'no_reversed_or_collapsed_triangles': not triangles['reversed'] and not triangles['collapsed'],
    }
    if surface_fairing:
        tested_turns = region_triangle_turns(sample, visible-locked)
        crease_relocations = [
            (edge, angle, original_neighborhood_turns.get(edge))
            for edge, angle in tested_turns.items()
            if angle > 40. and angle-original_neighborhood_turns.get(edge, 0.) > 12.
        ]
        checks['no_new_sharp_turn_in_local_neighborhood'] = not crease_relocations
    if outer_orbit_fan:
        checks['native_fan_repair_produced_offsets'] = not amount or bool(moves)
    if expected_temple_uv:
        uv = temple_uv_snapshot(scene)
        checks['temple_projection_and_packed_brow_preserved'] = all(
            uv[name] == expected_temple_uv[name] for name in ('uv_layer_sha256', 'packed_image_sha256'))
        ocular_motion = optic_profile and any(row['maximum_posterior_delta_mm'] > 0. for row in optical.values())
        checks['native_sculpt_produced_offsets'] = not amount or bool(set(moves)-wet) or ocular_motion
    result = {'label': label, 'strength': amount, 'technical_pass': all(checks.values()),
              'checks': checks, 'aperture': aperture_now, 'oral_aperture': lips,
              'globe_visibility': sight, 'skin_crossings': crossings, 'component_crossings': component_crossings,
              'new_dry_penetrations': new_penetration, 'triangle_integrity': triangles,
              'offsets_world_um': {i: [round(v*1e6) for v in delta] for i, delta in moves.items()},
              'native_diagnostics': diagnostics}
    if midface or muzzle or facial_reblock:
        stations = midface_stations(sample[-1])
        result.update({'wet_contact': contact_errors, 'stations_y_mm': stations,
                       'station_deltas_y_mm': {name: mm-baseline_stations[name]
                                              for name, mm in stations.items() if name in baseline_stations}})
    if contacting_lids:
        result['wet_contact'] = contact_errors
        result['central_arc_deltas_mm'] = lid_profile_deltas(moved)
        result['aperture_deltas_mm'] = {
            side: {name: aperture_now[side][name] - baseline_openings[side][name]
                   for name in ('width_mm', 'height_mm')}
            for side in orbits
        }
    if tapered_aperture:
        result['wet_contact_depth_delta_mm'] = contact_errors
        result['aperture_deltas_mm'] = aperture_changes
        result['inner_to_outer_arc_heights_mm'] = corner_height
        result['central_arc_deltas_mm'] = lid_profile_deltas(moved)
    if brow_transition:
        result['brow_depth_stations_mm'] = {}
        for side, sign in (('L', 1.), ('R', -1.)):
            stations = {}
            for x_mm in (15, 22, 30, 38, 46, 54):
                for z_mm in (1663, 1667, 1671, 1676, 1681, 1687, 1693, 1699):
                    origin = Vector((sign*x_mm*.001, -.23, z_mm*.001))
                    direction = Vector((0., 1., 0.))
                    old, _, _, _ = original_tree.ray_cast(origin, direction, .23)
                    new, _, _, _ = sample[-1].ray_cast(origin, direction, .23)
                    if old is not None and new is not None:
                        stations[f'{x_mm},{z_mm}'] = (new.y-old.y)*1000.
            result['brow_depth_stations_mm'][side] = stations
        result['number_of_offsets_over_1mm'] = sum(d.length >= .001 for d in moves.values())
    if surface_fairing:
        result['new_sharp_turns'] = crease_relocations
        result['crease_hinge_turns_degrees'] = {}
        for region, layout in fairing_regions.items():
            trial_turn = shared_triangle_turn(sample, set(layout['edge']))
            assert set(trial_turn['facets']) == set(layout['faces'])
            result['crease_hinge_turns_degrees'][region] = {
                'source_degrees': source_hinges[region]['angle_degrees'],
                'trial_degrees': trial_turn['angle_degrees'],
                'edge': layout['edge'],
                'native_region_count': len(layout['neighborhood']),
            }
    if canthal_overlap:
        result['temporal_rise_mm'] = temporal_rise
        result['wet_max_contact_drift_mm'] = max(contact_errors.values(), default=0.)
        result['aperture_deltas_mm'] = {
            side: {name: aperture_now[side][name]-baseline_openings[side][name] for name in ('width_mm', 'height_mm')}
            for side in orbits
        }
    if optic_profile:
        result['wet_max_contact_drift_mm'] = max(contact_errors.values())
        result['front_profile_and_fixed_iris_projection'] = {
            side: {key: value for key, value in row.items() if key != 'translated_mesh'}
            for side, row in optical.items()
        }
    if eye_shape_warp:
        result['aperture_width_gain_mm'] = aperture_widths
        result['wet_max_contact_drift_mm'] = max(contact_errors.values())
        result['eye_shape_and_iris_protection'] = {side: {k: v for k, v in stats.items() if k != 'translated_mesh'}
                                                   for side, stats in optical.items()}
    if lamella:
        lower_arc_profiles = {}
        for side, rows in orbits.items():
            anchors = [p[row[7]] for row in rows]
            x1, x2 = min(q.x for q in anchors), max(q.x for q in anchors)
            mid_z = (max(q.z for q in anchors) + min(q.z for q in anchors)) * .5
            columns = [row for row in rows if x1 + .30*(x2-x1) < p[row[7]].x < x2 - .30*(x2-x1)
                       and p[row[7]].z < mid_z]
            assert columns
            lower_arc_profiles[side] = {
                rail: {'vertical_width_mm': 1000. * sum(moved[row[7]].z-moved[row[rail]].z for row in columns)/len(columns),
                       'forward_depth_mm': 1000. * sum(moved[row[7]].y-moved[row[rail]].y for row in columns)/len(columns)}
                for rail in (4, 5, 6)
            }
        result['central_lower_arc_profiles'] = lower_arc_profiles
        result['central_arc_deltas_mm'] = lid_profile_deltas(moved)
    if lacrimal_transition:
        side_deltas = {side: [delta.y*1000. for i, delta in moves.items() if sign*p[i].x > 0.]
                       for side, sign in (('L', 1), ('R', -1))}
        result['lacrimal_transition'] = {
            side: {'crest_depth_mm': min(values, default=0.), 'basin_depth_mm': max(values, default=0.),
                   'moved_points': len(values)}
            for side, values in side_deltas.items()
        }
    if bridge_flanks or lacrimal_transition:
        occlusion, _ = trace_canthus_occlusion(scene, sample, orbits, fixed_globe_samples)
        result['medial_globe_visibility_delta_samples'] = {
            side: {angle: (r['samples_by_zone']['medial']['visible'] -
                           metrics[side]['profiles'][angle]['samples_by_zone']['medial']['visible'])
                   for angle, r in eye['profiles'].items()} for side, eye in occlusion.items()
        }
        if bridge_flanks:
            result['bridge_occlusion'] = occlusion
    if lower_orbit_flow:
        sections = lower_orbit_sections(scene, sample, orbits)
        result['lower_orbit_sections'] = sections
        start = orbital_corners_profile(lower_metrics)
        end = orbital_corners_profile(sections)
        result['peak_lower_lid_normal_turn_delta_degrees'] = {
            side: {x: angle-start[side][x] for x, angle in values.items() if x in start[side]}
            for side, values in end.items()
        }
    if upper_orbit_form:
        result['central_arc_deltas_mm'] = lid_profile_deltas(moved)
    if outer_orbit_fan:
        result['outer_orbit_shared_face_turn_degrees'] = {
            side: {'edge': sorted(edge), 'source': source_turns[side], 'trial': shared_triangle_turn(sample, edge)}
            for side, edge in seam_edges.items()
        }
        if outer_mirror_guide:
            assert result['outer_orbit_shared_face_turn_degrees']['R']['trial'] == source_turns['R']
        if outer_evaluated_donor:
            result['evaluated_quad_hinge_corners'] = evaluated_hinge_corners
    if structural_orbital_frame or lid_junction_form or facial_reblock:
        result['central_arc_deltas_mm'] = lid_profile_deltas(moved)
        result['support_vertices_moved_at_least_one_mm'] = sum(
            change.length >= .001 for i, change in moves.items() if i not in dry and i not in wet)
        result['registered_dry_vertices_moved_at_least_two_mm'] = sum(
            change.length >= .002 for i, change in moves.items() if i in dry)
    if facial_reblock:
        result['reblocked_regions'] = {
            'orbital_dry_moved_over_1mm': sum(delta.length > .001 for i, delta in moves.items() if i in dry),
            'oral_moved_over_1mm': sum(delta.length > .001 for i, delta in moves.items() if i in oral),
            'skin_support_moved_over_1mm': sum(delta.length > .001 for i, delta in moves.items()
                                              if i not in wet and i not in dry and i not in oral),
            'maximum_move_mm': max((delta.length * 1000. for delta in moves.values()), default=0.),
            'maximum_lip_seam_drift_mm': max((p[i] - moved[i]).length for i in lip_seam) * 1000.,
        }
    if mandibular_turn:
        base_widths = lateral_jaw_widths(original_tree)
        widths = lateral_jaw_widths(sample[-1])
        result['lateral_jaw_x_delta_mm'] = {
            side: {key: value-base_widths[side][key] for key, value in samples.items() if key in base_widths[side]}
            for side, samples in widths.items()
        }
    if moving_optics:
        result['setback_mm'] = setback*1000.
        result['wet_signed_clearance_delta_mm'] = contact_errors
        if rigid_contact is not None:
            result['wet_rigid_contact_mm'] = rigid_contact
        result['optical_transform_proof'] = {side: {name: value for name, value in data.items()
                                                     if name != 'translated_mesh'}
                                             for side, data in optical.items()}
    if result['technical_pass'] and not save_path:
        result['renders'] = render_views(label)
    return result

candidate_snapshot = None
scalp_keys = []
scalp_combination = {}
try:
    if save_path:
        verified = trial(selected['label'], selected['strength'])
        replay_fields = ['checks', 'oral_aperture', 'aperture', 'globe_visibility', 'offsets_world_um']
        if lower_orbit_flow:
            replay_fields.append('peak_lower_lid_normal_turn_delta_degrees')
        if full_wet_reseat:
            replay_fields.extend(('central_arc_deltas_mm', 'wet_rigid_contact_mm', 'optical_transform_proof'))
        if facial_reblock:
            replay_fields.extend(('reblocked_regions', 'station_deltas_y_mm'))
        for name in replay_fields:
            assert json.loads(json.dumps(verified[name])) == selected[name], name
        assert verified['technical_pass']
        if facial_reblock:
            key.name = 'Tarin Vey shaped orbits and connected facial planes'
        elif structural_orbital_frame:
            key.name = 'Tarin Vey continuous orbital frame'
        elif lower_orbit_flow:
            key.name = 'Tarin Vey lower lid to cheek transition'
        elif contacting_lids:
            key.name = 'Tarin Vey continuous contacting lids'
        elif muzzle:
            key.name = 'Tarin Vey cheek and muzzle planes'
        else:
            key.name = 'Tarin Vey shaped midface and seated canthi' if midface else 'Tarin Vey rounded eyelid wrap'
        if scalp_offsets:
            head_with_midface = measure_mesh(body)
            for name, offsets in scalp_offsets.items():
                mesh = scene.objects[name]
                added_basis = mesh.data.shape_keys is None
                if added_basis:
                    mesh.shape_key_add(name='Basis', from_mix=False)
                basis_hair = mesh.data.shape_keys.reference_key
                shape = mesh.shape_key_add(name='Tarin Vey seated hairline', from_mix=False)
                scalp_keys.append((mesh, shape, basis_hair if added_basis else None))
                shape.relative_key = basis_hair
                shape.value = 1.
                local_inverse = mesh.matrix_world.to_3x3().inverted()
                model_offsets = {int(i): local_inverse @ (Vector(v)*1e-6) for i, v in offsets.items()}
                zero = Vector()
                for i, point in enumerate(shape.data):
                    point.co = basis_hair.data[i].co + model_offsets.get(i, zero)
                mesh.update_tag(refresh={'DATA'})
            bpy.context.view_layer.update()
            for name in scalp_offsets:
                mesh = scene.objects[name]
                current_scalp = measure_mesh(mesh)
                fingerprint = bc.evaluated_mesh_fingerprint(mesh)
                assert fingerprint == expected_scalp[name]
                historical_scalp = secondary[name]
                joint = component_pairs(head_with_midface, current_scalp)
                known = component_pairs(original, current_scalp) | component_pairs(head_with_midface, historical_scalp)
                additional = sorted(joint - known)
                scalp_combination[name] = {'scalp_fingerprint': fingerprint, 'new_combination_contact_pairs': additional}
                assert not additional, (name, additional)
            assert measure_mesh(body)[0] == head_with_midface[0]
        candidate_snapshot = (ear_foundation_snapshot(scene)
                              if muzzle or contacting_lids or lower_orbit_flow or full_wet_reseat
                              else oral_foundation_snapshot(scene))
        assert candidate_snapshot['shape_keys'][:-1] == base_snapshot['shape_keys']
        expected_other_meshes = base_snapshot['other_meshes'] | expected_scalp
        if full_wet_reseat:
            expected_other_meshes.update({name: facts for name, facts in candidate_snapshot['other_meshes'].items()
                                         if name.startswith('SM_Eye_Seated_')})
        assert candidate_snapshot['other_meshes'] == expected_other_meshes
        assert candidate_snapshot['mouth_aperture'] == (selected['oral_aperture'] if muzzle or facial_reblock
                                                        else expected_mouth)
        if muzzle or contacting_lids or lower_orbit_flow or full_wet_reseat:
            assert candidate_snapshot['ear_shape_keys'] == base_snapshot['ear_shape_keys']
        if full_wet_reseat:
            candidate_snapshot['temple_uv'] = temple_uv_snapshot(scene)
        if facial_reblock:
            candidate_snapshot['skin_finish'] = skin_finish_snapshot(scene, expected_skin_finish)
            assert candidate_snapshot['skin_finish'] == expected_shader
        assert not Path(save_path).exists()
        bpy.ops.wm.save_as_mainfile(filepath=save_path, check_existing=False, copy=True)
        variants = [verified]
    else:
        setting = (('source', 0.), ('moderate', .0018), ('full', .0028)) if reseat else (
            ('source', 0.), ('moderate', .65 if upper_orbit_form or outer_orbit_fan else .7), ('full', 1.))
        variants = [trial(label, amount) for label, amount in setting]
finally:
    for obj, shape, added_basis in reversed(scalp_keys):
        obj.shape_key_remove(shape)
        if added_basis is not None:
            obj.shape_key_remove(added_basis)
    body.shape_key_remove(key)
    if moving_optics:
        for side, obj in eyes.items():
            obj.matrix_world = eye_origins[side]
    if deforming_optics:
        for side, obj in eyes.items():
            patch = optical_patches[side]
            obj.shape_key_remove(patch['shape_key'])
            if patch['basis_added']:
                obj.shape_key_remove(patch['basis'])
    bpy.context.view_layer.update()
assert tuple(body.data.shape_keys.key_blocks.keys()) == old_key_names
assert measure_mesh(body)[0] == p
assert all(bc.evaluated_mesh_fingerprint(scene.objects[name]) == value for name, value in other_mesh_facts.items())
with open(report_path, 'x') as output:
    json.dump({'source_restored': True, 'variants': variants, 'visible_vertices': len(visible),
               'scar_support_vertices': sorted(rim_support), 'locked_vertices': len(locked),
               'candidate_snapshot': candidate_snapshot, 'scalp_combination': scalp_combination,
               'muzzle_scope': scope_measurements,
               'far_eye_projected_area_evaluated_visually': reseat_visibility or contacting_lids or structural_orbital_frame}, output)
print('__ORCH_JSON__:' + json.dumps({
    'source_restored': True,
    'passes': [row['label'] for row in variants if row['technical_pass']],
}))
