from hashlib import sha256
from itertools import groupby
from math import isfinite
from pathlib import Path

from mathutils import Vector
from mathutils.bvhtree import BVHTree


SEAM_MACRO_FOCUS = {'target': [0., -.075, 1.5837], 'offset': [0., -.184, .006], 'lens': 96.}


def seam_samples(mesh, expected=None):
    return {
        name: trace_mouth_seam(mesh, Vector((angle, 1., 0.)).normalized(), expected[name] if expected else None)
        for name, angle in (('front', 0.), ('right', .25), ('left', -.25))
    }


def summarize_seam(scans):
    summary = {}
    for view, trace in scans.items():
        columns = trace['opening_columns']
        summary[view] = {
            'gap_samples': trace['gap_samples'], 'area_mm2': trace['gap_area_mm2'],
            'sample_signature': trace['sample_signature'],
            'left_outer_gap_samples': sum(len(row['sampled_z_mm']) for row in columns if row['x_mm'] < -4),
            'right_outer_gap_samples': sum(len(row['sampled_z_mm']) for row in columns if row['x_mm'] > 4),
            'middle_gap_samples': sum(len(row['sampled_z_mm']) for row in columns if abs(row['x_mm']) <= 4),
            'peak_left_thickness_mm': max((row['sampling_thickness_mm'] for row in columns if row['x_mm'] < -4),
                                          default=0),
            'peak_right_thickness_mm': max((row['sampling_thickness_mm'] for row in columns if row['x_mm'] > 4),
                                           default=0),
        }
    return summary


def render_seam_detail(label):
    name = 'mouth_seam'
    close = {name: SEAM_MACRO_FOCUS}
    renders = []
    for mode in ('clay', 'lookdev'):
        result = bt.render_standard_views(
            scene, render_dir, label+'_seam_'+mode, views=[name], res=(960, 720), samples=16,
            mode=mode, focus_boxes=close, use_gpu=True, verify_framing=True, comparison_bounds=frame,
        )
        renders.extend(result['renders'])
    return [r | {'sha256': sha256(Path(r['path']).read_bytes()).hexdigest()} for r in renders]


body = scene.objects['SM_BaseBody']
eyes = {side: scene.objects['SM_Eye_Seated_' + side] for side in orbits}
assert candidate_receipt() == {'geometry': expected_geometry, 'optics': expected_optics}
source = measure_mesh(body)
points, triangles, _, faces, _ = source
pairs = {'image_left': (8653, 8652), 'image_right': (9491, 9490)}
allowed = {i for pair in pairs.values() for i in pair}
assert allowed.issubset(seam_witness_points)
assert all((points[i] * 1000 - Vector(seam_witness_points[i])).length < .00003 for i in allowed)
before_scans = seam_samples(source, expected_geometry['mouth_aperture'])
baseline = summarize_seam(before_scans)
old_overlap = geometrical_overlap(source, range(len(points)))
focus = bc.face_focus_boxes(scene)
detail = {n: MOUTH_DETAIL_CAMERAS[n] for n in ('muzzle_frontal', 'muzzle_profile')}
frame = {'min': [-.537, -.2685, 0.], 'max': [.537, .2685, 1.79], 'center': [0., 0., .895],
         'size': [1.074, .537, 1.79]}
snapshot = None
if form_label == 'source':
    outcome = {'label': 'source', 'technical_pass': True, 'seam': baseline,
               'renders': render_seam_detail('source')}
else:
    if seam_outer:
        outer_allowed = {i for i, (x, y, z) in enumerate(points)
                         if .010 <= abs(x) <= .021 and -.083 <= y <= -.061 and 1.5805 <= z <= 1.587}
        assert outer_allowed.isdisjoint(allowed)
        adjacency = {i: [] for i in range(len(points))}
        for edge in body.data.edges:
            a, b = edge.vertices
            adjacency[a].append(b)
            adjacency[b].append(a)
        offsets, diagnostics = refine_tarin_seam_contact(dict(enumerate(points)), adjacency, outer_allowed, form_label)
        outer = {i: Vector(v) for i, v in offsets.items() if Vector(v).length > 1e-9}
        assert outer and outer.keys() <= outer_allowed
        assert all(all(map(isfinite, v)) and v.x == 0 and abs(v.y) <= .00120001 and abs(v.z) <= .00018001
                   for v in outer.values())
        moves = {i: Vector(offset) for i, offset in verified_inner_seam_offsets.items()} | outer
        movable_sides = tuple(pairs)
        wide_before = wide_contact_scan(source[-1])
    else:
        offsets, diagnostics = plan_tarin_seam_contact(dict(enumerate(points)), allowed, pairs, form_label)
        moves = {i: Vector(v) for i, v in offsets.items() if Vector(v).length > 1e-9}
        movable_sides = ('image_left',) if form_label == 'focal' else tuple(pairs)
        assert set(moves) == {i for side in movable_sides for i in pairs[side]}
        assert all(isfinite(v.z) and v.x == 0 and v.y == 0 and abs(v.z) <= .000085001 for v in moves.values())
        assert all(moves[pairs[side][0]].z < 0 < moves[pairs[side][1]].z for side in movable_sides)
    key = build_shape(body, 'Tarin Vey fitted inner lip seam contact', moves)
    try:
        bpy.context.view_layer.update()
        changed = measure_mesh(body)
        actual = changed[0]
        report = summarize_seam(seam_samples(changed))
        delta = {i: (actual[i] - points[i]) * 1000 for i in moves}
        assert all((delta[i] - moves[i] * 1000).length < .0003 for i in moves)
        gaps = {
            side: [(points[a].z - points[b].z) * 1000, (actual[a].z - actual[b].z) * 1000]
            for side, (a, b) in pairs.items()
        }
        overlap = sorted(geometrical_overlap(changed, range(len(points))) - old_overlap)
        minimum = normal_alignment(points, actual, triangles, moves)
        receipt = candidate_receipt()
        geometry = receipt['geometry']
        checks = {
            'exact_untouched_vertices_and_faces': changed[3] == faces
                and all(after == before for i, (before, after) in enumerate(zip(points, actual, strict=True))
                        if i not in moves),
            'no_new_intersections_or_face_reversals': not overlap and minimum > .5,
            'small_positive_pair_clearance': all(.0248 <= gaps[side][1] < gaps[side][0] for side in movable_sides),
            'less_left_gap_in_all_three_views': all(
                row['left_outer_gap_samples'] < baseline[view]['left_outer_gap_samples']
                and row['gap_samples'] < baseline[view]['gap_samples'] for view, row in report.items()
            ),
            'same_or_tighter_remaining_seam': all(
                row['middle_gap_samples'] <= baseline[view]['middle_gap_samples'] + 1
                and row['right_outer_gap_samples'] <= baseline[view]['right_outer_gap_samples']
                for view, row in report.items()
            ),
            'retained_body_keys_skin_optics_and_other_meshes':
                geometry['shape_keys'][:-1] == expected_geometry['shape_keys']
                and geometry['skin_finish'] == expected_skin and receipt['optics'] == expected_optics
                and geometry['other_meshes'] == expected_geometry['other_meshes']
                and all(geometry['temple_uv'][k] == expected_uv[k] for k in ('uv_layer_sha256', 'packed_image_sha256')),
        }
        if seam_outer:
            wide_after = wide_contact_scan(changed[-1])
            checks['preserved_outer_mouth_closure'] = all(
                row['area_mm2'] <= wide_before[view]['area_mm2'] + .000001
                and row['max_column_gap_mm'] <= wide_before[view]['max_column_gap_mm'] + .050001
                for view, row in wide_after.items()
            )
        outcome = {
            'label': form_label, 'technical_pass': all(checks.values()), 'checks': checks,
            'seam': report, 'mouth_aperture': geometry['mouth_aperture'], 'pair_gaps_mm': gaps,
            'new_overlaps': overlap, 'minimum_normal_dot': minimum,
            'verified_offsets_mm': {i: list(v) for i, v in delta.items()}, 'native_diagnostics': diagnostics,
        }
        if seam_outer:
            outcome['wide_contact'] = wide_after
            outcome['outer_moved_vertex_count'] = len(outer)
        if selection:
            assert outcome['technical_pass'] and all(selection[k] == v for k, v in json.loads(json.dumps(outcome)).items())
            assert not Path(save_path).exists()
            snapshot = receipt
            bpy.ops.wm.save_as_mainfile(filepath=save_path, copy=True, compress=True)
        elif outcome['technical_pass']:
            outcome['renders'] = render_finish(form_label) + render_seam_detail(form_label)
    finally:
        body.shape_key_remove(key)
        body.update_tag(refresh={'DATA'})
        bpy.context.view_layer.update()
assert candidate_receipt() == {'geometry': expected_geometry, 'optics': expected_optics}
with open(report_path, 'x') as stream:
    json.dump({'source_restored': True, 'variants': [outcome], 'candidate_snapshot': snapshot}, stream)
print('__ORCH_JSON__:' + json.dumps({'source_restored': True, 'technical_pass': outcome['technical_pass']}))
