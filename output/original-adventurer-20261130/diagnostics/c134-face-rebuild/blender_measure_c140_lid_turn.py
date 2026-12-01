from hashlib import sha256
from pathlib import Path

from mathutils import Vector
from mathutils.bvhtree import BVHTree


LID_TURN_DETAIL_CAMERAS = {
    'eyes_three_quarter': {'target': [0., -.054, 1.655], 'offset': [.145, -.265, .012], 'lens': 78.},
    'eyes_far_quarter': {'target': [0., -.053, 1.655], 'offset': [-.178, -.231, .008], 'lens': 78.},
    'orbital_profile': {'target': [.033, -.055, 1.657], 'offset': [.320, -.028, .010], 'lens': 77.},
    'eye_corners': {'target': [0., -.057, 1.653], 'offset': [.010, -.285, .006], 'lens': 82.},
}


def measure_lid_turn(points, skin, globes, rim_rows, triangle_faces=None):
    profiles = {}
    for side, columns in rim_rows.items():
        reverse = points[columns[16][7]].z < points[columns[48][7]].z
        full = {}
        for c in range(64):
            native_c = (-c if reverse else c) % 64
            ids = columns[native_c]
            anchor = points[ids[7]]
            axis = points[ids[3]] - anchor
            axis.y = 0.
            axis.normalize()
            globe = globes[side]
            readings = {}
            for r, i in enumerate(ids):
                if i is None:
                    continue
                p = points[i]
                hit, normal, _, _ = globe.find_nearest(p)
                readings[r] = {
                    'id': i, 'outward_mm': (p - anchor).dot(axis) * 1000.,
                    'anterior_mm': (anchor.y - p.y) * 1000.,
                    'signed_clearance_mm': (p - hit).dot(normal) * 1000.,
                    'relative_xz_mm': [(p.x - anchor.x) * 1000., (p.z - anchor.z) * 1000.],
                }
            rays = []
            for j in range(1, 41):
                station = anchor + axis * (.00025 * j)
                direction = Vector((0., 1., 0.))
                origin = Vector((station.x, -.220, station.z))
                hit, normal, triangle, _ = skin.ray_cast(origin, direction, .260)
                globe_hit = globe.ray_cast(origin, direction, .260)[0]
                if hit is not None:
                    rays.append({
                        'outward_mm': j * .25, 'skin_depth_mm': hit.y * 1000., 'normal': list(normal),
                        'skin_above_globe_mm': (globe_hit.y - hit.y) * 1000. if globe_hit is not None else None,
                    })
                    if triangle_faces is not None:
                        rays[-1]['skin_polygon'] = triangle_faces[triangle]
            full[c] = {'native_column': native_c, 'rim_xyz_mm': list(anchor * 1000.),
                       'axis_xz': [axis.x, axis.z], 'rails': readings, 'projected_samples': rays}
        profiles[side] = full
    return profiles


body = scene.objects['SM_BaseBody']
assert bc.evaluated_mesh_fingerprint(body) == expected['body_evaluated_geometry']
points, _, polygon_by_triangle, polygons, skin = measure_mesh(body)
globes = {side: measure_mesh(scene.objects['SM_Eye_Seated_' + side])[-1] for side in rails}
profiles = measure_lid_turn(points, skin, globes, rails, polygon_by_triangle if trace_surface_faces else None)
frame = {'min': [-.537, -.2685, 0.], 'max': [.537, .2685, 1.79],
         'center': [0., 0., .895], 'size': [1.074, .537, 1.79]}

renders = bt.render_standard_views(
    scene, atlas_render_dir, 'source', views=list(LID_TURN_DETAIL_CAMERAS), res=(672, 624), samples=12,
    focus_boxes=LID_TURN_DETAIL_CAMERAS, use_gpu=False, mode='clay', verify_framing=True, comparison_bounds=frame,
)['renders']
for render in renders:
    render['sha256'] = sha256(Path(render['path']).read_bytes()).hexdigest()
counts = {'shape_keys': len(body.data.shape_keys.key_blocks),
          'stations': sum(len(data) for data in profiles.values()),
          'rails': sum(len(row['rails']) for data in profiles.values() for row in data.values()),
          'new_closeups': len(renders)}
report = {'profiles': profiles, 'render_evidence': renders, 'summary': counts}
if trace_surface_faces:
    used = {ray['skin_polygon'] for cols in profiles.values() for row in cols.values()
            for ray in row['projected_samples']}
    report['skin_polygon_vertices'] = {i: polygons[i] for i in sorted(used)}
    report['skin_vertices_world_mm'] = {i: list(points[i]*1000.)
                                       for i in sorted({v for face in used for v in polygons[face]})}
    counts['traced_skin_polygons'] = len(used)
with open(report_path, 'x') as stream:
    json.dump(report, stream)
print('__ORCH_JSON__:' + json.dumps(counts))
