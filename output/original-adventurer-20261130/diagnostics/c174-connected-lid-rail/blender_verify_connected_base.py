from collections import Counter

body = scene.objects['SM_BaseBody']
mesh = body.data
n, f = original_counts
assert [len(mesh.vertices), len(mesh.polygons)] == [n + 128, f + 128]
assert stored_body_prefix(mesh, n) == source_prefix
assert set(mesh.uv_layers.keys()) == set(expected_uv_layers)
edges = {tuple(sorted(e.vertices)) for e in mesh.edges}
valence = Counter(i for edge in edges for i in edge)
inserted = {i for cols in section_ids.values() for i in cols}
assert inserted == set(range(n, n + 128))
counts = Counter(tuple(sorted(edge)) for face in mesh.polygons
                 for edge in zip(face.vertices, (*face.vertices[1:], face.vertices[0])))
max_interpolation_error = 0.
for side, cols in section_ids.items():
    for column, i in enumerate(cols):
        a, b = orbital_ids[side][column][6:8]
        expected_edges = [(i, a), (i, b), (i, cols[column - 1]), (i, cols[(column + 1) % 64])]
        assert valence[i] == 4 and all(counts[tuple(sorted(edge))] == 2 for edge in expected_edges)
        for key in mesh.shape_keys.key_blocks:
            expected = (key.data[a].co + key.data[b].co) * .5
            max_interpolation_error = max(max_interpolation_error, (key.data[i].co - expected).length)
assert max_interpolation_error < 1e-7
print('__ORCH_JSON__:' + json.dumps({
    'gate': 'PASS', 'inserted_vertices': len(inserted), 'net_added_quads': len(mesh.polygons) - f,
    'old_vertex_geometry_weights_and_shape_keys_match': True, 'old_prefix_sha256': source_prefix,
    'shape_keys': len(mesh.shape_keys.key_blocks), 'uv_layers': list(mesh.uv_layers.keys()),
    'max_connected_vertex_shape_interpolation_error_m': max_interpolation_error,
}))
