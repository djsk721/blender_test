from collections import deque
from hashlib import sha256
from math import atan2, degrees, hypot, isfinite
from pathlib import Path

from mathutils import Vector
from mathutils.geometry import barycentric_transform


def signed_globe(side, point):
    return signed_clearance(source_eyes[side][-1], point)[0]


def fit_contact(side, point, dx, dz):
    if abs(dx) + abs(dz) < 1e-9:
        return point.copy()
    tree = source_eyes[side][-1]
    target, _ = signed_clearance(tree, point)
    guess = point + Vector((dx, 0., dz))
    for _ in range(12):
        distance, normal = signed_clearance(tree, guess)
        error = target - distance
        if abs(error) < 1.5e-6:
            return guess
        if abs(normal.y) < .06:
            break
        guess.y += max(-.00038, min(.00038, error / normal.y))
        if (guess - point).length > .0023:
            break
    return None


def local_eye_snapshot(obj):
    mesh = obj.data
    material = obj.material_slots[0].material
    image = material.node_tree.nodes['Principled BSDF'].inputs['Base Color'].links[0].from_node.image
    assert image.name == 'Tarin_Painted_Amber' and image.packed_file
    return {
        'vertices': sha256(repr([tuple(v.co) for v in mesh.vertices]).encode()).hexdigest(),
        'polygons': sha256(repr([tuple(f.vertices) for f in mesh.polygons]).encode()).hexdigest(),
        'uv': sha256(repr([tuple(x.uv) for x in mesh.uv_layers.active.data]).encode()).hexdigest(),
        'texture': sha256(image.packed_file.data).hexdigest(),
        'materials': [s.material.name for s in obj.material_slots],
    }


def triangle_texture_coordinates(obj, expected_triangles):
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    try:
        mesh.calc_loop_triangles()
        assert [tuple(t.vertices) for t in mesh.loop_triangles] == expected_triangles
        layer = mesh.uv_layers.active
        return [tuple(Vector((*layer.data[i].uv, 0.)) for i in t.loops) for t in mesh.loop_triangles]
    finally:
        evaluated.to_mesh_clear()


def connected_samples(samples):
    remaining = set(samples)
    components = []
    while remaining:
        queue = deque([remaining.pop()])
        size = 0
        while queue:
            x, y = queue.popleft()
            size += 1
            for neighbor in ((x-1,y), (x+1,y), (x,y-1), (x,y+1)):
                if neighbor in remaining:
                    remaining.remove(neighbor)
                    queue.append(neighbor)
        components.append(size)
    return sorted(components, reverse=True)


def sight(surface, globes, profile_scale=1, profile_only=False):
    traces = {}
    for side, sign in (('L',1), ('R',-1)):
        sample = globes[side]
        points, triangles, _, _, tree = sample
        target = Vector((sign*.0319, -.051, 1.655))
        for name, view, flip in (
            ('front','face_front',False), ('quarter','face_three_quarter',False),
            ('other_quarter','face_three_quarter',True), ('side','face_side',sign < 0),
        ):
            if profile_only and name != 'side':
                continue
            scale = profile_scale if name == 'side' else 1
            spacing = .00032 / scale
            spec = focus[view]
            offset = Vector(spec['offset'])
            if flip:
                offset.x = -offset.x
            camera = Vector(spec['target']) + offset
            direction = (target - camera).normalized()
            horizontal = direction.cross(Vector((0,0,1))).normalized()
            vertical = horizontal.cross(direction).normalized()
            exposed, iris = set(), set()
            for x in range(-60 * scale, 60 * scale + 1):
                for z in range(-38 * scale, 38 * scale + 1):
                    ray = (target-camera + (horizontal*x + vertical*z)*spacing).normalized()
                    hit, _, triangle, eye_depth = tree.ray_cast(camera,ray,1.4)
                    if hit is None:
                        continue
                    skin_depth = surface.ray_cast(camera,ray,1.4)[3]
                    if skin_depth is not None and skin_depth <= eye_depth + .00002:
                        continue
                    exposed.add((x,z))
                    a,b,c = (points[i] for i in triangles[triangle])
                    uv = barycentric_transform(hit,a,b,c,*eye_uv[side][triangle])
                    if hypot((uv.x-.5)*.036,(uv.y-.5)*.020) <= .00574:
                        iris.add((x,z))
            traces[f'{side}/{name}'] = {
                'samples':len(exposed),'iris':len(iris),'components':connected_samples(exposed),
            }
    return traces


def orbital_profile(points):
    output = {}
    for side, sign in (('L',1),('R',-1)):
        rows = orbits[side]
        loop = [(sign*points[row[7]].x, points[row[7]].z) for row in rows]
        edges = list(zip(loop, loop[1:]+loop[:1], strict=True))
        span = max(p[0] for p in loop)-min(p[0] for p in loop)
        samples = {}
        for fraction in (.10,.20,.50,.80,.90):
            station = min(p[0] for p in loop)+fraction*span
            values = [z+(bz-z)*(station-x)/(bx-x) for (x,z),(bx,bz) in edges
                      if min(x,bx) <= station < max(x,bx)]
            assert len(values) >= 2
            samples[str(fraction)] = 1000.*(max(values)-min(values))
        output[side] = samples
    return output


def compare_sight(new, old):
    result = {}
    for name, state in new.items():
        before = old[name]
        if name.endswith('/side'):
            # The profile defect concerns the exposed globe silhouette. Track
            # its iris coverage separately for human and independent visual review.
            result[name] = (
                state['samples'] <= before['samples'] + 3
                and max(state['components'][1:], default=0) <= 3
                and (profile_check or state['iris'] <= before['iris'] + 3)
            )
            continue
        is_far = name in {'L/other_quarter','R/quarter'}
        area = .74 if is_far else .80
        iris = .77 if is_far else .88
        result[name] = (
            state['samples'] >= area*before['samples']
            and state['iris'] >= iris*before['iris']
            and max(state['components'][1:],default=0) <= 3
        )
    return result


def render_views(label):
    images = []
    for mode in ('clay','lookdev'):
        images.extend(bt.render_standard_views(
            scene, render_dir, label+'_'+mode, views=list(focus), res=(480,600), samples=12,
            mode=mode, focus_boxes=focus, use_gpu=True, verify_framing=True, comparison_bounds=frame)['renders'])
    images.extend(bt.render_standard_views(
        scene, render_dir, label+'_detail', views=list(detail), res=(672,624), samples=12,
        mode='clay', focus_boxes=detail, use_gpu=True, verify_framing=True, comparison_bounds=frame)['renders'])
    return [r | {'sha256':sha256(Path(r['path']).read_bytes()).hexdigest()} for r in images]


body = scene.objects['SM_BaseBody']
source = ear_foundation_snapshot(scene)
assert source == expected_geometry and temple_uv_snapshot(scene) == expected_uv
assert skin_finish_snapshot(scene,expected_skin) == expected_skin
baseline = measure_mesh(body)
points, triangles, _, faces, tree = baseline
ids = list(range(len(points)))
assert len(points) == 13099
eyes = {side:scene.objects['SM_Eye_Seated_'+side] for side in orbits}
eye_origins = {side:obj.matrix_world.copy() for side,obj in eyes.items()}
eye_state = {side:local_eye_snapshot(obj) for side,obj in eyes.items()}
source_eyes = {side:measure_mesh(obj) for side,obj in eyes.items()}
eye_uv = {side:triangle_texture_coordinates(obj,source_eyes[side][1]) for side,obj in eyes.items()}
wet = {i:side for side,rows in orbits.items() for row in rows for i in row[7:]}
dry = {i:side for side,rows in orbits.items() for row in rows for i in row[1:7]}
assert set(wet).isdisjoint(dry)
wet_initial = {i:signed_globe(side,points[i]) for i,side in wet.items()}
dry_initial = {i:signed_globe(side,points[i]) for i,side in dry.items()}
source_overlaps = geometrical_overlap(baseline,ids)
parts = {name:measure_mesh(scene.objects[name]) for name in source['other_meshes']
         if name.startswith(('SM_Brow_','SM_Ear_','SM_Hair_'))}
part_overlaps = {name:component_pairs(baseline,sample) for name,sample in parts.items()}
eye_overlaps = {side:component_pairs(baseline,sample) for side,sample in source_eyes.items()}
focus = bc.face_focus_boxes(scene)
frame = {'min':[-.537,-.2685,0.], 'max':[.537,.2685,1.79], 'center':[0.,0.,.895], 'size':[1.074,.537,1.79]}
detail = {
    'eyes_three_quarter':{'target':[0.,-.054,1.655],'offset':[.145,-.265,.012],'lens':78.},
    'eyes_far_quarter':{'target':[0.,-.053,1.655],'offset':[-.178,-.231,.008],'lens':78.},
    'orbital_profile':{'target':[.033,-.055,1.657],'offset':[.32,-.028,.01],'lens':77.},
}
source_sight = sight(tree,source_eyes)
source_aperture = {side:aperture(points,side) for side in eyes}
source_profile = orbital_profile(points)
basis = body.data.shape_keys.reference_key
key = body.shape_key_add(name='Tarin Vey seated orbital wrap',from_mix=False)
key.relative_key = basis
key.value = 1.
inverse = body.matrix_world.to_3x3().inverted()
results = []
try:
    for label,strength in (('moderate',.65),('full',1.)):
        offsets, setback, diagnostics = plan_tarin_joined_lid_fit(
            dict(enumerate(points)),orbits,fit_contact,signed_globe,strength)
        moves = {i:Vector(d) for i,d in offsets.items()}
        assert set(wet) <= moves.keys() <= set(wet)|set(dry)
        assert all(isfinite(x) for d in moves.values() for x in d)
        if retuned:
            assert .001399 <= setback <= .001801
        assert 0.0008 <= setback <= .002801 and all(d.length <= (.004501 if i in wet else .005501) for i,d in moves.items())
        for i,vertex in enumerate(key.data):
            vertex.co = basis.data[i].co + inverse@moves.get(i,Vector())
        body.update_tag(refresh={'DATA'})
        for side,obj in eyes.items():
            matrix = eye_origins[side].copy()
            matrix.translation.y += setback
            obj.matrix_world = matrix
        bpy.context.view_layer.update()
        changed = measure_mesh(body)
        measured = changed[0]
        assert max((v-p-moves.get(i,Vector())).length
                   for i,(v,p) in enumerate(zip(measured,points,strict=True))) < 7e-7
        actual_eyes = {side:measure_mesh(obj) for side,obj in eyes.items()}
        delta = Vector((0.,setback,0.))
        for side,obj in eyes.items():
            assert local_eye_snapshot(obj) == eye_state[side]
            assert all((new-old-delta).length < 7e-7
                       for new,old in zip(actual_eyes[side][0],source_eyes[side][0],strict=True))
        aperture_now = {side:aperture(measured,side) for side in eyes}
        profile = orbital_profile(measured)
        wet_error = {i:abs(signed_clearance(actual_eyes[side][-1],measured[i])[0]-wet_initial[i])*1000.
                     for i,side in wet.items()}
        dry_loss = {i:{'side':side,'old_mm':round(dry_initial[i]*1000.,5),
                       'new_mm':round(signed_clearance(actual_eyes[side][-1],measured[i])[0]*1000.,5)}
                    for i,side in dry.items()
                    if signed_clearance(actual_eyes[side][-1],measured[i])[0] < min(-.00004,dry_initial[i]-.000075)}
        new_overlap = sorted(geometrical_overlap(changed,ids)-source_overlaps)
        new_parts = {name:sorted(component_pairs(changed,sample)-part_overlaps[name])
                     for name,sample in parts.items()}
        new_globe_faces = {
            side:sorted(pair for pair in component_pairs(changed,sample)-eye_overlaps[side]
                        if set(faces[pair[0]]).isdisjoint(wet))
            for side,sample in actual_eyes.items()
        }
        alignment = normal_alignment(points,measured,triangles,set(moves))
        seen = sight(changed[-1],actual_eyes)
        visibility_checks = compare_sight(seen,source_sight)
        current_uv = temple_uv_snapshot(scene)
        assert current_uv['body_shape_keys'][:-1] == source['shape_keys']
        checks = {
            'protected_shape_and_topology':changed[3] == faces and
                                          all(measured[i] == points[i] for i in ids if i not in moves),
            'preserved_wet_globe_contacts':max(wet_error.values()) <= .04,
            'no_new_dry_globe_penetration':not dry_loss and not any(new_globe_faces.values()),
            'no_new_skin_or_accessory_overlap':not new_overlap and not any(new_parts.values()),
            'no_reversed_lid_faces':alignment > .20,
            'readable_aperture':all(
                aperture_now[side]['width_mm'] >= .89*old['width_mm']
                and .84*old['height_mm'] <= aperture_now[side]['height_mm'] <= 1.12*old['height_mm']
                for side,old in source_aperture.items()),
            'visible_globes_and_iris':all(visibility_checks.values()),
            'preserved_mouth':oral_counts(changed[-1]) == source['mouth_aperture'],
            'outside_meshes_exact':all(bc.evaluated_mesh_fingerprint(scene.objects[name]) == value
                                       for name,value in source['other_meshes'].items()
                                       if not name.startswith('SM_Eye_Seated_')),
            'skin_and_brow_exact':all(current_uv[n] == expected_uv[n] for n in ('packed_image_sha256','uv_layer_sha256'))
                                  and skin_finish_snapshot(scene,expected_skin) == expected_skin,
        }
        result = {'label':label,'strength':strength,'technical_pass':all(checks.values()),'checks':checks,
                  'source_eye_locals':eye_state,'globe_setback_mm':setback*1000.,
                  'aperture':aperture_now,'aperture_profile_mm':profile,'visibility':seen,
                  'visibility_checks':visibility_checks,'wet_max_error_mm':max(wet_error.values()),
                  'wet_errors_over_limit_mm':{i:v for i,v in wet_error.items() if v > .04},
                  'dry_losses':dry_loss,'new_globe_faces':new_globe_faces,'skin_crossings':new_overlap,
                  'accessory_crossings':{n:v for n,v in new_parts.items() if v},
                  'affected_normal_alignment':alignment,'native_diagnostics':diagnostics,
                  'offsets_world_mm':{i:list(v*1000.) for i,v in moves.items()}}
        if result['technical_pass']:
            result['renders'] = render_views(label)
        results.append(result)
finally:
    body.shape_key_remove(key)
    for side,obj in eyes.items():
        obj.matrix_world = eye_origins[side]
    bpy.context.view_layer.update()
assert shape_key_fingerprint(body) == source['shape_keys'] and measure_mesh(body)[0] == points
assert all(measure_mesh(obj)[0] == source_eyes[side][0] for side,obj in eyes.items())
results.insert(0, {'label':'source','technical_pass':True,'aperture':source_aperture,
                       'aperture_profile_mm':source_profile,'visibility':source_sight,'renders':render_views('source')})
with open(report_path,'x') as stream:
    json.dump({'source_restored':True,'variants':results},stream)
print('__ORCH_JSON__:'+json.dumps({'source_restored':True,'passing_variants':[r['label'] for r in results if r['technical_pass']]}))
