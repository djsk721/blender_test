from collections import deque
from hashlib import sha256
from math import atan2, degrees, exp, isfinite
from pathlib import Path

from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree


body = scene.objects['SM_BaseBody']
assert 'Tarin orbital stitch fan repair' in body.data.shape_keys.key_blocks
if revision_kind in {'brow_malar', 'lid_loft', 'eye_proportion', 'connected_rail', 'lower_face', 'integrated_portrait'}:
    assert body.data.shape_keys.key_blocks['Tarin dry eyelid and cheek contour'].value == 1.
if revision_kind in {'lid_loft', 'eye_proportion', 'connected_rail', 'lower_face', 'integrated_portrait'}:
    assert body.data.shape_keys.key_blocks['Tarin connected brow and cheekbone'].value == 1.

def measure_mesh(obj):
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    try:
        points = [evaluated.matrix_world @ v.co for v in mesh.vertices]
        mesh.calc_loop_triangles()
        triangles = [tuple(t.vertices) for t in mesh.loop_triangles]
        owners = [t.polygon_index for t in mesh.loop_triangles]
        polygons = [tuple(f.vertices) for f in mesh.polygons]
        return points, triangles, owners, polygons, BVHTree.FromPolygons(points, triangles, all_triangles=True)
    finally:
        evaluated.to_mesh_clear()


original = measure_mesh(body)
p, tri, _, faces, original_tree = original
if connected_base:
    restored_vertices, restored_faces = connected_base['build']['original_counts']
    net_added = connected_base['reopened_verification']['inserted_vertices']
    assert net_added == 128 and len(p) == restored_vertices + net_added and len(faces) == restored_faces + net_added
else:
    assert len(p) == 13102 and len(faces) == 14398
face_sets = [set(f) for f in faces]
eyes = {side: scene.objects['SM_Eye_Seated_' + side] for side in ('L', 'R')}
globe_samples = {side: measure_mesh(eye) for side, eye in eyes.items()}
globes = {side: samples[-1] for side, samples in globe_samples.items()}
eye_transforms = {side: eye.matrix_world.copy() for side, eye in eyes.items()}
eye_materials = {side: [slot.material for slot in eye.material_slots] for side, eye in eyes.items()}
old = json.loads(Path(prior_path).read_text())['ckpt_173']['form']['variants']
stitch_repair = next(v for v in old if v['label'] == 'unfold_stitch_fans_with_brow')
stitch_fans = json.loads(Path(stitch_path).read_text())['ckpt_173']['form']['stitch_fans']
if connected_base:
    # The two added strips may renumber faces. Use the preserved original point IDs.
    face_by_vertices = {frozenset(ids): index for index, ids in enumerate(faces)}
    for fan in stitch_fans.values():
        fan['central_face'] = face_by_vertices[frozenset(fan['central_vertices'])]
        for edge in fan['shared_edges']:
            old_face = fan['local_faces'][str(edge['neighbor'])]
            edge['neighbor'] = face_by_vertices[frozenset(old_face)]
registered = json.loads(Path(atlas_path).read_text())['ckpt_170']['form']['orbital_ring_rows']
orbits = {side: [data[str(c)]['ids'] for c in range(64)] for side, data in registered.items()}
orbit_index = {i: (side, col, rail) for side, rows in orbits.items()
               for col, ids in enumerate(rows) for rail, i in enumerate(ids)}
inserted = connected_base['build']['inserted_ids'] if connected_base else {}
inserted_indices = {i: (side, col, 6.5) for side, rows in inserted.items() for col, i in enumerate(rows)}
assert not set(inserted_indices).intersection(orbit_index)
orbit_index.update(inserted_indices)
stitch_core = {int(i) for i in stitch_repair['offsets_world_um']}
stitch_core.update(i for fan in stitch_fans.values() for i in fan['central_vertices'])
locked = stitch_core | set(stitch_repair['original_scar_support_ids'])
locked.update(i for face_index in scar_contact_faces for i in faces[face_index])
if lock_stitch_neighborhood:
    for fan in stitch_fans.values():
        adjacent_faces = {fan['central_face'], *(edge['neighbor'] for edge in fan['shared_edges'])}
        locked.update(i for f in adjacent_faces for i in faces[f])
pinned_rails = {
    'aperture': (0, 12),
    'contour': (0, 7, 8, 9, 10, 11, 12),
    'lid_loft': (0, 7, 8, 9, 10, 11, 12),
    'eye_proportion': (0, 12),
    'connected_rail': (0, 1, 2, 3, 4, 7, 8, 9, 10, 11, 12),
    'lower_face': tuple(range(13)),
    'integrated_portrait': (7, 8, 9, 10, 11, 12),
    'brow_malar': (4, 5, 6, 7, 8, 9, 10, 11, 12),
}[revision_kind]
locked.update(row[rail] for rows in orbits.values() for row in rows for rail in pinned_rails)
section_measurements = json.loads(Path(sections_path).read_text())['measurements']['eyes']
section_columns = {
    (side, section, margin): data['column']
    for side, eye in section_measurements.items()
    for section, sections in eye['mid_and_lateral_cross_sections'].items()
    for margin, data in sections.items()
}
forward = Vector((0., 1., 0.))
visible = set(orbit_index)
added_dry_orbital_vertices = set()
added_oblique_muzzle_vertices = set()
if inserted:
    visible = set(inserted_indices) | {row[r] for cols in orbits.values() for row in cols for r in (5, 6)}
adjacency = {}
broad_stations = (
    ('high_malar', 44., 1642.), ('malar_outer', 50., 1643.), ('malar_apex', 48., 1646.),
    ('midcheek', 42., 1629.), ('lateral_recovery', 50., 1632.),
    ('brow_center', 32., 1671.), ('outer_brow', 50., 1668.), ('temple', 57., 1671.),
)
if revision_kind == 'brow_malar':
    visible = set()
    for i, q in enumerate(p):
        x, y, z = q
        if not (.013 <= abs(x) <= .069 and 1.617 <= z <= 1.687 and y < -.020):
            continue
        hit = original_tree.ray_cast(Vector((x, -.25, z)), forward, .24)[0]
        if hit is not None and abs(hit.y - y) <= .0025:
            visible.add(i)
    adjacency = {i: set() for i in range(len(p))}
    for face in faces:
        for a, b in zip(face, (*face[1:], face[0])):
            adjacency[a].add(b)
            adjacency[b].add(a)
    assert len(visible - locked) > 100
    measured_structure = json.loads(Path(broad_structure_measurement_path).read_text())
    assert len(measured_structure['measurements']['hemisphere_sections']) == 2

if revision_kind == 'lower_face':
    visible = set()
    for i, q in enumerate(p):
        x, y, z = q
        if not (.007 <= abs(x) <= .071 and -.106 <= y <= -.012 and 1.508 <= z <= 1.617):
            continue
        sign = 1 if x > 0. else -1
        front_hit = original_tree.ray_cast(Vector((x, -.25, z)), forward, .30)[0]
        side_hit = original_tree.ray_cast(Vector((.18*sign, y, z)), Vector((-sign, 0., 0.)), .24)[0]
        if ((front_hit is not None and abs(front_hit.y - y) < .0025)
                or (side_hit is not None and abs(side_hit.x - x) < .0025)):
            visible.add(i)
        if abs(x) < .023 and y < -.060 and 1.574 <= z <= 1.590:
            locked.add(i)
        if abs(x) < .013 and y < -.055 and z < 1.572:
            locked.add(i)
    adjacency = {i: set() for i in range(len(p))}
    for face in faces:
        for a, b in zip(face, (*face[1:], face[0])):
            adjacency[a].add(b)
            adjacency[b].add(a)
    assert len(visible - locked) > 100

if revision_kind == 'integrated_portrait':
    assert body.data.shape_keys.key_blocks['Tarin muzzle and mandibular plane sculpt'].value == 1.
    original_contact = json.loads(Path(seal_path).read_text())['SM_BaseBody']
    seam_ids = {int(i) for channel in original_contact.values() for i in channel if int(i) not in orbit_index}
    assert len(seam_ids) == 15
    locked.update(seam_ids)
    visible = set()
    for i, (x, y, z) in enumerate(p):
        if not (abs(x) <= .064 and -.108 <= y <= -.029 and 1.566 <= z <= 1.686):
            continue
        hit = original_tree.ray_cast(Vector((x, -.25, z)), forward, .28)[0]
        if hit is not None and abs(hit.y - y) <= .0026:
            visible.add(i)
        elif reconstruct_face and .014 <= abs(x) <= .047 and 1.562 <= z <= 1.635:
            # A front ray can hide the surface where the muzzle turns into the cheek.
            direction = Vector((-.43 if x > 0 else .43, 1., 0.)).normalized()
            point = Vector((x, y, z))
            oblique_hit = original_tree.ray_cast(point - .20 * direction, direction, .23)[0]
            if oblique_hit is not None and (oblique_hit - point).length <= .00022:
                visible.add(i)
                added_oblique_muzzle_vertices.add(i)
        xx = abs(x)
        mid = 1.5823 + .00033 * exp(-.5*((xx-.0034)/.0034)**2) - .00036 * exp(-.5*((xx-.012)/.0044)**2)
        touches_lips = (xx < .0195 and abs(z-mid) < .0007) or (.016 < xx < .0235 and abs(z-1.58205) < .0019)
        is_nose_tip = xx < .012 and 1.613 < z < 1.628 and y < -.082
        if (touches_lips and not reconstruct_face) or is_nose_tip:
            locked.add(i)
    adjacency = {i: set() for i in range(len(p))}
    for face in faces:
        for a, b in zip(face, (*face[1:], face[0])):
            adjacency[a].add(b)
            adjacency[b].add(a)
    if guarded_edges:
        # The front ray can miss the convex dry orbital strips that turn into the cheek.
        added_dry_orbital_vertices = {i for i, (_, _, rail) in orbit_index.items() if rail <= 6} - visible
        visible.update(added_dry_orbital_vertices)
        locked.update(i for face in repair_body_faces for i in faces[face])
    assert len(visible - locked) > 300

def integrated_stations(tree):
    stations = (
        ('lower_lip', 6., 1578.), ('upper_lip', 7., 1586.), ('philtrum', 3., 1595.),
        ('nasal_tip', 3., 1628.), ('dorsal_bump', 3., 1647.), ('nasal_root', 3., 1659.),
        ('muzzle_side', 26., 1589.), ('lower_lid_support', 31., 1649.), ('medial_wall', 17., 1656.),
        ('below_orbit', 36., 1638.), ('lower_outer_turn', 43., 1644.),
    )
    if reconstruct_face:
        stations += (
            ('upper_lip_border', 9., 1590.), ('lip_corner', 19., 1583.),
            ('lateral_muzzle_upper', 24., 1595.), ('lateral_muzzle_lower', 26., 1583.),
            ('anterior_cheek', 34., 1592.), ('medial_lower_lid', 22., 1650.),
        )
    return {
        side: {
            label: None if hit is None else {'y_mm': hit.y * 1000., 'normal': list(normal)}
            for label, x, z in stations
            for hit, normal, _, _ in [tree.ray_cast(Vector((s*x*.001, -.25, z*.001)), forward, .28)]
        } for side, s in (('L', 1), ('R', -1))
    }

def guarded_angles(points):
    def normal(face):
        ids = faces[face]
        root = points[ids[0]]
        area = Vector()
        for left, right in zip(ids[1:], ids[2:]):
            area += (points[left] - root).cross(points[right] - root)
        return area.normalized()

    return {edge: degrees(normal(a).angle(normal(b), 0.)) for edge, (a, b) in guarded_edges.items()}

def restore_local_face_orientation(displacements):
    patches = [set().union(*(faces[f] for f in guarded_edges[edge])) for edge in repair_edge_keys]
    patches.extend(set(triangle) for triangle in repair_triangles)
    regions = []
    while patches:
        patch = patches.pop()
        joined = [p for p in patches if patch & p]
        if joined:
            patches = [p for p in patches if p not in joined]
            patches.append(patch.union(*joined))
        else:
            regions.append(patch)
    all_core = set().union(*regions)
    improved = dict(displacements)
    zero = Vector()
    for region in regions:
        # A common offset preserves orientation and retains broad projection.
        shift = zero
        if region <= visible - locked:
            shift = sum((displacements.get(i, zero) for i in sorted(region)), Vector()) / len(region)
        first_ring = set().union(*(adjacency[i] for i in region)) - all_core
        for vertex in first_ring.intersection(displacements):
            improved[vertex] = displacements[vertex].lerp(shift, .33)
        for vertex in sorted((region & visible) - locked):
            improved[vertex] = shift.copy()
    return improved, [sorted(region) for region in regions]

def lower_plane_stations(tree):
    side_slices = (
        ('mandibular_turn', -43., 1557.), ('under_jaw', -52., 1549.),
        ('side_neck', -27., 1540.), ('masseter', -38., 1572.),
    )
    front_slices = (('muzzle_side', 27., 1589.), ('lateral_cheek', 38., 1603.))
    readings = {}
    for side, sign in (('L', 1), ('R', -1)):
        rows = {}
        for label, y, z in side_slices:
            q, normal, _, _ = tree.ray_cast(Vector((sign*.18, y*.001, z*.001)), Vector((-sign, 0., 0.)), .24)
            rows[label] = None if q is None else {'axis': 'x', 'position_mm': q.x * 1000., 'normal': list(normal)}
        for label, x, z in front_slices:
            q, normal, _, _ = tree.ray_cast(Vector((sign*x*.001, -.25, z*.001)), forward, .28)
            rows[label] = None if q is None else {'axis': 'y', 'position_mm': q.y * 1000., 'normal': list(normal)}
        readings[side] = rows
    return readings

def measured_portrait_planes(tree):
    return {
        side: {
            name: (None if hit is None else {'y_mm': hit.y * 1000., 'normal': list(normal)})
            for name, x, z in broad_stations
            for hit, normal, _, _ in [tree.ray_cast(Vector((sign*x*.001, -.25, z*.001)), forward, .24)]
        }
        for side, sign in (('L', 1), ('R', -1))
    }

nearby_component_samples = {}
if revision_kind in {'brow_malar', 'lid_loft', 'eye_proportion', 'connected_rail', 'lower_face', 'integrated_portrait'}:
    for obj in scene.objects:
        if obj.type == 'MESH' and obj.name.startswith(('SM_Brow_', 'SM_Hair_', 'SM_Ear_')):
            nearby_component_samples[obj.name] = measure_mesh(obj)

def component_contacts(body_sample):
    _, _, body_owners, _, tree = body_sample
    return {
        name: {(body_owners[i], details[2][j]) for i, j in tree.overlap(details[-1])}
        for name, details in nearby_component_samples.items()
    }

if revision_kind == 'lower_face':
    for obj in scene.objects:
        if obj.type == 'MESH' and obj.name.startswith('SM_Collar_'):
            nearby_component_samples[obj.name] = measure_mesh(obj)
    collar_surfaces = [sample[-1] for name, sample in nearby_component_samples.items() if name.startswith('SM_Collar_')]
    assert len(collar_surfaces) == 3
    for i in visible:
        if any((distance := tree.find_nearest(p[i], .005)[3]) is not None and distance < .005
               for tree in collar_surfaces):
            locked.add(i)

base_contacts = component_contacts(original)
if revision_kind in {'brow_malar', 'lid_loft', 'eye_proportion', 'connected_rail', 'lower_face', 'integrated_portrait'}:
    # Keep the body triangles that physically seat the existing small scar.
    for name, pairs in base_contacts.items():
        if name.startswith(('SM_Brow_', 'SM_Collar_')):
            locked.update(i for face, _ in pairs for i in faces[face])

focus = bc.face_focus_boxes(scene)
frame = {'min': [-.537, -.2685, 0.], 'max': [.537, .2685, 1.79],
         'center': [0., 0., .895], 'size': [1.074, .537, 1.79]}
detail_focus = {
    'eyes_three_quarter': {'target': [0., -.054, 1.655], 'offset': [.145, -.265, .012], 'lens': 78.},
    'eyes_far_quarter': {'target': [0., -.053, 1.655], 'offset': [-.178, -.231, .008], 'lens': 78.},
}
if revision_kind == 'lower_face':
    detail_focus = {
        'lower_face_three_quarter': {'target': [0., -.058, 1.576], 'offset': [.169, -.259, .013], 'lens': 77.},
        'lower_face_other_quarter': {'target': [0., -.058, 1.576], 'offset': [-.186, -.245, .005], 'lens': 77.},
    }
if revision_kind == 'integrated_portrait':
    detail_focus['portrait_muzzle_three_quarter'] = {
        'target': [0., -.069, 1.605], 'offset': [.159, -.267, .012], 'lens': 77.,
    }
prior_sight = orbital_sight(original_tree, globes)
prior_overlaps = independent_overlaps(original)
prior_mouth = oral_counts(original_tree)
assert prior_mouth == stitch_repair['absolute_oral_aperture']

def signed_clearance(tree, point):
    near, normal, _, _ = tree.find_nearest(point)
    return (point - near).dot(normal), normal


def project_contact(side, point, dx, dz):
    # The anterior ray picks the same front surface before and after the move.
    # Refinement along Y preserves the Blender BVH signed normal distance.
    tree = globes[side]
    forward = Vector((0., 1., 0.))
    x, z = point.x + dx, point.z + dz
    old_hit = tree.ray_cast(Vector((point.x, -.24, point.z)), forward, .25)[0]
    new_hit = tree.ray_cast(Vector((x, -.24, z)), forward, .25)[0]
    if old_hit is None or new_hit is None:
        return None
    target, _ = signed_clearance(tree, point)
    guess = Vector((x, new_hit.y + point.y - old_hit.y, z))
    for _ in range(8):
        signed, normal = signed_clearance(tree, guess)
        if abs(signed - target) < 1.5e-6:
            return guess
        if normal.y >= -.22:
            return None
        correction = max(-.001, min(.001, (target - signed) / normal.y))
        guess.y += correction
    return None


def aperture(points, side):
    sign = 1 if side == 'L' else -1
    loop = [points[ids[7]] for ids in orbits[side]]
    inner = min(loop, key=lambda q: sign * q.x)
    outer = max(loop, key=lambda q: sign * q.x)
    width = abs(outer.x - inner.x)
    midpoint_x = (.5 * (outer.x + inner.x))
    crossing_z = []
    for a, b in zip(loop, loop[1:] + loop[:1]):
        if a.x != b.x and min(a.x, b.x) <= midpoint_x <= max(a.x, b.x):
            crossing_z.append(a.z + (b.z - a.z) * (midpoint_x - a.x) / (b.x - a.x))
    assert len(crossing_z) >= 2
    return {'width_mm': width * 1000., 'height_mm': (max(crossing_z) - min(crossing_z)) * 1000.,
            'inner_world_mm': list(inner * 1000.), 'outer_world_mm': list(outer * 1000.),
            'tilt_degrees': degrees(atan2(outer.z - inner.z, width))}


def normal(points, ids):
    first = points[ids[0]]
    vectors = ((points[a] - first).cross(points[b] - first) for a, b in zip(ids[1:], ids[2:]))
    return sum(vectors, Vector())


def repaired_stitches(points):
    findings = {}
    for label, fan in stitch_fans.items():
        if label == 'near_brow_step':
            continue
        main = normal(points, faces[fan['central_face']])
        reference = Vector(fan['neighbor_area_weighted_normal']).normalized()
        area = main.dot(reference) * .5e6
        edge_angle = max(degrees(main.angle(normal(points, faces[edge['neighbor']]), 0.)) for edge in fan['shared_edges'])
        findings[label] = {'signed_area_mm2': area, 'maximum_edge_angle_degrees': edge_angle}
    return findings


base_apertures = {side: aperture(p, side) for side in orbits}
base_stitches = repaired_stitches(p)
baseline_guarded = guarded_angles(p)
base_planes = measured_portrait_planes(original_tree) if revision_kind == 'brow_malar' else {}
initial_lower = lower_plane_stations(original_tree) if revision_kind == 'lower_face' else {}
initial_integrated = integrated_stations(original_tree) if revision_kind == 'integrated_portrait' else {}
base_signed = {i: signed_clearance(globes[side], p[i])[0] for i, (side, _, rail) in orbit_index.items() if 1 <= rail <= 10}
key_name = 'Temporary compound orbital trial'
basis = body.data.shape_keys.reference_key
assert key_name not in body.data.shape_keys.key_blocks
inherited_keys = list(body.data.shape_keys.key_blocks.keys())
key = body.shape_key_add(name=key_name, from_mix=False)
key.relative_key = basis
key.value = 1.
inverse = body.matrix_world.to_3x3().inverted()

def apply_field(moves):
    zero = Vector()
    for i, src in enumerate(basis.data):
        key.data[i].co = src.co + inverse @ moves.get(i, zero)
    body.update_tag(refresh={'DATA'})
    bpy.context.view_layer.update()
    return measure_mesh(body)


proportion_fits = {}
baseline_dry_contacts = {}
if revision_kind == 'eye_proportion':
    data = json.loads(Path(proportion_fit_path).read_text())['checkpoints']['ckpt_174']['measurements']['eyes']
    proportion_fits = {side: {r['name']: r for r in eye['results']} for side, eye in data.items()}
    eye_centers = {side: Vector(eye['reproportion_center_mm']) * .001 for side, eye in data.items()}
wet_return_ids = {i for i, (side, col, rail) in orbit_index.items() if 7 <= rail <= 12}

def dry_globe_contact(body_sample, eye_sample):
    _, _, owners, _, tree = body_sample
    return {(owners[i], eye_sample[2][j]) for i, j in tree.overlap(eye_sample[-1])
            if face_sets[owners[i]].isdisjoint(wet_return_ids)}

if proportion_fits or inserted or initial_integrated:
    baseline_dry_contacts = {side: dry_globe_contact(original, sample) for side, sample in globe_samples.items()}

def set_trial_globes(style):
    target_matrices = {}
    for side, eye in eyes.items():
        native_matrix = eye_transforms[side]
        if style is None:
            target_matrices[side] = native_matrix
        else:
            fit = proportion_fits[side][style]
            center = eye_centers[side]
            scale = Matrix.Diagonal(Vector((*fit['globe_scale'], 1.)))
            posterior = Vector((0., fit['posterior_m'], 0.))
            target_matrices[side] = Matrix.Translation(center + posterior) @ scale @ Matrix.Translation(-center) @ native_matrix
        eye.matrix_world = target_matrices[side]
    bpy.context.view_layer.update()
    return target_matrices

def measure_variant(label, strength):
    style = None
    fitted = {}
    if proportion_fits and strength:
        style = 'taller_recessed' if label == 'moderate' else 'strong_taller_recessed'
        for side, fits in proportion_fits.items():
            item = fits[style]
            assert not item['failed_column_and_rail'] and item['feasible_orbital_vertices'] == 128
            fitted.update({int(i): Vector(v) * .001 for i, v in item['offset_from_source_mm_by_vertex'].items()})
        assert set(fitted).isdisjoint(locked)
    if not strength:
        authored, diagnostics = {}, {}
    elif revision_kind == 'aperture':
        authored, diagnostics = plan_compound_orbit(dict(enumerate(p)), orbits, locked, project_contact, strength)
    elif revision_kind == 'contour':
        authored, diagnostics = plan_redistributed_orbit(dict(enumerate(p)), orbits, locked, strength)
    elif revision_kind == 'lid_loft':
        authored, diagnostics = plan_lofted_lid(dict(enumerate(p)), orbits, locked, strength)
    elif revision_kind == 'connected_rail':
        authored, diagnostics = plan_connected_rail(dict(enumerate(p)), orbits, inserted, locked, strength)
    elif revision_kind == 'lower_face':
        authored, diagnostics = plan_lower_face_planes(dict(enumerate(p)), adjacency, visible, locked, strength)
    elif revision_kind == 'integrated_portrait':
        if reconstruct_face:
            authored, diagnostics = plan_face_surface(
                dict(enumerate(p)), adjacency, visible, orbit_index, locked, strength, set(guarded_edges),
            )
        elif guarded_edges:
            authored, diagnostics = plan_continuous_portrait(
                dict(enumerate(p)), adjacency, visible, orbit_index, locked, strength, set(guarded_edges),
            )
        else:
            authored, diagnostics = plan_integrated_portrait(dict(enumerate(p)), adjacency, visible, orbit_index, locked, strength)
    elif revision_kind == 'eye_proportion':
        authored, diagnostics = plan_proportion_skin(dict(enumerate(p)), orbits, locked, fitted, style)
        assert all(i in authored and (Vector(authored[i]) - delta).length < 1e-9 for i, delta in fitted.items())
    else:
        authored, diagnostics = plan_brow_malar_form(dict(enumerate(p)), adjacency, visible, orbit_index, locked, strength)
    assert isinstance(authored, dict) and isinstance(diagnostics, dict)
    assert set(authored) <= visible and not set(authored) & locked
    if repair_body_faces and strength and not guarded_edges:
        inner = {i for face in repair_body_faces for i in faces[face]}
        neighbors = {i for j in inner for i in adjacency[j]} - inner
        diagnostics = {**diagnostics, 'contact_constraint': {
            'exact_participant_vertices_held': sorted(inner & authored.keys()),
            'one_ring_vertex_weights': {i: .60 for i in sorted(neighbors & authored.keys())},
        }}
        authored = {i: Vector(v) * (.60 if i in neighbors else 1.) for i, v in authored.items() if i not in inner}
    if strength and (repair_edge_keys or repair_triangles):
        authored, patched = restore_local_face_orientation(authored)
        diagnostics['local_face_orientation_repair'] = patched
        assert set(authored) <= visible and not set(authored) & locked
    moves = {i: Vector(round(v * 1e6) * 1e-6 for v in delta)
             for i, delta in authored.items() if Vector(delta).length > 5e-7}
    maximum_offset = {'aperture': .003102, 'contour': .002502, 'brow_malar': .004502, 'lid_loft': .003502, 'eye_proportion': .003002, 'connected_rail': .001202, 'lower_face': .004202, 'integrated_portrait': .004002}[revision_kind]
    if reconstruct_face:
        maximum_offset = .005502
    assert all(v.length <= maximum_offset and all(isfinite(value) for value in v) for v in moves.values())
    candidate_transforms = set_trial_globes(style) if proportion_fits else eye_transforms
    evaluated = apply_field(moves)
    moved, _, _, topology, tree = evaluated
    assert topology == faces
    live_eyes = {side: measure_mesh(eye) for side, eye in eyes.items()}
    assert all(eye.matrix_world == candidate_transforms[side] for side, eye in eyes.items())
    assert all([slot.material for slot in eye.material_slots] == eye_materials[side] for side, eye in eyes.items())
    max_globe_fit_error = 0.
    for side, sample in live_eyes.items():
        original_world = globe_samples[side][0]
        if style is None:
            assert sample[0] == original_world
        else:
            delta = candidate_transforms[side] @ eye_transforms[side].inverted()
            max_globe_fit_error = max(max_globe_fit_error, max(
                (delta @ old - new).length for old, new in zip(original_world, sample[0], strict=True)))
            assert original_world != sample[0]
    assert max_globe_fit_error < 7e-7
    live_globe_bvhs = {side: sample[-1] for side, sample in live_eyes.items()}
    max_unscoped = max((after - before).length for i, (after, before) in enumerate(zip(moved, p)) if i not in moves)
    assert max_unscoped < 7e-7
    aperture_now = {side: aperture(moved, side) for side in orbits}
    stitches = repaired_stitches(moved)
    healed = all(now['signed_area_mm2'] > .10 and abs(now['signed_area_mm2'] - base_stitches[name]['signed_area_mm2']) < .005
                 and now['maximum_edge_angle_degrees'] <= base_stitches[name]['maximum_edge_angle_degrees'] + 1.0
                 for name, now in stitches.items())
    clearance_drift = {}
    new_dry_penetrations = []
    for i, baseline in base_signed.items():
        side, column, rail = orbit_index[i]
        actual = signed_clearance(live_globe_bvhs[side], moved[i])[0]
        if rail in (7, 8):
            clearance_drift[i] = (actual - baseline) * 1000.
        if rail < 7 and actual < min(-.00004, baseline - .000075):
            new_dry_penetrations.append([side, column, rail, baseline * 1000., actual * 1000.])
    contact = max(map(abs, clearance_drift.values()), default=0.)
    visual_rays = orbital_sight(tree, live_globe_bvhs)
    sight_ok = all(data['visible_samples'] >= .85 * prior_sight[name]['visible_samples']
                   and (len(data['components']) <= len(prior_sight[name]['components'])
                        or max(data['components'][1:], default=0) <= 3)
                   for name, data in visual_rays.items())
    overlaps = sorted(independent_overlaps(evaluated) - prior_overlaps)
    component_contact_changes = {
        name: {'source_pair_count': len(base_contacts[name]), 'candidate_pair_count': len(pairs),
               'added_polygon_pairs': sorted(pairs - base_contacts[name]),
               'lost_polygon_pairs': sorted(base_contacts[name] - pairs)}
        for name, pairs in component_contacts(evaluated).items()
    }
    quality = triangle_integrity(moved, moves.keys())
    mouth = oral_counts(tree)
    target_ok = all(.45 <= aperture_now[side]['width_mm'] - old['width_mm'] <= 2.0
                    and .35 <= aperture_now[side]['height_mm'] - old['height_mm'] <= 1.5
                    and abs(aperture_now[side]['tilt_degrees'] - old['tilt_degrees']) <= 1.0
                    for side, old in base_apertures.items())
    sampled_contours = {}
    for (side, section, margin), col in section_columns.items():
        rail = orbits[side][col]
        profile = {
            i: {'source_relative_mm': list((p[rail[i]] - p[rail[7]]) * 1000.),
                'trial_relative_mm': list((moved[rail[i]] - moved[rail[7]]) * 1000.),
                'delta_world_mm': list((moved[rail[i]] - p[rail[i]]) * 1000.)}
            for i in range(8)
        }
        if inserted:
            vertex = inserted[side][col]
            profile['inserted'] = {
                'source_relative_mm': list((p[vertex] - p[rail[7]]) * 1000.),
                'trial_relative_mm': list((moved[vertex] - moved[rail[7]]) * 1000.),
                'delta_world_mm': list((moved[vertex] - p[vertex]) * 1000.),
            }
        sampled_contours[f'{side}/{section}/{margin}'] = profile
    if revision_kind not in {'aperture', 'eye_proportion'}:
        target_ok = aperture_now == base_apertures
    if style is not None:
        target_ok = all(
            abs(aperture_now[side]['width_mm'] - fits[style]['projected_aperture_width_and_height_mm'][0]) < .005
            and abs(aperture_now[side]['tilt_degrees'] - base_apertures[side]['tilt_degrees']) < .1
            and aperture_now[side]['height_mm'] > base_apertures[side]['height_mm'] + 1.1
            for side, fits in proportion_fits.items()
        )
    extra_globe_contacts = {
        side: sorted(dry_globe_contact(evaluated, sample) - baseline_dry_contacts[side])
        for side, sample in live_eyes.items()
    } if style is not None or inserted or initial_integrated else {}
    planes = measured_portrait_planes(tree) if revision_kind == 'brow_malar' else {}
    sculpted_portrait = integrated_stations(tree) if initial_integrated else {}
    integrated_deltas = {side: {
        label: reading['y_mm'] - initial_integrated[side][label]['y_mm']
        for label, reading in rows.items() if reading and initial_integrated[side][label]
    } for side, rows in sculpted_portrait.items()}
    lower_planes = lower_plane_stations(tree) if revision_kind == 'lower_face' else {}
    lower_deltas = {side: {
        name: row['position_mm'] - initial_lower[side][name]['position_mm']
        for name, row in values.items() if row is not None and initial_lower[side][name] is not None
    } for side, values in lower_planes.items()}
    delta_planes = {
        side: {
            key: item['y_mm'] - base_planes[side][key]['y_mm']
            for key, item in rows.items() if item is not None and base_planes[side][key] is not None
        }
        for side, rows in planes.items()
    }
    profile_ok = all(rails[5]['delta_world_mm'][1] >= .35
                     for name, rails in sampled_contours.items() if name.endswith('/lower'))
    edge_angles = [
        {'edge': edge, 'source_deg': baseline_guarded[edge], 'trial_deg': angle,
         'change_deg': angle - baseline_guarded[edge]}
        for edge, angle in guarded_angles(moved).items()
    ]
    gates = {
        'target_aperture': not strength or target_ok,
        'lower_ridge_projection_reduced': not strength or revision_kind != 'contour' or profile_ok,
        ('eye_transforms_and_other_vertices_match_trial' if proportion_fits else 'fixed_eyes_and_other_vertices'): True,
        'no_new_globe_overlap_outside_the_contact_and_return': not any(extra_globe_contacts.values()),
        'mouth_aperture_preserved': prior_mouth == mouth,
        'wet_and_posterior_signed_depth_within_0_15_mm': contact <= .15,
        'no_new_dry_lid_penetrations': not new_dry_penetrations,
        'no_new_nonadjacent_overlaps': not overlaps,
        'no_new_reversed_or_collapsed_triangles': not quality['reversed'] and not quality['collapsed'],
        'stitch_repairs_preserved': healed, 'no_new_detached_globe_visibility': sight_ok,
        'no_new_overlap_with_existing_head_components': not any(change['added_polygon_pairs']
                                                                  for change in component_contact_changes.values()),
    }
    if guarded_edges:
        gates['no_sharpening_above_3_degrees_at_measured_defects'] = all(
            edge['change_deg'] <= 3. for edge in edge_angles
        )
    result = {
        'label': label, 'technical_pass': all(gates.values()), 'gates': gates, 'native_diagnostics': diagnostics,
        'changed_vertices': len(moves), 'shaped_inserted_vertices': len(set(moves).intersection(inserted_indices)),
        'aperture': aperture_now, 'stitches': stitches, 'oral_aperture': mouth,
        'portrait_plane_samples': planes, 'portrait_plane_delta_y_mm': delta_planes,
        'lower_face_planes': lower_planes, 'lower_face_plane_deltas_mm': lower_deltas,
        'integrated_portrait_stations': sculpted_portrait, 'integrated_y_deltas_mm': integrated_deltas,
        'max_outside_drift_m': max_unscoped, 'max_contact_drift_mm': contact,
        'new_dry_penetrations': new_dry_penetrations, 'new_nonadjacent_overlaps': overlaps,
        'nearby_component_contacts': component_contact_changes,
        'measured_defect_edges': edge_angles,
        'eye_proportion_style': style, 'added_dry_globe_polygon_pairs': extra_globe_contacts,
        'eye_world_matrices': {side: [list(row) for row in matrix] for side, matrix in candidate_transforms.items()},
        'max_globe_world_fit_error_m': max_globe_fit_error,
        'triangle_quality': quality, 'sight': visual_rays, 'sampled_contours': sampled_contours,
        'offsets_world_um': {i: [round(x * 1e6) for x in delta] for i, delta in moves.items()},
    }
    if result['technical_pass']:
        result['renders'] = {}
        for mode in ('clay', 'lookdev'):
            views = bt.render_standard_views(
                scene, render_directory, label + '_' + mode, views=list(focus), res=(480, 600),
                samples=8, focus_boxes=focus, use_gpu=True, mode=mode,
                verify_framing=True, comparison_bounds=frame,
            )
            result['renders'][mode] = views['renders']
        result['renders']['details'] = bt.render_standard_views(
            scene, render_directory, label + '_detail', views=list(detail_focus), res=(672, 624),
            samples=12, focus_boxes=detail_focus, use_gpu=True, mode='clay',
            verify_framing=True, comparison_bounds=frame,
        )['renders']
    return result


results = []
try:
    for label, strength in (('source', 0.), ('moderate', .70), ('full', 1.0)):
        results.append(measure_variant(label, strength))
finally:
    body.shape_key_remove(key)
    if proportion_fits:
        set_trial_globes(None)
    bpy.context.view_layer.update()
assert list(body.data.shape_keys.key_blocks.keys()) == inherited_keys
assert measure_mesh(body)[0] == p
assert all(eye.matrix_world == eye_transforms[side] for side, eye in eyes.items())
with Path(report_path).open('x') as output:
    json.dump({'source_restored': True, 'source_apertures': base_apertures, 'source_repaired_stitches': base_stitches,
               'locked_vertices': sorted(locked), 'approved_scope_vertices': len(visible),
               'atlas_verified_dry_orbital_vertices_beyond_front_ray': sorted(added_dry_orbital_vertices),
               'oblique_exterior_vertices_beyond_front_ray': sorted(added_oblique_muzzle_vertices),
               'connected_rail_vertices': inserted, 'variants': results}, output, separators=(',', ':'))
print('__ORCH_JSON__:' + json.dumps({'variants': len(results), 'passes': [r['label'] for r in results if r['technical_pass']]}))
