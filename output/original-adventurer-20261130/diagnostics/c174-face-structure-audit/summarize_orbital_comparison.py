from hashlib import sha256
import json
from math import dist
from pathlib import Path
from statistics import median


directory = Path(__file__).resolve().parent
source = directory / 'reopened-orbital-construction.json'
artifact = json.loads(source.read_text())
checkpoints = artifact['checkpoints']
first, second = [checkpoints[key]['measurements'] for key in ('ckpt_174', 'ckpt_134')]
comparison = {}
for side in ('L', 'R'):
    a = first['eyes'][side]
    b = second['eyes'][side]
    assert a['quads_confirmed'] == b['quads_confirmed'] == 768
    assert len(a['columns']) == len(b['columns']) == 64
    assert a['inner_column'] == b['inner_column'] and a['outer_column'] == b['outer_column']
    displacement = {}
    for rail in range(13):
        values = [
            dist(first['orbital_vertex_coordinates_and_weights'][str(x['vertex_ids'][rail])]['world_mm'],
                 second['orbital_vertex_coordinates_and_weights'][str(y['vertex_ids'][rail])]['world_mm'])
            for x, y in zip(a['columns'], b['columns'], strict=True)
        ]
        displacement[rail] = {'median_mm': round(median(values), 5), 'max_mm': round(max(values), 5)}
    sections = {}
    for label, eye in [('ckpt_174', a), ('ckpt_134', b)]:
        classes = {}
        for name, top in [('upper_middle', True), ('lower_middle', False)]:
            arc = [col for col in eye['columns'] if .3 <= col['fraction_inside_to_outside'] <= .7
                   and (col['upper_offset_from_canthal_line_mm'] > 0.) == top]
            classes[name] = {
                'columns': len(arc),
                'median_front_depth_mm_from_wet': {
                    i: round(-median(col['relative_rim_mm'][i][1] for col in arc), 4) for i in range(3, 8)
                },
                'median_globe_normal_clearance_mm': {
                    i: round(median(col['signed_height_above_globe_mm'][i] for col in arc), 4) for i in range(3, 9)
                },
                'median_cross_section_turn_degrees': {
                    i: round(median(col['cross_section_bends_degrees'][i - 1] for col in arc), 3) for i in range(4, 8)
                },
            }
        wet = [col['signed_height_above_globe_mm'][7] for col in eye['columns']]
        sections[label] = {
            'physical_aperture_mm': [eye['projected_width_mm'], eye['projected_height_mm']],
            'canthal_tilt_degrees': eye['canthal_tilt_degrees'],
            'wet_clearance_range_mm': [min(wet), max(wet)],
            'profiles': classes,
        }
    comparison[side] = {
        'globe_geometry_and_pose_exact_match': a['globe_geometry_sha256'] == b['globe_geometry_sha256']
                                                and a['globe_transform'] == b['globe_transform'],
        'vertex_correspondence_max_and_median_displacements': displacement, 'sections': sections,
    }
with (directory / 'measured-orbital-comparison.json').open('x') as output:
    json.dump({
        'source_measurements_sha256': sha256(source.read_bytes()).hexdigest(),
        'recorded_checkpoints': {name: item['checkpoint_sha256'] for name, item in checkpoints.items()},
        'eyes': comparison,
    }, output, indent=2)
    output.write('\n')
print({side: {
    'exact_globe': entry['globe_geometry_and_pose_exact_match'],
    'max_wet_delta_mm': entry['vertex_correspondence_max_and_median_displacements'][7]['max_mm'],
    'max_return_delta_mm': entry['vertex_correspondence_max_and_median_displacements'][8]['max_mm'],
} for side, entry in comparison.items()})
