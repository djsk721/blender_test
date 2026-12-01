from collections import Counter

from mathutils import Vector
from mathutils.bvhtree import BVHTree


def trace_canthus_occlusion(scene, body_sample, rails, fixed_samples=None):
    points, _, owners, faces, skin = body_sample
    front = Vector((0., 1., 0.))
    results = {}
    population = {}
    for side, sign in (('L', 1.), ('R', -1.)):
        globe = scene.objects['SM_Eye_Seated_' + side]
        tree = measure_mesh(globe)[-1]
        arc = [points[row[7]] for row in rails[side]]
        medial = min(arc, key=lambda q: sign*q.x)
        lateral = max(arc, key=lambda q: sign*q.x)
        height = min(p.z for p in arc), max(p.z for p in arc)
        labels = {i: (c, r) for c, row in enumerate(rails[side]) for r, i in enumerate(row)}

        def fraction(x):
            return (x-medial.x)/(lateral.x-medial.x)

        def classify(polygon, q):
            registrations = [labels[i] for i in faces[polygon] if i in labels]
            if not registrations:
                return 'nasal_wall' if fraction(q.x) < .21 else 'unregistered_skin'
            r = max(r for _, r in registrations)
            if fraction(q.x) < .23:
                return 'medial_wet_edge' if r >= 7 else 'medial_dry_fold'
            if fraction(q.x) > .77:
                return 'lateral_wet_edge' if r >= 7 else 'lateral_dry_fold'
            level = medial.z + fraction(q.x)*(lateral.z-medial.z)
            return 'upper_lid' if q.z > level else 'lower_lid'

        surface = [] if fixed_samples is None else fixed_samples[side]
        if fixed_samples is None:
            step = .00045
            for ix in range(1, int(abs(lateral.x-medial.x)/step)):
                x = medial.x + sign*step*ix
                for iz in range(1, int((height[1]-height[0])/step)):
                    z = height[0]+step*iz
                    origin = Vector((x, -.21, z))
                    optic, _, _, eye_depth = tree.ray_cast(origin, front, .26)
                    skin_depth = skin.ray_cast(origin, front, .26)[3]
                    if optic is not None and (skin_depth is None or eye_depth+.00002 < skin_depth):
                        surface.append(optic)
        population[side] = surface
        profiles = {}
        for angle, distance in (('portrait_near', .144), ('portrait_far', -.144), ('steep_far', -.178)):
            camera = Vector((sign*distance, -.286, 1.664))
            bins = {name: Counter() for name in ('medial', 'central', 'lateral')}
            blockers = Counter()
            examples = {}
            for q in surface:
                zone = 'medial' if fraction(q.x) < .33 else 'lateral' if fraction(q.x) > .67 else 'central'
                d = q-camera
                direction = d.normalized()
                eye_hit, _, _, eye_depth = tree.ray_cast(camera, direction, d.length+.001)
                if eye_hit is None or (eye_hit-q).length > .00014:
                    bins[zone]['globe_turns_away'] += 1
                    continue
                hit, _, triangle, skin_depth = skin.ray_cast(camera, direction, eye_depth+.0001)
                if hit is None or skin_depth+.00002 >= eye_depth:
                    bins[zone]['visible'] += 1
                    continue
                polygon = owners[triangle]
                region = classify(polygon, hit)
                bins[zone][region] += 1
                if zone == 'medial':
                    blockers[polygon] += 1
                    examples[polygon] = {'zone': region, 'occluder_world_mm': [round(v*1000., 3) for v in hit],
                                         'globe_sample_world_mm': [round(v*1000., 3) for v in q],
                                         'distance_in_front_of_globe_mm': (eye_depth-skin_depth)*1000.,
                                         'vertices': list(faces[polygon]),
                                         'registered_rails': {i: list(labels[i]) for i in faces[polygon] if i in labels}}
            assert sum(c.total() for c in bins.values()) == len(surface)
            profiles[angle] = {'camera_world_mm': [v*1000. for v in camera], 'samples_by_zone': bins,
                               'frequent_medial_occluders': [examples[i] | {'polygon': i, 'hits': count}
                                                              for i, count in blockers.most_common(24)]}
        results[side] = {'front_open_samples': len(surface), 'profiles': profiles}
    return results, population


body = scene.objects['SM_BaseBody']
assert bc.evaluated_mesh_fingerprint(body) == expected['body_evaluated_geometry']
for side in rails:
    globe = scene.objects['SM_Eye_Seated_' + side]
    assert bc.evaluated_mesh_fingerprint(globe) == expected['other_meshes'][globe.name]
results, _ = trace_canthus_occlusion(scene, measure_mesh(body), rails)
with open(report_path, 'x') as output:
    json.dump(results, output)
print('__ORCH_JSON__:' + json.dumps({
    'shape_keys': len(body.data.shape_keys.key_blocks),
    'front_open_samples': {side: row['front_open_samples'] for side, row in results.items()},
}))
