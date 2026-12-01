from collections import deque
from hashlib import sha256
from math import isfinite
from pathlib import Path

from mathutils import Vector
from mathutils.bvhtree import BVHTree


head = scene.objects['SM_BaseBody']
assert bc.evaluated_mesh_fingerprint(head) == expected['body_evaluated_geometry']
assert len(head.data.shape_keys.key_blocks) == 44
assert all(bc.evaluated_mesh_fingerprint(scene.objects[name]) == fingerprint
           for name, fingerprint in expected['other_meshes'].items())
body_points, body_tris, _, _, skin = measure_mesh(head)
globes = {side: measure_mesh(scene.objects['SM_Eye_Seated_' + side])[-1] for side in orbits}
head_ids = {i for rows in orbits.values() for row in rows for i in row[4:8]}
focus = bc.face_focus_boxes(scene)
details = {
    'eyes_three_quarter': {'target': [0., -.054, 1.655], 'offset': [.145, -.265, .012], 'lens': 78.},
    'eyes_far_quarter': {'target': [0., -.053, 1.655], 'offset': [-.178, -.231, .008], 'lens': 78.},
}
frame = {'min': [-.537, -.2685, 0.], 'max': [.537, .2685, 1.79],
         'center': [0., 0., .895], 'size': [1.074, .537, 1.79]}
baseline = orbital_sight(skin, globes)
assert bpy.data.materials.get('Tarin umber eyelashes') is None
material = bt.make_pbr_material('Tarin umber eyelashes', (0.136, 0.088, 0.073), roughness=.51,
                                metallic=0., specular=.28, ao_darken=0.)
export = bpy.data.collections['COL_Export']


def nearest_head(point):
    pos, normal, _, _ = skin.find_nearest(Vector(point))
    return pos, normal


def signed(tree, point):
    near, normal, _, _ = tree.find_nearest(Vector(point))
    return (point-near).dot(normal)


def globe_clearance(side, point):
    return signed(globes[side], Vector(point))


def render(label):
    images = []
    for mode in ('clay', 'lookdev'):
        images.extend(bt.render_standard_views(
            scene, render_dir, f'{label}_{mode}', views=list(focus), res=(480, 600), samples=12,
            focus_boxes=focus, use_gpu=True, mode=mode, verify_framing=True, comparison_bounds=frame,
        )['renders'])
        images.extend(bt.render_standard_views(
            scene, render_dir, f'{label}_{mode}_detail', views=list(details), res=(672, 624), samples=12,
            focus_boxes=details, use_gpu=True, mode=mode, verify_framing=True, comparison_bounds=frame,
        )['renders'])
    for row in images:
        row['sha256'] = sha256(Path(row['path']).read_bytes()).hexdigest()
    return images


def create_mesh(side, payload):
    world = [Vector(v) for v in payload['vertices']]
    faces = [tuple(f) for f in payload['faces']]
    hosts = payload['host_ids']
    assert 10 <= len(world) <= 640 and len(hosts) == len(world)
    assert all(isinstance(i, int) and i in head_ids for i in hosts)
    assert all(len(f) in (3, 4) and len(set(f)) == len(f) and min(f) >= 0 and max(f) < len(world) for f in faces)
    assert all(all(map(isfinite, v)) and (v-body_points[i]).length < .006 for v, i in zip(world, hosts, strict=True))
    sign = 1. if side == 'L' else -1.
    assert all(.016 < sign*v.x < .049 and -.064 < v.y < -.036 and 1.652 < v.z < 1.666 for v in world)
    name = 'SM_Lash_Upper_' + side
    assert name not in bpy.data.objects
    mesh = bpy.data.meshes.new(name)
    inverse = head.matrix_world.inverted()
    mesh.from_pydata([inverse@v for v in world], [], faces)
    assert not mesh.validate(verbose=False)
    mesh.update()
    geometry = bmesh.new()
    geometry.from_mesh(mesh)
    try:
        assert all(edge.is_manifold and edge.is_contiguous for edge in geometry.edges)
        first = next(iter(geometry.verts))
        seen = {first}
        stack = [first]
        while stack:
            vertex = stack.pop()
            for edge in vertex.link_edges:
                other = edge.other_vert(vertex)
                if other not in seen:
                    seen.add(other)
                    stack.append(other)
        assert len(seen) == len(world)
        volume = geometry.calc_volume(signed=True)
        assert abs(volume) > 1e-16
        if volume < 0:
            bmesh.ops.reverse_faces(geometry, faces=list(geometry.faces))
            geometry.to_mesh(mesh)
            mesh.update()
    finally:
        geometry.free()
    layer = mesh.uv_layers.new(name='UVMap')
    left, right = min(v.x for v in world), max(v.x for v in world)
    depth = [v.z-v.y for v in world]
    low, high = min(depth), max(depth)
    for link in mesh.loops:
        i = link.vertex_index
        layer.data[link.index].uv = ((world[i].x-left)/(right-left), (depth[i]-low)/(high-low))
    for polygon in mesh.polygons:
        polygon.use_smooth = True
    obj = bpy.data.objects.new(name, mesh)
    export.objects.link(obj)
    obj.parent = head.parent
    obj.matrix_parent_inverse = head.matrix_parent_inverse.copy()
    obj.matrix_basis = head.matrix_basis.copy()
    obj.data.materials.append(material)
    for i, host in enumerate(hosts):
        for group in head.data.vertices[host].groups:
            group_name = head.vertex_groups[group.group].name
            target = obj.vertex_groups.get(group_name) or obj.vertex_groups.new(name=group_name)
            target.add([i], group.weight, 'REPLACE')
    for modifier in head.modifiers:
        if modifier.type == 'ARMATURE':
            binding = obj.modifiers.new(modifier.name, 'ARMATURE')
            for attribute in ('object', 'use_vertex_groups', 'use_deform_preserve_volume', 'use_bone_envelopes'):
                setattr(binding, attribute, getattr(modifier, attribute))
    bpy.context.view_layer.update()
    return obj, abs(volume), world


def trial(label, amount):
    results, temporary = {}, []
    native = {}
    try:
        if amount:
            design, native = plan_c140_lash_detail(dict(enumerate(body_points)), orbits, nearest_head,
                                                  globe_clearance, amount)
            assert set(design) == set(orbits) and isinstance(native, dict)
            for side, payload in design.items():
                obj, volume, intended = create_mesh(side, payload)
                temporary.append(obj)
                points, triangles, _, _, tree = measure_mesh(obj)
                contact = [signed(skin, point) for point in points]
                overlap = tree.overlap(globes[side])
                results[side] = {
                    'vertices': len(points), 'triangles': len(triangles), 'closed_volume_mm3': volume*1e9,
                    'vertex_world_error_mm': max((a-b).length for a,b in zip(points,intended,strict=True))*1000.,
                    'skin_contact_min_mm': min(contact)*1000., 'skin_contact_max_mm': max(contact)*1000.,
                    'head_intersections': len(tree.overlap(skin)), 'globe_intersections': len(overlap),
                    'visible_root_vertices': sum(distance > 0. for distance in contact), 'globe_clearance_mm': 1000.*min(
                        globe_clearance(side, point) for point in points),
                    'mesh_fingerprint': bc.evaluated_mesh_fingerprint(obj),
                }
        all_points = list(body_points)
        all_tris = list(body_tris)
        for obj in temporary:
            points, triangles, _, _, _ = measure_mesh(obj)
            start = len(all_points)
            all_points.extend(points)
            all_tris.extend(tuple(start+i for i in f) for f in triangles)
        surface = BVHTree.FromPolygons(all_points, all_tris, all_triangles=True)
        sight = orbital_sight(surface, globes)
        checks = {
            'rooted_in_skin': all(r['skin_contact_min_mm'] <= -.02 and
                                  .015 <= r['skin_contact_max_mm'] <= .64 and r['head_intersections'] > 0
                                  and r['visible_root_vertices'] > 4 for r in results.values()),
            'no_globe_overlap': all(r['globe_intersections'] == 0 and r['globe_clearance_mm'] >= -.005
                                    for r in results.values()),
            'intended_coordinates_replayed': all(r['vertex_world_error_mm'] <= .015 for r in results.values()),
            'original_eye_opening_remains_legible': all(
                len(v['components']) <= len(baseline[n]['components'])
                and v['visible_samples'] >= .96*baseline[n]['visible_samples'] for n, v in sight.items()),
        }
        result = {'label': label, 'strength': amount, 'checks': checks, 'technical_pass': all(checks.values()),
                  'upper_lash_geometry': results, 'globe_visibility': sight, 'native_diagnostics': native}
        if result['technical_pass']:
            result['renders'] = render(label)
        return result
    finally:
        for obj in temporary:
            mesh = obj.data
            bpy.data.objects.remove(obj, do_unlink=True)
            bpy.data.meshes.remove(mesh)


try:
    variants = [trial(label, amount) for label, amount in (('source', 0.), ('moderate', .7), ('full', 1.))]
finally:
    bpy.data.materials.remove(material)
    bpy.context.view_layer.update()
assert bc.evaluated_mesh_fingerprint(head) == expected['body_evaluated_geometry']
assert all(bc.evaluated_mesh_fingerprint(scene.objects[name]) == fingerprint
           for name, fingerprint in expected['other_meshes'].items())
assert not any(name.startswith('SM_Lash_Upper_') for name in scene.objects.keys())
with open(report_path, 'x') as output:
    json.dump({'source_restored': True, 'variants': variants}, output)
print('__ORCH_JSON__:' + json.dumps({'source_restored': True,
                                   'passes': [v['label'] for v in variants if v['technical_pass']]}))
