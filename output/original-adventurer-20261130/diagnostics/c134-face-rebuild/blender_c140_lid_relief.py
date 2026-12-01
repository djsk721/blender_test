from collections import deque
from hashlib import sha256
from math import hypot, isfinite
from pathlib import Path
from statistics import mean

from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import barycentric_transform


def relief_witnesses(mesh, rows):
    witnesses = {}
    points, _, _, _, tree = mesh
    for side, cols in rows.items():
        upper_leads = {}
        lower_valleys = {}
        for c in (8, 10, 12, 14, 16, 18, 20, 22, 24):
            axis_x, axis_z = profiles[side][c]['axis_xz']
            axis = Vector((axis_x, 0., axis_z))
            rim = points[cols[c][7]]
            upper_leads[c] = []
            for r in (1., 1.5, 2., 2.5, 3., 3.5, 4.):
                target = rim + axis * (r * .001)
                hit = tree.ray_cast(Vector((target.x, -.22, target.z)), Vector((0., 1., 0.)), .26)[0]
                assert hit is not None
                upper_leads[c].append((rim.y - hit.y) * 1000.)
        for c in (43, 44, 45, 50, 51, 52, 53):
            p3, p4, p5 = (points[cols[c][rail]] for rail in (3, 4, 5))
            dx, dz = profiles[side][c]['axis_xz']
            axis = Vector((dx, 0., dz))
            t = (p4-p5).dot(axis) / (p3-p5).dot(axis)
            interpolated_y = (1.-t)*p5.y + t*p3.y
            lower_valleys[c] = (p4.y - interpolated_y) * 1000.
        witnesses[side] = {
            'upper_anterior_ray_leads_mm': upper_leads,
            'mean_upper_plateau_mm': mean(mean(upper_leads[c]) for c in (10, 12, 14, 16, 18, 20)),
            'lower_valleys_mm': lower_valleys,
            'mean_lower_valley_mm': mean(lower_valleys.values()),
        }
    return witnesses


def measured_rim(mesh, globe_trees, shape_keys):
    atlas, counts = measure_rim_visibility(mesh, globe_trees, orbits, focus, shape_keys)
    assert counts['registered_dry_strip_triangles'] == 256 and counts['camera_sample_count'] == 4096
    arcs = {'upper': range(6, 28), 'lower': range(38, 60), 'inner_canthus': range(28, 37),
            'outer_canthus': (60, 61, 62, 63, 0, 1, 2, 3)}
    stage = {}
    for side, rows in atlas.items():
        stage[side] = {}
        for arc, columns in arcs.items():
            stage[side][arc] = {}
            for view in ('front', 'near_quarter', 'far_quarter', 'side'):
                samples = [rows[c]['views'][view] for c in columns]
                stage[side][arc][view] = {
                    'visible_samples': sum(q['visible_skin_strip_samples'] for q in samples),
                    'blocked_by_skin': sum(q['occluded']['skin'] for q in samples),
                    'blocked_by_globe': sum(q['occluded']['globe'] for q in samples),
                    'visible_by_column': [q['visible_skin_strip_samples'] for q in samples],
                    'mean_projected_width_mm': mean(q['dry_rim_projected_width_mm'] for q in samples),
                }
    return stage


def sharp_triangles(original, measured, triangles, moved_ids):
    findings = []
    for index, (a,b,c) in enumerate(triangles):
        if {a,b,c}.isdisjoint(moved_ids):
            continue
        old = (original[b]-original[a]).cross(original[c]-original[a])
        new = (measured[b]-measured[a]).cross(measured[c]-measured[a])
        if old.length_squared <= 1e-20:
            continue
        dot = old.normalized().dot(new.normalized())
        if dot < .65:
            findings.append({'triangle': index, 'vertices': [a,b,c], 'normal_dot': dot,
                             'area_ratio': new.length / old.length})
    return sorted(findings, key=lambda row: row['normal_dot'])[:12]


def rails_by_number(columns):
    complete = [row if row[0] is not None else [row[1], *row[1:]] for row in columns]
    return [list(rail) for rail in zip(*complete, strict=True)]


body = scene.objects['SM_BaseBody']
eyes = {side: scene.objects['SM_Eye_Seated_' + side] for side in orbits}
assert candidate_receipt() == {'geometry': expected_geometry, 'optics': expected_optics}
source = measure_mesh(body)
points, triangles, _, faces, source_tree = source
assert len(points) == 13099 and len(faces) == 14398
ids = range(len(points))
registered_rows = {
    side: [rows[(-c if points[rows[16][7]].z < points[rows[48][7]].z else c) % 64] for c in range(64)]
    for side, rows in orbits.items()
}
if not lower_wrap:
    assert all(row == orbits[side][profiles[side][c]['native_column']]
               for side, rows in registered_rows.items() for c, row in enumerate(rows))
scar = measure_mesh(scene.objects['SM_Brow_HealedCut_R'])
scar_contacts = component_pairs(source, scar)
scar_support = {i for face, _ in scar_contacts for i in faces[face]}
columns = {*range(3, 30), *range(35, 62)} if not lower_wrap else {*range(0, 6), *range(35, 64)}
dry = {row[r]: side for side, cols in registered_rows.items()
       for c, row in enumerate(cols) if c in columns for r in (3, 4, 5, 6) if row[r] not in scar_support}
wet = {i for cols in registered_rows.values() for row in cols for i in row[7:]}
assert None not in dry and not set(dry).intersection(wet)
source_overlaps = geometrical_overlap(source, ids)
source_eyes = {side: measure_mesh(obj) for side, obj in eyes.items()}
source_pairs = {side: component_pairs(source, obj) for side, obj in source_eyes.items()}
clearance = {i: signed_clearance(source_eyes[side][-1], points[i])[0] for i, side in dry.items()}
eye_uv = {side: triangle_texture_coordinates(obj, source_eyes[side][1]) for side, obj in eyes.items()}
focus = bc.face_focus_boxes(scene)
detail = LID_TURN_DETAIL_CAMERAS
frame = {'min': [-.537,-.2685,0.], 'max': [.537,.2685,1.79],
         'center': [0.,0.,.895], 'size': [1.074,.537,1.79]}
source_visibility = sight(source_tree, source_eyes)
source_dense = sight(source_tree, source_eyes, profile_scale=3, profile_only=True)
globe_trees = {side: sample[-1] for side, sample in source_eyes.items()}
shape_keys = len(body.data.shape_keys.key_blocks)
if lower_wrap:
    planner_rails = {side: rails_by_number(rows) for side, rows in registered_rows.items()}
    source_witnesses = measured_rim(source, globe_trees, shape_keys)
    for side, arcs in source_witnesses.items():
        for arc, views in arcs.items():
            for view, sample in views.items():
                assert sample['visible_samples'] == expected_rim_baseline[side][arc][view]['visible_samples']
else:
    source_witnesses = relief_witnesses(source, registered_rows)
source_mouth = oral_counts(source_tree)
variants = []
if not selection:
    variants.append({'label': 'source', 'technical_pass': True, 'visibility': source_visibility,
                     'dense_profile': source_dense, 'witnesses': source_witnesses,
                     'renders': render_lid_turn('source')})

basis = body.data.shape_keys.reference_key
key_name = 'Tarin Vey exposed lower rim and attached canthus' if lower_wrap else 'Tarin Vey upper tarsal and supported lower lid relief'
key = body.shape_key_add(name=key_name, from_mix=False)
key.relative_key = basis
key.value = 1.
inverse = body.matrix_world.to_3x3().inverted()
candidate_snapshot = None
trials = [('release', None), ('wrap', None)] if lower_wrap else [('moderate', .72), ('full', 1.)]
if balanced_wrap:
    trials = [('wrap_62', .62), ('wrap_74', .74), ('wrap_84', .84), ('wrap', 1.)]
if faired_wrap:
    trials = [('fair', None), ('supported', None)]
if selection:
    trials = [(selection['label'], selection['strength'])]
try:
    for label, strength in trials:
        if faired_wrap:
            offsets, diagnostics = plan_tarin_lower_rim_wrap(dict(enumerate(points)), planner_rails,
                                                            blocked, set(dry), label, prior_offsets)
        elif lower_wrap:
            variant = 'release' if label == 'release' else 'wrap'
            offsets, diagnostics = plan_tarin_lower_rim_wrap(dict(enumerate(points)), planner_rails,
                                                            blocked, set(dry), variant)
        else:
            offsets, diagnostics = plan_tarin_lid_relief(dict(enumerate(points)), registered_rows,
                                                         profiles, set(dry), strength)
        scale = strength if balanced_wrap else 1.
        moves = {i: Vector(delta) * scale for i, delta in offsets.items() if Vector(delta).length * scale > 1e-8}
        assert moves and set(moves) <= dry.keys()
        if lower_wrap:
            assert all(all(map(isfinite, v)) and v.length <= .002201 and hypot(v.x, v.z) <= .000951
                       for v in moves.values())
            if label == 'release':
                assert all(row[6] not in moves for rows in registered_rows.values() for row in rows)
        else:
            assert all(all(map(isfinite, v)) and v.length <= .001801 and v.x == v.z == 0. for v in moves.values())
        zero = Vector()
        for i, vertex in enumerate(key.data):
            vertex.co = basis.data[i].co + inverse @ moves.get(i, zero)
        body.update_tag(refresh={'DATA'})
        bpy.context.view_layer.update()
        changed = measure_mesh(body)
        measured, _, _, changed_faces, surface = changed
        assert all(measured[i] == points[i] for i in set(ids) - moves.keys())
        assert max((measured[i] - points[i] - vector).length for i, vector in moves.items()) < 7e-7
        overlap = sorted(geometrical_overlap(changed, ids) - source_overlaps)
        min_normal = normal_alignment(points, measured, triangles, moves.keys())
        eye_contacts = {
            side: sorted((f, e) for f, e in component_pairs(changed, eye) - source_pairs[side]
                         if set(faces[f]).intersection(moves))
            for side, eye in source_eyes.items()
        }
        new_clearance = {i: signed_clearance(source_eyes[dry[i]][-1], measured[i])[0] for i in moves}
        penetrations = {i: [clearance[i]*1000., value*1000.] for i, value in new_clearance.items()
                        if value < min(-.00005, clearance[i]-.000075)}
        visibility = sight(surface, source_eyes)
        dense = sight(surface, source_eyes, profile_scale=3, profile_only=True)
        witnesses = (measured_rim(changed, globe_trees, shape_keys + 1) if lower_wrap
                     else relief_witnesses(changed, registered_rows))
        mouth = oral_counts(surface)
        receipt = candidate_receipt()
        geometry = receipt['geometry']
        checks = {
            'same_topology_and_wet_margins': changed_faces == faces and all(measured[i] == points[i] for i in wet),
            'same_brow_scar_contact': component_pairs(changed, scar) == scar_contacts,
            'same_iris_coverage_and_aperture_read': all(lid_visibility(visibility, source_visibility).values())
                and all(row['iris'] >= source_dense[view]['iris']
                        and row['samples'] <= 1.07 * source_dense[view]['samples'] + 6
                        and max(row['components'][1:], default=0) <= 4 for view, row in dense.items()),
            'same_mouth_aperture': mouth == source_mouth,
            'same_other_meshes_and_existing_keys': geometry['other_meshes'] == expected_geometry['other_meshes']
                and geometry['shape_keys'][:-1] == expected_geometry['shape_keys'],
            'same_optics_and_skin': receipt['optics'] == expected_optics and geometry['skin_finish'] == expected_skin
                and all(geometry['temple_uv'][k] == expected_uv[k] for k in ('uv_layer_sha256', 'packed_image_sha256')),
            'no_new_overlaps_folds_or_globe_contacts': not overlap and min_normal > .5
                and not penetrations and not any(eye_contacts.values()),
        }
        if not lower_wrap:
            checks['reduced_upper_shelf_and_lower_valley'] = all(
                before['mean_upper_plateau_mm'] - witnesses[side]['mean_upper_plateau_mm'] > .38
                and before['mean_lower_valley_mm'] - witnesses[side]['mean_lower_valley_mm'] > .12
                for side, before in source_witnesses.items())
        result = {
            'label': label, 'strength': strength, 'technical_pass': all(checks.values()), 'checks': checks,
            'affected_vertices': len(moves), 'offsets_mm': {i: list(v*1000.) for i,v in moves.items()},
            'minimum_normal_dot': min_normal, 'new_overlap': overlap, 'new_globe_contacts': eye_contacts,
            'penetration_mm': penetrations, 'witnesses': witnesses, 'visibility': visibility, 'dense_profile': dense,
            'native_diagnostics': diagnostics,
        }
        if balanced_wrap or faired_wrap:
            result['largest_triangle_turns'] = sharp_triangles(points, measured, triangles, moves.keys())
        if selection:
            assert result['technical_pass']
            assert all(selection[k] == value for k, value in json.loads(json.dumps(result)).items())
            candidate_snapshot = receipt
            assert not Path(save_path).exists()
            bpy.ops.wm.save_as_mainfile(filepath=save_path, copy=True, compress=True)
        elif result['technical_pass']:
            result['renders'] = render_lid_turn(label)
        variants.append(result)
finally:
    body.shape_key_remove(key)
    body.update_tag(refresh={'DATA'})
    bpy.context.view_layer.update()
assert candidate_receipt() == {'geometry': expected_geometry, 'optics': expected_optics}
with open(report_path, 'x') as stream:
    json.dump({'source_restored': True, 'candidate_snapshot': candidate_snapshot, 'variants': variants}, stream)
print('__ORCH_JSON__:' + json.dumps({
    'source_restored': True, 'variants': {v['label']: v['technical_pass'] for v in variants},
    'selected': bool(selection),
}))
