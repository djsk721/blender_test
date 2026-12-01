import bmesh
from array import array
from collections import Counter
from hashlib import sha256
from pathlib import Path
from mathutils import Vector


def source_face_data(mesh, face):
    loops = list(face.loop_indices)
    return {
        'verts': list(face.vertices), 'material': face.material_index, 'smooth': face.use_smooth,
        'uv': {layer.name: {mesh.loops[i].vertex_index: [float(value) for value in layer.data[i].uv]
                            for i in loops} for layer in mesh.uv_layers},
    }


def patch_properties(mesh, pair):
    attrs = [source_face_data(mesh, mesh.polygons[i]) for i in pair]
    combined_uv = combined_uv_maps(attrs)
    return {
        'faces': attrs, 'same_material': len({face['material'] for face in attrs}) == 1,
        'same_smooth': len({face['smooth'] for face in attrs}) == 1,
        'uv_merge': combined_uv,
    }


def combined_uv_maps(attrs):
    result = {}
    for face in attrs:
        for layer, current in face['uv'].items():
            values = result.setdefault(layer, {})
            for i, uv in current.items():
                if i in values and any(abs(a-b) > 2e-7 for a,b in zip(values[i], uv, strict=True)):
                    return None
                values[i] = uv
    return result


def affine_uv_map(points, attrs, layer):
    from itertools import combinations
    samples = [(face, i, a, b, c) for face in attrs for i, (a,b,c) in enumerate(
        combinations(face['verts'], 3))]
    def uv_area(item):
        face, _, a, b, c = item
        uv = face['uv'][layer]
        u, v, w = (Vector(uv[index]) for index in (a,b,c))
        return abs((v-u).cross(w-u))
    face, _, a,b,c = max(samples, key=uv_area)
    uv = face['uv'][layer]
    v0, v1 = points[b]-points[a], points[c]-points[a]
    aa, ab, bb = v0.dot(v0), v0.dot(v1), v1.dot(v1)
    div = aa*bb-ab*ab
    assert div > 1e-20
    result = {}
    for i in {i for face in attrs for i in face['verts']}:
        if i in uv:
            result[i] = uv[i]
        else:
            q = points[i]-points[a]
            s = (bb*v0.dot(q)-ab*v1.dot(q))/div
            t = (aa*v1.dot(q)-ab*v0.dot(q))/div
            uv0, uv1, uv2 = (Vector(uv[index]) for index in (a,b,c))
            result[i] = list(uv0+s*(uv1-uv0)+t*(uv2-uv0))
    return result


def patch_uv_maps(points, attrs):
    result = {}
    for layer in attrs[0]['uv']:
        merged = {}
        maximum_seam = 0.
        for face in attrs:
            for i, uv in face['uv'][layer].items():
                if i in merged:
                    maximum_seam = max(maximum_seam, (Vector(uv)-Vector(merged[i])).length)
                else:
                    merged[i] = uv
        result[layer] = merged if maximum_seam <= .002 else affine_uv_map(points, attrs, layer)
    return result


def projected_brow_alpha(image, pixels, uv_sets):
    from math import floor
    width,height = image.size
    maximum = 0.
    for uv in uv_sets:
        x0 = max(0, floor(min(u for u,v in uv)*width)-2)
        y0 = max(0, floor(min(v for u,v in uv)*height)-2)
        x1 = min(width-1, floor(max(u for u,v in uv)*width)+2)
        y1 = min(height-1, floor(max(v for u,v in uv)*height)+2)
        assert x0 <= x1 and y0 <= y1
        maximum = max(maximum, max(pixels[4*(y*width+x)+3] for y in range(y0, y1+1) for x in range(x0, x1+1)))
    return maximum


def vertex_state(mesh):
    return {
        'coordinates': [tuple(v.co) for v in mesh.vertices],
        'deforms': [sorted((g.group, g.weight) for g in v.groups) for v in mesh.vertices],
        'materials': [m.name if m is not None else None for m in mesh.materials],
        'uv_layer_names': [u.name for u in mesh.uv_layers],
        'uv_active': mesh.uv_layers.active.name if mesh.uv_layers.active else None,
        'uv_render': [layer.name for layer in mesh.uv_layers if layer.active_render],
    }


def polygon_signature(data, vertex_ids=None):
    verts = data['verts']
    anchor = min(range(len(verts)), key=lambda i: verts[i] if vertex_ids is None else vertex_ids[verts[i]])
    order = verts[anchor:] + verts[:anchor]
    return (
        tuple(order if vertex_ids is None else [vertex_ids[i] for i in order]), data['material'], data['smooth'],
        tuple((layer, tuple(tuple(uv[i]) for i in order)) for layer, uv in data['uv'].items()),
    )


def overlaps(sample, vertex_ids=None):
    _, _, owners, polygons, tree = sample
    masks = [set(face) for face in polygons]
    keys = [tuple(sorted(face if vertex_ids is None else (vertex_ids[i] for i in face))) for face in polygons]
    return {tuple(sorted((keys[i], keys[j]))) for a,b in tree.overlap(tree)
            for i,j in [(owners[a], owners[b])] if i != j and masks[i].isdisjoint(masks[j])}


def patch_boundary(faces):
    incidence = Counter(tuple(sorted((i,j))) for face in faces for i,j in zip(face, face[1:] + face[:1], strict=True))
    assert set(incidence.values()) <= {1, 2}
    return {e for e,count in incidence.items() if count == 1}


def patch_accessories(sample, changed_vertices, vertex_ids=None):
    _, _, owners, polygons, head_tree = sample
    if vertex_ids is not None:
        polygons = [[vertex_ids[i] for i in poly] for poly in polygons]
    masks = [set(poly) for poly in polygons]
    names = ('SM_Eye_Seated_L', 'SM_Eye_Seated_R', 'SM_Brow_HealedCut_R')
    result = {}
    for name in names:
        other = measure_mesh(scene.objects[name])[-1]
        result[name] = {
            (tuple(sorted(polygons[owners[a]])), b)
            for a,b in head_tree.overlap(other)
            if masks[owners[a]].intersection(changed_vertices)
        }
    return result


body = scene.objects['SM_BaseBody']
mesh = body.data
baseline_geometry = ear_foundation_snapshot(scene)
assert baseline_geometry == expected_geometry
assert temple_uv_snapshot(scene) == expected_uv
assert skin_finish_snapshot(scene, expected_skin) == expected_skin
original = measure_mesh(body)
points, tri, owners, faces, original_tree = original
assert len(points) == len(mesh.vertices) == 13102
regions = {'outer_lower_left': (10447, 5116), 'outer_upper_right': (11404, 5786), 'nasal_right': (11352, 5772)}
if support_ring:
    regions = {name: tuple(layout['remove_face_ids']) for name,layout in ring_layout.items()}
    for name, ids in regions.items():
        tip = ring_layout[name]['tip_vertex']
        assert set(ids) == {i for i, face in enumerate(faces) if tip in face}
        assert patch_boundary([list(faces[i]) for i in ids]) == {tuple(e) for e in ring_layout[name]['boundary_edges']}
patch_facts = {name: patch_properties(mesh, pair) for name,pair in regions.items()}
if inspect_only:
    evidence = {'material_and_uv': patch_facts,
                'triangle_fans': {name: [(t, f) for t, f in zip(tri, owners) if f in pair]
                                  for name, pair in regions.items()},
                'mesh_attributes': [(attribute.name, attribute.domain, attribute.data_type) for attribute in mesh.attributes]}
    if inspect_ring:
        centers = {'outer_lower_left': 11043, 'outer_upper_right': 12005, 'nasal_right': 11550}
        evidence['support_rings'] = {}
        for label, center in centers.items():
            incident = [i for i, face in enumerate(faces) if center in face]
            patch = [list(faces[i]) for i in incident]
            perimeter = patch_boundary(patch)
            assert all(center not in edge for edge in perimeter)
            adjacent = sorted({i for i, face in enumerate(faces) if i not in incident
                               and any(set(edge).issubset(face) for edge in perimeter)})
            ids = {i for face in incident + adjacent for i in faces[face]}
            evidence['support_rings'][label] = {
                'tip_vertex': center, 'remove_face_ids': incident, 'boundary_edges': sorted(perimeter),
                'neighbor_face_ids': adjacent, 'source_faces': {i: list(faces[i]) for i in incident + adjacent},
                'nearby_vertex_coordinates_mm': {i: [float(q*1000.) for q in points[i]] for i in ids},
                'triangle_fans': [(t, f) for t,f in zip(tri, owners) if f in incident or f in adjacent],
            }
    with open(report_path, 'x') as handle:
        json.dump(evidence, handle)
    print('__ORCH_JSON__:' + json.dumps({'inspected': len(regions)}))
else:
    source_keys = shape_key_fingerprint(body)
    source_vertices = vertex_state(mesh)
    source_collisions = overlaps(original)
    planner = plan_tarin_support_ring if support_ring else plan_tarin_crease_patch
    proposed, reasons = planner(dict(enumerate(points)), dict(enumerate(faces)),
                                list(zip(tri, owners, strict=True)), ring_layout if support_ring else regions)
    assert set(proposed) <= set(regions)
    uv_remaps = {}
    uv_decisions = {}
    for name in list(proposed):
        facts = patch_facts[name]
        if not facts['same_material'] or not facts['same_smooth']:
            uv_decisions[name] = 'removed due to material or smoothing boundary'
            del proposed[name]
            continue
        mapped = patch_uv_maps(points, facts['faces'])
        if any(not (0. <= u <= 1. and 0. <= v <= 1.) for layer in mapped.values() for u,v in layer.values()):
            uv_decisions[name] = 'removed due to UV values outside the atlas'
            del proposed[name]
            continue
        material = mesh.materials[facts['faces'][0]['material']]
        texture = material.node_tree.nodes['Image Texture'].image
        pixels = array('f', [0.]) * len(texture.pixels)
        texture.pixels.foreach_get(pixels)
        layer = 'AnteriorBrowProjection'
        before = [list(face['uv'][layer].values()) for face in facts['faces']]
        after = [[mapped[layer][i] for i in triangle] for triangle in proposed[name]]
        alpha = projected_brow_alpha(texture, pixels, before + after)
        if alpha != 0.:
            uv_decisions[name] = {'removed due to nonzero packed-brow texture alpha': alpha}
            del proposed[name]
            continue
        uv_remaps[name] = mapped
        uv_decisions[name] = {'remapped_patch_uv_layers': sorted(mapped), 'maximum_packed_brow_alpha': alpha}
    focus = bc.face_focus_boxes(scene)
    frame = {'min': [-.537,-.2685,0.], 'max': [.537,.2685,1.79],
             'center': [0.,0.,.895], 'size': [1.074,.537,1.79]}
    detail = {
        'eyes_three_quarter': {'target': [0.,-.054,1.655], 'offset': [.145,-.265,.012], 'lens': 78.},
        'eyes_far_quarter': {'target': [0.,-.053,1.655], 'offset': [-.178,-.231,.008], 'lens': 78.},
    }

    def render_portrait(label):
        results = []
        for mode in ('clay', 'lookdev'):
            results.extend(bt.render_standard_views(
                scene, render_dir, f'{label}_{mode}', views=list(focus), res=(480,600), samples=12,
                focus_boxes=focus, use_gpu=True, mode=mode, verify_framing=True, comparison_bounds=frame,
            )['renders'])
        results.extend(bt.render_standard_views(
            scene, render_dir, label+'_details', views=list(detail), res=(672,624), samples=12,
            focus_boxes=detail, use_gpu=True, mode='clay', verify_framing=True, comparison_bounds=frame,
        )['renders'])
        return [row | {'sha256': sha256(Path(row['path']).read_bytes()).hexdigest()} for row in results]

    if save_path:
        assert json.loads(json.dumps(proposed)) == previously_reviewed_patch['planned_regions']
        assert uv_decisions == previously_reviewed_patch['uv_patch_decisions']
        assert proposed
    variants = [] if save_path else [{'label': 'source', 'technical_pass': True, 'renders': render_portrait('source')}]
    candidate_snapshot = None
    with open(report_path + '.plans', 'w') as plan_file:
        json.dump({'planned_regions': proposed, 'reasons': reasons, 'uv_patch_decisions': uv_decisions}, plan_file)
    if proposed:
        scope = set(i for name in proposed for i in regions[name])
        untouched_polys = Counter(polygon_signature(source_face_data(mesh, face)) for face in mesh.polygons
                                  if face.index not in scope)
        moved_zone = {i for face_idx in scope for i in faces[face_idx]}
        drop = {ring_layout[name]['tip_vertex'] for name in proposed} if support_ring else set()
        prior_components = patch_accessories(original, moved_zone)
        clone = mesh.copy()
        clone.name = 'Tarin crease patch trial'
        assert clone.shape_keys and clone.shape_keys != mesh.shape_keys
        bm = bmesh.new()
        try:
            bm.from_mesh(clone, use_shape_key=False)
            key_layer = bm.verts.layers.int.new('TarinTemporarySourceVertexID')
            bm.verts.ensure_lookup_table()
            bm.faces.ensure_lookup_table()
            by_source_id = dict(enumerate(bm.verts))
            for i, vertex in by_source_id.items():
                vertex[key_layer] = i
            remove = [bm.faces[i] for i in sorted(scope)]
            edges = {edge for face in remove for edge in face.edges}
            bmesh.ops.delete(bm, geom=remove, context='FACES_ONLY')
            for name,replacement in proposed.items():
                old = [list(faces[i]) for i in regions[name]]
                new = [list(t) for t in replacement]
                assert len(new) == (6 if support_ring else 3)
                assert all(len(t) == 3 and len(set(t)) == 3 for t in new)
                assert {i for t in old for i in t} - drop == {i for t in new for i in t}
                assert patch_boundary(old) == patch_boundary(new)
                facts = patch_facts[name]
                for verts in new:
                    face = bm.faces.new([by_source_id[i] for i in verts])
                    face.material_index = facts['faces'][0]['material']
                    face.smooth = facts['faces'][0]['smooth']
                    for loop in face.loops:
                        for layer,values in uv_remaps[name].items():
                            loop[bm.loops.layers.uv[layer]].uv = values[loop.vert[key_layer]]
            for edge in edges:
                if edge.is_valid and not edge.link_faces:
                    bm.edges.remove(edge)
            for i in drop:
                vertex = by_source_id[i]
                assert not vertex.link_faces
                bm.verts.remove(vertex)
            bm.normal_update()
            bm.to_mesh(clone)
            clone.update()
        finally:
            bm.free()
        try:
            body.data = clone
            bpy.context.view_layer.update()
            source_ids = clone.attributes['TarinTemporarySourceVertexID']
            vertex_ids = [row.value for row in source_ids.data]
            assert len(vertex_ids) == len(set(vertex_ids)) and set(vertex_ids) == set(range(len(points))) - drop
            clone.attributes.remove(source_ids)
            current_vertices = vertex_state(clone)
            for name in ('coordinates', 'deforms'):
                assert current_vertices.pop(name) == [source_vertices[name][i] for i in vertex_ids], name
            assert all(current_vertices[key] == source_vertices[key] for key in current_vertices)
            original_keys = mesh.shape_keys.key_blocks
            copied_keys = clone.shape_keys.key_blocks
            assert list(original_keys.keys()) == list(copied_keys.keys())
            for old, new in zip(original_keys, copied_keys, strict=True):
                for dst_idx, source_idx in enumerate(vertex_ids):
                    new.data[dst_idx].co = old.data[source_idx].co
                assert all(tuple(dst.co) == tuple(old.data[i].co)
                           for i,dst in zip(vertex_ids, new.data, strict=True))
            body.update_tag(refresh={'DATA'})
            bpy.context.view_layer.update()
            assert [{k:v for k,v in row.items() if k != 'coordinates_sha256'}
                    for row in shape_key_fingerprint(body)] == [
                        {k:v for k,v in row.items() if k != 'coordinates_sha256'} for row in source_keys]
            patched = measure_mesh(body)
            assert patched[0] == [points[i] for i in vertex_ids]
            assert len(patched[3]) == len(faces) + (0 if support_ring else len(proposed))
            after = Counter(polygon_signature(source_face_data(clone, face), vertex_ids) for face in clone.polygons)
            assert not untouched_polys - after
            changed_keys = {tuple(sorted(t)) for triangles in proposed.values() for t in triangles}
            actual_added = after - untouched_polys
            assert sum(actual_added.values()) == len(changed_keys)
            assert {tuple(sorted(key[0])) for key in actual_added} == changed_keys
            new_collisions = sorted(overlaps(patched, vertex_ids) - source_collisions)
            new_components = {
                name: sorted(pairs - prior_components[name])
                for name, pairs in patch_accessories(patched, moved_zone, vertex_ids).items()
                if pairs - prior_components[name]
            }
            assert all(not (m[0] in changed_keys or m[1] in changed_keys) for m in new_collisions)
            assert not new_components
            assert oral_counts(patched[-1]) == baseline_geometry['mouth_aperture']
            assert skin_finish_snapshot(scene, expected_skin) == expected_skin
            after_uv = temple_uv_snapshot(scene)
            assert after_uv['packed_image_sha256'] == expected_uv['packed_image_sha256']
            for name,value in baseline_geometry['other_meshes'].items():
                assert bc.evaluated_mesh_fingerprint(scene.objects[name]) == value
            if save_path:
                assert vertex_ids == previously_reviewed_patch['vertex_ids']
                candidate_snapshot = ear_foundation_snapshot(scene)
                candidate_snapshot['temple_uv'] = after_uv
                candidate_snapshot['skin_finish'] = skin_finish_snapshot(scene, expected_skin)
                clone.name = 'Tarin Base Body - repaired orbital support'
                assert not Path(save_path).exists()
                bpy.ops.wm.save_as_mainfile(filepath=save_path, check_existing=False, copy=True)
            approved = {'label': 'patched', 'technical_pass': True,
                        'source_vertex_count': len(mesh.vertices), 'patched_vertex_count': len(clone.vertices),
                             'source_polygon_count': len(faces), 'patched_polygon_count': len(patched[3]),
                             'unchanged_shape_keys': len(source_keys),
                             'removed_source_ids': sorted(drop), 'surviving_vertex_ids': vertex_ids,
                        'unchanged_outside_face_signatures': sum(untouched_polys.values())}
            if not save_path:
                approved['renders'] = render_portrait('patched')
            variants.append(approved)
        finally:
            body.data = mesh
            bpy.context.view_layer.update()
            bpy.data.meshes.remove(clone)
    assert body.data == mesh and shape_key_fingerprint(body) == source_keys
    with open(report_path, 'x') as handle:
        json.dump({'source_restored': True, 'planned_regions': proposed, 'reasons': reasons,
                   'material_and_uv': patch_facts, 'uv_patch_decisions': uv_decisions, 'variants': variants,
                   'candidate_snapshot': candidate_snapshot}, handle)
    print('__ORCH_JSON__:' + json.dumps({'source_restored': True, 'patches': list(proposed)}))
