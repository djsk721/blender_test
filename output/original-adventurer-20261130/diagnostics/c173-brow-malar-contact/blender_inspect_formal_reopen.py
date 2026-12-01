ob = body.evaluated_get(bpy.context.evaluated_depsgraph_get())
mesh = ob.to_mesh()
try:
    points = [ob.matrix_world @ vert.co for vert in mesh.vertices]
    mesh.calc_loop_triangles()
    faces = [tuple(face.vertices) for face in mesh.loop_triangles]
    surface = BVHTree.FromPolygons(points, faces, all_triangles=True)
    h = sha256()
    for point in points:
        h.update(pack('<fff', *point))
    for face in faces:
        h.update(pack('<III', *face))
    evidence = {
        'evaluated_geometry': h.hexdigest(),
        'editable_mesh_uv_groups_materials_and_keys': inherited_body(),
        'other_scene_meshes': inherited_objects(),
        'shape_keys': [key.name for key in body.data.shape_keys.key_blocks],
        'mouth_aperture': lips(surface),
    }
finally:
    ob.to_mesh_clear()
print('__ORCH_JSON__:' + json.dumps(evidence, separators=(',', ':')))
