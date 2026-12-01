from array import array
from collections import Counter, defaultdict
from pathlib import Path

from hashlib import sha256
from struct import pack

import bmesh
from mathutils import Vector


def stored_body_prefix(mesh, old_count):
    digest = sha256()
    for item in mesh.vertices[:old_count]:
        digest.update(pack('<fff', *item.co))
        groups = sorted((weight.group, weight.weight) for weight in item.groups)
        digest.update(pack('<I', len(groups)))
        for group, weight in groups:
            digest.update(pack('<If', group, weight))
    for key in mesh.shape_keys.key_blocks:
        digest.update(f'{key.name}\0{key.relative_key.name}\0'.encode())
        digest.update(pack('<fff?', key.value, key.slider_min, key.slider_max, key.mute))
        for item in key.data[:old_count]:
            digest.update(pack('<fff', *item.co))
    return digest.hexdigest()


body = scene.objects['SM_BaseBody']
source = body.data
source_vertex_count = len(source.vertices)
source_polygon_count = len(source.polygons)
source_digest = stored_body_prefix(source, source_vertex_count)
if publish_artifact:
    def snapshot_xyz(collection):
        coords = array('f', [0.]) * (3 * len(collection))
        collection.foreach_get('co', coords)
        return coords

    original_basis = snapshot_xyz(source.vertices)
    original_key_data = {key.name: snapshot_xyz(key.data) for key in source.shape_keys.key_blocks}
    original_weights = [dict((weight.group, weight.weight) for weight in v.groups) for v in source.vertices]
bm = bmesh.new()
try:
    bm.from_mesh(source)
    bm.verts.ensure_lookup_table()
    starting_vertices = tuple(bm.verts)
    source_indices = {vert: i for i, vert in enumerate(starting_vertices)}
    ordered_edges = [
        (side, c, bm.edges.get((starting_vertices[ids[6]], starting_vertices[ids[7]])))
        for side, cols in orbital_ids.items()
        for c, ids in enumerate(cols)
    ]
    assert len(ordered_edges) == 128 and all(edge and edge.is_manifold for _, _, edge in ordered_edges)
    edge_face_sizes = Counter(tuple(sorted(len(f.verts) for f in edge.link_faces))
                              for _, _, edge in ordered_edges)
    assert edge_face_sizes == {(4, 4): 128}
    native_keys = {name: bm.verts.layers.shape[name] for name in bm.verts.layers.shape.keys()}
    deform = bm.verts.layers.deform.active
    uv_names = list(bm.loops.layers.uv.keys())
    before_positions = tuple(v.co.copy() for v in starting_vertices)
    old_expected = {
        (side, c): {
            'geometry': {name: (edge.verts[0][layer] + edge.verts[1][layer]) * .5 for name, layer in native_keys.items()},
            'vertices': {source_indices[v] for v in edge.verts},
            'weights': {
                i: .5 * (edge.verts[0][deform].get(i, 0.) + edge.verts[1][deform].get(i, 0.))
                for i in set(edge.verts[0][deform].keys()) | set(edge.verts[1][deform].keys())
            } if deform else {},
        } for side, c, edge in ordered_edges
    }
    faces_to_columns = defaultdict(list)
    for side, c, edge in ordered_edges:
        for face in edge.link_faces:
            faces_to_columns[face].append((side, c))
    assert len(faces_to_columns) == 128 and all(len(pair) == 2 for pair in faces_to_columns.values())
    mapped = {}
    for side, c, edge in ordered_edges:
        old_vertex = edge.verts[0]
        _, mapped[side, c] = bmesh.utils.edge_split(edge, old_vertex, .5)
    faces_split = 0
    for face, (first, last) in faces_to_columns.items():
        assert len(face.verts) == 6 and mapped[first] in face.verts and mapped[last] in face.verts
        new_face, _ = bmesh.utils.face_split(face, mapped[first], mapped[last])
        assert new_face and len(face.verts) == len(new_face.verts) == 4
        faces_split += 1
    created = list(mapped.values())
    assert len(created) == 128 and len(bm.faces) == len(source.polygons) + 128
    assert all(v.is_manifold and len(v.link_edges) == 4 for v in created)
    max_shape_error = max(
        ((vertex[layer] - old_expected[column]['geometry'][name]).length
         for column, vertex in mapped.items() for name, layer in native_keys.items()), default=None)
    max_weight_error = max(
        (abs(vertex[deform].get(group, 0.) - weight)
         for column, vertex in mapped.items() for group, weight in old_expected[column]['weights'].items()), default=0.)
    ring_topology = {}
    for side in orbital_ids:
        ring = {mapped[side, c] for c in range(64)}
        sequential = [bm.edges.get((mapped[side, c], mapped[side, (c + 1) % 64])) is not None for c in range(64)]
        ring_topology[side] = {
            'new_ring_edges': sum(sequential),
            'outer_and_inner_connection': all(sum(edge.other_vert(v) not in ring for edge in v.link_edges) == 2 for v in ring),
        }
    assert all(p['new_ring_edges'] == 64 and p['outer_and_inner_connection'] for p in ring_topology.values())
    stats = {
        'selected_radial_edges': len(ordered_edges), 'new_vertices': len(created),
        'new_quads': len(bm.faces) - len(source.polygons),
        'new_vertices_with_four_manifold_edges': sum(v.is_manifold and len(v.link_edges) == 4 for v in created),
        'old_vertex_motion_m': max((v.co - p).length for v, p in zip(starting_vertices, before_positions, strict=True)),
        'shape_layers_loaded': len(native_keys), 'scene_shape_keys': len(source.shape_keys.key_blocks),
        'interpolated_shape_layer_max_error_m': max_shape_error, 'interpolated_weight_max_error': max_weight_error,
        'uv_layers_in_edit_mesh': uv_names, 'ring_topology': ring_topology,
        'explicitly_split_source_quads': faces_split,
        'scope': 'In-memory topology and data-layer test of an additional connected dry-to-wet eyelid row.',
    }
    if publish_artifact:
        bm.verts.index_update()
        assert all(v.index == i for i, v in enumerate(starting_vertices))
        section_ids = {side: [mapped[side, col].index for col in range(64)] for side in orbital_ids}
        bm.to_mesh(source)
        connections = {i: orbital_ids[side][c][6:8] for side, cols in section_ids.items() for c, i in enumerate(cols)}

        def exact_coordinates_with_midpoints(prefix):
            expanded = array('f', prefix)
            for i in range(source_vertex_count, source_vertex_count + 128):
                a, b = connections[i]
                expanded.extend((prefix[3*a+j] + prefix[3*b+j]) * .5 for j in range(3))
            return expanded

        source.vertices.foreach_set('co', exact_coordinates_with_midpoints(original_basis))
        assert set(original_key_data) == set(source.shape_keys.key_blocks.keys())
        for key in source.shape_keys.key_blocks:
            key.data.foreach_set('co', exact_coordinates_with_midpoints(original_key_data[key.name]))
        retained_weight_mismatches = 0
        for i, desired in enumerate(original_weights):
            got = {weight.group: weight.weight for weight in source.vertices[i].groups}
            if got != desired:
                retained_weight_mismatches += 1
                for extra in got.keys() - desired.keys():
                    body.vertex_groups[extra].remove([i])
                for group, weight in desired.items():
                    if got.get(group) != weight:
                        body.vertex_groups[group].add([i], weight, 'REPLACE')
        source.update()
        body.update_tag(refresh={'DATA'})
        bpy.context.view_layer.update()
        assert len(source.vertices) == source_vertex_count + 128
        assert len(source.polygons) == source_polygon_count + 128
        assert stored_body_prefix(source, source_vertex_count) == source_digest, 'The original vertex prefix or shape key metadata changed during the mesh write.'
        stats['restored_original_weight_vertices'] = retained_weight_mismatches
        assert not Path(publish_artifact).exists()
        assert 'FINISHED' in bpy.ops.wm.save_as_mainfile(filepath=publish_artifact, compress=True, copy=True)
        stats['source_prefix_sha256'] = source_digest
        stats['original_counts'] = [source_vertex_count, source_polygon_count]
        stats['inserted_ids'] = section_ids
        stats['published_scene'] = str(Path(publish_artifact).name)
    else:
        assert len(body.data.vertices) == source_vertex_count
        stats['source_vertex_count_unchanged'] = source_vertex_count
finally:
    bm.free()
with Path(report_path).open('x') as out:
    json.dump(stats, out, separators=(',', ':'))
print('__ORCH_JSON__:' + json.dumps({'selected_radial_edges': stats['selected_radial_edges'],
                                     'new_vertices': stats['new_vertices']}))
