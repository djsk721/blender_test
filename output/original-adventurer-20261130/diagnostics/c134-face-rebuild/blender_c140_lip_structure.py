from collections import deque
from hashlib import sha256
from math import hypot, isfinite
from pathlib import Path
from statistics import median

from mathutils import Vector
from mathutils.geometry import barycentric_transform


def seam_stations(tree):
    direction = Vector((0., 1., 0.))
    output = {}
    for x in range(-24, 25, 2):
        section = []
        for station in range(64):
            z = 1579. + station * .125
            hit = tree.ray_cast(Vector((x * .001, -.225, z * .001)), direction, .20)[0]
            if hit is not None:
                section.append((round(hit.y * 1000., 6), z))
        y, z = max(section)
        output[x] = {'seam_z_mm': z, 'seam_y_mm': y}
    return output


def line_relief(seam):
    peaks = {side: median(seam[x * side]['seam_z_mm'] for x in (4, 6, 8, 10)) for side in (-1, 1)}
    return {str(side): height - seam[0]['seam_z_mm'] for side, height in peaks.items()}


def wide_contact_scan(tree):
    results = {}
    for view, angle in (('front', 0.), ('right', .25), ('left', -.25)):
        direction = Vector((angle, 1., 0.)).normalized()
        gaps_by_column = []
        first_gaps = []
        for i in range(-180, 181):
            gaps = 0
            for j in range(201):
                x_mm, z_mm = .1 * i, 1578. + .05 * j
                origin = Vector((x_mm * .001, -.077, z_mm * .001)) - direction * .145
                hit = tree.ray_cast(origin, direction, .24)[0]
                if hit is None or hit.y > -.044:
                    gaps += 1
                    if len(first_gaps) < 12:
                        first_gaps.append((x_mm, z_mm))
            gaps_by_column.append(gaps)
        results[view] = {
            'gap_samples': sum(gaps_by_column), 'area_mm2': sum(gaps_by_column) * .005,
            'max_column_gap_mm': max(gaps_by_column) * .05, 'first_gap_positions_mm': first_gaps,
        }
    return results


body = scene.objects['SM_BaseBody']
source = ear_foundation_snapshot(scene)
assert source == expected_geometry and temple_uv_snapshot(scene) == expected_uv
assert skin_finish_snapshot(scene, expected_skin) == expected_skin
mesh = measure_mesh(body)
points, triangles, _, faces, surface = mesh
assert len(points) == len(body.data.vertices) == 13099
vertex_ids = range(len(points))
anchor_ids = {i for i in expected_contact if list(points[i] * 1000.) == expected_contact[i]}
assert len(anchor_ids) == len(expected_contact) == 15
eye_ids = {i for rows in orbits.values() for row in rows for i in row if i is not None}
allowed = {i for i, point in enumerate(points)
           if abs(point.x) < .032 and 1.565 < point.z < 1.602 and -.107 < point.y < -.040}
assert len(allowed) > 130 and anchor_ids <= allowed and allowed.isdisjoint(eye_ids)
old_overlaps = geometrical_overlap(mesh, vertex_ids)
eyes = {side: measure_mesh(scene.objects['SM_Eye_Seated_' + side]) for side in orbits}
eye_uv = {side: triangle_texture_coordinates(scene.objects['SM_Eye_Seated_' + side], sample[1])
          for side, sample in eyes.items()}
focus = bc.face_focus_boxes(scene)
frame = {'min': [-.537, -.2685, 0.], 'max': [.537, .2685, 1.79],
         'center': [0., 0., .895], 'size': [1.074, .537, 1.79]}
detail = MOUTH_DETAIL_CAMERAS
source_visibility = sight(surface, eyes)
source_seam = seam_stations(surface)
source_relief = line_relief(source_seam)
source_scan = wide_contact_scan(surface)
basis = body.data.shape_keys.reference_key
key = body.shape_key_add(name='Tarin Vey continuous sculpted lip contact', from_mix=False)
key.relative_key = basis
key.value = 1.
inverse = body.matrix_world.to_3x3().inverted()
results = []
candidate_snapshot = None
trials = [(selection['label'], selection['strength'])] if selection else [('moderate', .68), ('full', 1.)]
try:
    for label, strength in trials:
        raw, diagnostics = plan_tarin_lip_structure(dict(enumerate(points)), allowed, strength)
        assert raw and set(raw) <= allowed
        offsets = {i: Vector(values) for i, values in raw.items()}
        assert all(all(map(isfinite, d)) and d.length <= .003401 and abs(d.x) <= .000701 and abs(d.z) <= .002701
                   for d in offsets.values())
        for i, vertex in enumerate(key.data):
            vertex.co = basis.data[i].co + inverse @ offsets.get(i, Vector())
        body.update_tag(refresh={'DATA'})
        bpy.context.view_layer.update()

        changed = measure_mesh(body)
        measured = changed[0]
        assert max((after - before - offsets.get(i, Vector())).length
                   for i, (after, before) in enumerate(zip(measured, points, strict=True))) < 7e-7
        closure = oral_counts(changed[-1])
        wide_scan = wide_contact_scan(changed[-1])
        seam = seam_stations(changed[-1])
        relief = line_relief(seam)
        visibility = sight(changed[-1], eyes)
        overlap = sorted(geometrical_overlap(changed, vertex_ids) - old_overlaps)
        alignment = normal_alignment(points, measured, triangles, offsets.keys())
        stable_uv = temple_uv_snapshot(scene)
        skin = skin_finish_snapshot(scene, expected_skin)
        contact_deltas = {i: list((measured[i] - points[i]) * 1000.) for i in sorted(anchor_ids)}
        checks = {
            'same_topology_and_untouched_face_exact': changed[3] == faces and
                all(measured[i] == points[i] for i in vertex_ids if i not in allowed),
            'all_orbit_vertices_and_visibility_exact': visibility == source_visibility and
                all(measured[i] == points[i] for i in eye_ids),
            'independent_meshes_unchanged': all(bc.evaluated_mesh_fingerprint(scene.objects[n]) == value
                                                for n, value in source['other_meshes'].items()),
            'skin_and_shape_key_graph_preserved': skin == expected_skin and
                stable_uv['body_shape_keys'][:-1] == source['shape_keys'] and
                all(stable_uv[n] == expected_uv[n] for n in ('uv_layer_sha256', 'packed_image_sha256')),
            'no_increase_in_oral_gap_area_or_thickness': all(
                closure[view]['area_mm2'] <= source['mouth_aperture'][view]['area_mm2'] + .050001 and
                result['area_mm2'] <= source_scan[view]['area_mm2'] + .050001 and
                result['max_column_gap_mm'] <= source_scan[view]['max_column_gap_mm'] + .050001
                for view, result in wide_scan.items()
            ),
            'no_new_surface_intersections_or_inversion': not overlap and alignment > .20,
            'coherent_lip_contact_deformation': sum(Vector(d).length > .20 for d in contact_deltas.values()) >= 7,
        }
        if collision_guard:
            checks['prior_crossing_face_vertices_exact'] = all(measured[i] == points[i] for i in collision_guard)
        result = {
            'label': label, 'strength': strength, 'technical_pass': all(checks.values()), 'checks': checks,
            'moved_vertices': sum(d.length > 1e-8 for d in offsets.values()),
            'contact_deltas_mm': contact_deltas, 'mouth_aperture': closure, 'wide_scan': wide_scan,
            'mouth_sections': sample_lip_depths(changed[-1]), 'seam_stations': seam,
            'median_crest_above_centre_mm': relief, 'visibility': visibility,
            'minimum_normal_alignment': alignment, 'new_overlap': overlap,
            'overlap_vertices_mm': {i: list(points[i] * 1000.) for pair in overlap for face in pair for i in face},
            'offsets_mm': {i: list(d * 1000.) for i, d in offsets.items()}, 'native_diagnostics': diagnostics,
        }
        if selection:
            measured_again = json.loads(json.dumps(result))
            assert result['technical_pass'] and all(selection[n] == v for n, v in measured_again.items())
            candidate_snapshot = ear_foundation_snapshot(scene)
            candidate_snapshot['temple_uv'] = stable_uv
            candidate_snapshot['skin_finish'] = skin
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
    results.insert(0, {
        'label': 'source', 'technical_pass': True, 'mouth_aperture': source['mouth_aperture'],
        'wide_scan': source_scan, 'mouth_sections': sample_lip_depths(surface), 'seam_stations': source_seam,
        'median_crest_above_centre_mm': source_relief, 'visibility': source_visibility, 'renders': render_views('source'),
    })
with open(report_path, 'x') as stream:
    json.dump({'source_restored': True, 'eligible': len(allowed), 'contact_anchors': len(anchor_ids),
               'preserved_collision_witness_vertices': sorted(collision_guard),
               'candidate_snapshot': candidate_snapshot, 'variants': results}, stream)
print('__ORCH_JSON__:' + json.dumps({
    'source_restored': True, 'passing_variants': [row['label'] for row in results if row['technical_pass']],
}))
