from hashlib import sha256
from math import cos, radians, sin
from pathlib import Path

from mathutils import Vector
from mathutils.bvhtree import BVHTree


MALAR_JAW_CAMERAS = {
    'malar_oblique': {'target': [.036, -.055, 1.603], 'offset': [.188, -.252, .025], 'lens': 74.},
    'malar_other_quarter': {'target': [-.036, -.055, 1.603], 'offset': [-.188, -.252, .025], 'lens': 74.},
    'mandible_three_quarter': {'target': [.040, -.034, 1.577], 'offset': [.252, -.229, -.010], 'lens': 76.},
    'mandible_profile': {'target': [.042, -.035, 1.576], 'offset': [.308, -.027, -.015], 'lens': 75.},
}


def sample_cheek_charts(tree):
    charts = {}
    for side, sign in (('L', 1.), ('R', -1.)):
        charts[side] = {}
        for angle, u_values in ((0, range(18, 73, 3)), (48, range(-24, 67, 3)), (90, range(-72, 25, 3))):
            theta = radians(angle)
            outward = Vector((sign * sin(theta), -cos(theta), 0.))
            horizontal = Vector((sign * cos(theta), sin(theta), 0.))
            chart = {}
            for z in range(1548, 1648, 3):
                for u in u_values:
                    origin = outward * .22 + horizontal * (u * .001) + Vector((0., 0., z * .001))
                    hit, normal, _, distance = tree.ray_cast(origin, -outward, .27)
                    if hit is None:
                        continue
                    chart[f'{u},{z}'] = {
                        'world_mm': [round(v * 1000., 4) for v in hit],
                        'normal': [round(v, 5) for v in normal],
                        'depth_mm': round(220. - distance * 1000., 4),
                    }
            charts[side][str(angle)] = chart
    return charts


body = scene.objects['SM_BaseBody']
assert bc.evaluated_mesh_fingerprint(body) == expected_head
_, _, _, _, skin = measure_mesh(body)
charts = sample_cheek_charts(skin)
frame = {'min': [-.537, -.2685, 0.], 'max': [.537, .2685, 1.79],
         'center': [0., 0., .895], 'size': [1.074, .537, 1.79]}
renders = bt.render_standard_views(
    scene, output_renders, 'source', views=list(MALAR_JAW_CAMERAS), res=(672, 624), samples=12,
    focus_boxes=MALAR_JAW_CAMERAS, use_gpu=False, mode='clay', verify_framing=True, comparison_bounds=frame,
)['renders']
for render in renders:
    render['sha256'] = sha256(Path(render['path']).read_bytes()).hexdigest()
with open(report_path, 'x') as stream:
    json.dump({'charts': charts, 'renders': renders, 'step_mm': 3}, stream)
counts = {side: sum(len(rows) for rows in tables.values()) for side, tables in charts.items()}
print('__ORCH_JSON__:' + json.dumps({
    'left_samples': counts['L'], 'right_samples': counts['R'], 'details': len(renders),
}))
