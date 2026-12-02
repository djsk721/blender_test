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


def aperture_witnesses(points, rows):
    result = {}
    for side, stations in rows.items():
        curve = [points[row[7]] for row in stations]
        result[side] = {
            'width_mm': (max(v.x for v in curve)-min(v.x for v in curve))*1000.,
            'height_mm': (max(v.z for v in curve)-min(v.z for v in curve))*1000.,
            'outer_inner_vertical_difference_mm': (curve[0].z-curve[32].z)*1000.,
            'rim_xyz_mm_every_four_columns': {c: list(curve[c]*1000.) for c in range(0,64,4)},
        }
    return result


def dry_sections(points, registered):
    sections = {}
    for side, rows in registered.items():
        sections[side] = {}
        for column in range(0, 64, 4):
            row = rows[column]
            contact = points[row[7]]
            section = {}
            for rail, index in enumerate(row[:7]):
                if index is None:
                    continue
                point = points[index]
                section[rail] = {
                    'distance_to_contact_in_xz_mm': 1000. * hypot(point.x - contact.x, point.z - contact.z),
                    'anterior_depth_from_contact_mm': 1000. * (contact.y - point.y),
                }
            sections[side][column] = section
    return sections


def seat_scaled_motion(side, point, displacement):
    fitted = fit_contact(side, point, displacement.x, displacement.z)
    if fitted is not None:
        return fitted
    target = signed_globe(side, point)
    proposed = point + displacement
    samples = []
    for offset in (-.00055, -.00026, -.00010, 0., .00010, .00026, .00055):
        candidate = proposed + Vector((0.,offset,0.))
        samples.append((candidate, signed_globe(side, candidate)-target))
    best, error = min(samples, key=lambda sample: abs(sample[1]))
    if abs(error) <= .000008:
        return best
    for (a, e), (b, f) in zip(samples, samples[1:]):
        if e*f >= 0.:
            continue
        for _ in range(18):
            mid = (a+b)*.5
            value = signed_globe(side,mid)-target
            if abs(value) < .000008:
                return mid
            if e*value > 0.:
                a, e = mid, value
            else:
                b, f = mid, value
    return best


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
if not lower_wrap and not orbital_form:
    assert all(row == orbits[side][profiles[side][c]['native_column']]
               for side, rows in registered_rows.items() for c, row in enumerate(rows))
scar = measure_mesh(scene.objects['SM_Brow_HealedCut_R'])
scar_contacts = component_pairs(source, scar)
scar_support = {i for face, _ in scar_contacts for i in faces[face]}
brows = {}
if orbital_architecture:
    brows = {obj.name: measure_mesh(obj) for obj in scene.objects
             if obj.type == 'MESH' and obj.name.startswith('SM_Brow_') and obj.name != 'SM_Brow_HealedCut_R'}
    for brow in brows.values():
        scar_support.update(i for face, _ in component_pairs(source, brow) for i in faces[face])
columns = (set(range(64)) if orbital_form else
           {*range(0, 6), *range(35, 64)} if lower_wrap else {*range(3, 30), *range(35, 62)})
dry_rails = range(7) if orbital_architecture else (3, 4, 5, 6)
dry = {row[r]: side for side, cols in registered_rows.items()
       for c, row in enumerate(cols) if c in columns for r in dry_rails
       if row[r] is not None and row[r] not in scar_support}
wet = {i for cols in registered_rows.values() for row in cols for i in row[7:]}
moveable_wet = ({row[r]: side for side, rows in registered_rows.items()
                for row in rows for r in (7,8) if row[r] not in scar_support}
                if orbital_form and not lid_sections else {})
eligible = dry | moveable_wet
assert None not in dry and not set(dry).intersection(wet)
source_overlaps = geometrical_overlap(source, ids)
source_eyes = {side: measure_mesh(obj) for side, obj in eyes.items()}
source_pairs = {side: component_pairs(source, obj) for side, obj in source_eyes.items()}
clearance = {i: signed_clearance(source_eyes[side][-1], points[i])[0] for i, side in eligible.items()}
eye_uv = {side: triangle_texture_coordinates(obj, source_eyes[side][1]) for side, obj in eyes.items()}
focus = bc.face_focus_boxes(scene)
detail = LID_TURN_DETAIL_CAMERAS
frame = {'min': [-.537,-.2685,0.], 'max': [.537,.2685,1.79],
         'center': [0.,0.,.895], 'size': [1.074,.537,1.79]}
source_visibility = sight(source_tree, source_eyes)
source_dense = sight(source_tree, source_eyes, profile_scale=3, profile_only=True)
globe_trees = {side: sample[-1] for side, sample in source_eyes.items()}
shape_keys = len(body.data.shape_keys.key_blocks)
if orbital_form:
    planner_columns = registered_rows if orbital_architecture else {
        side: [row if row[0] is not None else [row[1], *row[1:]] for row in rows]
        for side, rows in registered_rows.items()
    }
    source_witnesses = aperture_witnesses(points, registered_rows)
    if orbital_architecture:
        source_witnesses['dry_band_visibility'] = measured_rim(source, globe_trees, shape_keys)
    if lid_sections:
        source_witnesses['dry_sections'] = dry_sections(points, registered_rows)
elif lower_wrap:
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
if not selection and (not orbital_form or form_label == 'source'):
    variants.append({'label': 'source', 'technical_pass': True, 'visibility': source_visibility,
                     'dense_profile': source_dense, 'witnesses': source_witnesses,
                     'renders': verified_source_renders if lid_sections else render_lid_turn('source')})

basis = body.data.shape_keys.reference_key
key_name = ('Tarin Vey dry eyelid section and cheek support' if lid_sections else
            'Tarin Vey integrated orbital skin turns and canthi' if orbital_architecture else
            'Tarin Vey seated primary eye opening and lower fold' if orbital_form else
            'Tarin Vey exposed lower rim and attached canthus' if lower_wrap
            else 'Tarin Vey upper tarsal and supported lower lid relief')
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
if orbital_form:
    amounts = {'taper_56': .56, 'alert_48': .48}
    trials = [] if form_label == 'source' else [(form_label, amounts.get(form_label, 1.))]
if selection:
    trials = [(selection['label'], selection['strength'])]
try:
    for label, strength in trials:
        if lid_sections:
            offsets, diagnostics = plan_tarin_lid_sections(
                dict(enumerate(points)), planner_columns, set(eligible), signed_globe, label,
            )
        elif architecture_refit:
            previous_offsets = {i: Vector(move) for i, move in prior_architecture_offsets[label].items()}
            offsets, diagnostics = refit_tarin_orbital_architecture(
                dict(enumerate(points)), planner_columns, set(eligible), fit_contact, signed_globe, label, previous_offsets,
            )
        elif orbital_architecture:
            offsets, diagnostics = plan_tarin_orbital_architecture(dict(enumerate(points)), planner_columns,
                                                                   set(eligible), fit_contact, signed_globe, label)
        elif orbital_form:
            offsets, diagnostics = plan_tarin_orbital_form(dict(enumerate(points)), planner_columns, set(eligible),
                                                           fit_contact, signed_globe, label.split('_')[0])
        elif faired_wrap:
            offsets, diagnostics = plan_tarin_lower_rim_wrap(dict(enumerate(points)), planner_rails,
                                                            blocked, set(dry), label, prior_offsets)
        elif lower_wrap:
            variant = 'release' if label == 'release' else 'wrap'
            offsets, diagnostics = plan_tarin_lower_rim_wrap(dict(enumerate(points)), planner_rails,
                                                            blocked, set(dry), variant)
        else:
            offsets, diagnostics = plan_tarin_lid_relief(dict(enumerate(points)), registered_rows,
                                                         profiles, set(dry), strength)
        scale = strength if balanced_wrap or orbital_form else 1.
        moves = {i: Vector(delta) * scale for i, delta in offsets.items() if Vector(delta).length * scale > 1e-8}
        if orbital_form and scale < 1.:
            for i in moves.keys() & moveable_wet.keys():
                point = points[i]
                d = moves[i]
                seated = seat_scaled_motion(moveable_wet[i], point, d)
                moves[i] = seated-point
        assert moves and set(moves) <= eligible.keys()
        if lid_sections:
            assert all(v.x == v.z == 0. and isfinite(v.y) and abs(v.y) <= .003501 for v in moves.values())
        elif orbital_architecture:
            assert all(all(map(isfinite, v)) and v.length <= .004201 and hypot(v.x, v.z) <= .002801
                       for v in moves.values())
            assert all(v.length <= .002301 and hypot(v.x, v.z) <= .001851
                       for i, v in moves.items() if i in moveable_wet)
        elif orbital_form:
            assert all(all(map(isfinite, v)) and v.length <= .003201 and hypot(v.x, v.z) <= .001851
                       for v in moves.values())
            assert all(v.length <= .002351 and hypot(v.x, v.z) <= .001701
                       for i,v in moves.items() if i in moveable_wet)
        elif lower_wrap:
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
                         if set(faces[f]).intersection(moves) and
                         (not orbital_form or lid_sections or set(faces[f]).isdisjoint(wet)))
            for side, eye in source_eyes.items()
        }
        new_clearance = {i: signed_clearance(source_eyes[eligible[i]][-1], measured[i])[0] for i in moves}
        penetrations = {i: [clearance[i]*1000., value*1000.] for i, value in new_clearance.items()
                        if i in dry and value < min(-.00005, clearance[i]-.000075)}
        wet_error_mm = max((1000.*abs(value-clearance[i]) for i,value in new_clearance.items() if i in moveable_wet),
                           default=0.)
        visibility = sight(surface, source_eyes)
        dense = sight(surface, source_eyes, profile_scale=3, profile_only=True)
        if orbital_form:
            witnesses = aperture_witnesses(measured, registered_rows)
            if orbital_architecture:
                witnesses['dry_band_visibility'] = measured_rim(changed, globe_trees, shape_keys + 1)
            if lid_sections:
                witnesses['dry_sections'] = dry_sections(measured, registered_rows)
        elif lower_wrap:
            witnesses = measured_rim(changed, globe_trees, shape_keys + 1)
        else:
            witnesses = relief_witnesses(changed, registered_rows)
        mouth = oral_counts(surface)
        receipt = candidate_receipt()
        geometry = receipt['geometry']
        checks = {
            ('same_topology_and_protected_wet_margins' if orbital_form else 'same_topology_and_wet_margins'): changed_faces == faces
                and all(measured[i] == points[i] for i in wet - moveable_wet.keys()),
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
        if orbital_form:
            checks['same_iris_coverage_and_aperture_read'] = (
                all(.87 * old['samples'] <= visibility[view]['samples'] <= 1.14 * old['samples'] + 2
                    and visibility[view]['iris'] >= .90 * old['iris']
                    and max(visibility[view]['components'][1:], default=0) <= 3
                    for view,old in source_visibility.items())
                and all(row['iris'] >= .90 * source_dense[view]['iris']
                        and .84 * source_dense[view]['samples'] <= row['samples'] <= 1.14 * source_dense[view]['samples']
                        and max(row['components'][1:], default=0) <= 4 for view, row in dense.items())
            )
            checks['same_wet_globe_seating'] = wet_error_mm <= .025
            if orbital_architecture:
                checks['same_brow_scar_contact'] &= all(
                    component_pairs(changed, brow) == component_pairs(source, brow) for brow in brows.values()
                )
                checks['same_iris_coverage_and_aperture_read'] = all(
                    .80 * old['samples'] <= visibility[view]['samples'] <= 1.20 * old['samples'] + 3
                    and visibility[view]['iris'] >= .83 * old['iris']
                    and max(visibility[view]['components'][1:], default=0) <= 3
                    for view, old in source_visibility.items() if not view.endswith('/side')
                )
                checks['no_detached_profile_globe'] = all(
                    0 < row['iris'] and row['samples'] <= 1.15 * source_dense[view]['samples'] + 6
                    and max(row['components'][1:], default=0) <= 4
                    for view, row in dense.items()
                )
        if lid_sections:
            checks['same_iris_coverage_and_aperture_read'] = (
                all(.92 * old['samples'] <= visibility[view]['samples'] <= 1.08 * old['samples'] + 3
                    and visibility[view]['iris'] >= .95 * old['iris']
                    and max(visibility[view]['components'][1:], default=0) <= 3
                    for view, old in source_visibility.items() if not view.endswith('/side'))
                and all(row['iris'] >= .98 * source_dense[view]['iris']
                        and row['samples'] <= 1.07 * source_dense[view]['samples'] + 6
                        and max(row['components'][1:], default=0) <= 4 for view, row in dense.items())
            )
            checks['unchanged_aperture_projection'] = all(
                witnesses[side] == source_witnesses[side] for side in ('L', 'R')
            )
        elif not orbital_form and not lower_wrap:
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
        if orbital_form:
            result['wet_globe_max_error_mm'] = wet_error_mm
        if balanced_wrap or faired_wrap or orbital_form:
            result['largest_triangle_turns'] = sharp_triangles(points, measured, triangles, moves.keys())
        if selection:
            assert result['technical_pass']
            assert all(selection[k] == value for k, value in json.loads(json.dumps(result)).items())
            candidate_snapshot = receipt
            assert not Path(save_path).exists()
            bpy.ops.wm.save_as_mainfile(filepath=save_path, copy=True, compress=True)
        elif result['technical_pass']:
            result['renders'] = render_lid_turn(label)
        elif orbital_refit and label == 'taper' and [k for k,v in checks.items() if not v] == [
            'same_iris_coverage_and_aperture_read',
        ]:
            result['diagnostic_only'] = True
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
