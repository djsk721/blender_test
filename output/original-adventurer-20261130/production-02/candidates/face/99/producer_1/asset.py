samples = """
10014,1327,-2250,180 10013,1216,-2061,165 10015,1141,-1934,155 10004,1035,-1754,140 10025,1069,-1812,145 10012,1000,-1694,136 11417,855,-1450,116 11300,801,-1358,109
10003,1015,-1720,138 10024,1017,-1723,138 10005,850,-1440,115 11399,735,-1246,100 10232,668,-1132,91 10023,829,-1405,112 10026,903,-1530,122 10016,582,-987,79
10002,797,-1350,108 11296,515,-873,70 10260,514,-871,70 11410,516,-875,70 10036,299,-506,40 9994,223,-378,30 10947,426,-722,58 10946,475,-806,64
11298,378,-641,51 10246,393,-666,53 10932,377,-640,51 10234,348,-590,47 10233,368,-623,50 11297,330,-560,45 10035,336,-570,46 9993,325,-551,44
10276,309,-524,42 10945,352,-596,48 10931,310,-526,42 10244,315,-534,43 10235,305,-516,41 11302,283,-479,38 10231,354,-600,48 10034,342,-579,46
10277,254,-431,34 10262,256,-435,35 10248,252,-426,34 10006,485,-822,66 10017,153,-259,21 11398,340,-577,46 9992,291,-494,40 10263,222,-377,30
10037,118,-201,16 9995,38,-64,5 10929,238,-404,32 11303,199,-337,27 10930,204,-346,28 10027,467,-792,63 11404,197,-333,27 10261,158,-268,21
10351,153,-260,21 10253,154,-261,21 10423,149,-253,20 10822,133,-225,18 10236,172,-291,23 10240,107,-181,14 10928,110,-186,15 10943,68,-116,9
10823,60,-102,8 9982,51,-87,7 10007,163,-276,22 11411,3,-6,0 10264,3,-5,0 10529,36,-60,5 10045,77,-131,10 10834,89,-151,12
11299,39,-66,5 11412,93,-158,13 10350,19,-33,3 10927,22,-37,3 10783,13,-22,2 10273,30,-50,4 10784,6,-9,1 10833,18,-31,2
10008,1,-1,0 10056,1,-2,0 10038,36,-60,5 10028,129,-218,17 8666,-1014,-1718,138 8665,-816,-1383,111 8667,-1065,-1805,144 8677,-334,-566,45
9950,-718,-1218,97 8655,-1216,-2062,165 8874,-689,-1168,94 9968,-821,-1391,111 9944,-750,-1271,102 8654,-972,-1647,132 8676,-347,-588,47 8668,-897,-1521,122
8656,-1327,-2250,180 9588,-458,-777,62 8678,-293,-496,40 8873,-381,-646,52 9949,-365,-618,49 9940,-446,-756,60 9587,-343,-581,46 8875,-351,-594,48
8645,-1018,-1725,138 8902,-473,-802,64 9589,-410,-695,56 9961,-522,-885,71 9942,-338,-572,46 8886,-300,-508,41 8877,-285,-484,39 9574,-360,-610,49
8876,-309,-524,42 9941,-294,-498,40 9571,-243,-412,33 8644,-798,-1353,108 8904,-240,-408,33 8890,-232,-393,31 8918,-275,-467,37 8888,-365,-619,50
9946,-246,-416,33 8687,-79,-134,11 8878,-189,-320,26 9573,-287,-487,39 8657,-1140,-1932,155 8679,-114,-193,15 8919,-219,-372,30 8903,-150,-254,20
8993,-140,-238,19 9570,-126,-214,17 8669,-465,-789,63 8646,-1040,-1762,141 9947,-164,-277,22 9963,-99,-167,13 9572,-181,-307,25 9476,-99,-167,13
8905,-201,-340,27 8635,-330,-559,45 9065,-118,-200,16 9955,-198,-336,27 9171,-32,-55,4 9569,-30,-51,4 8895,-143,-242,19 8915,-34,-58,5
8634,-296,-501,40 9464,-114,-194,16 9475,-25,-42,3 8992,-14,-25,2 8882,-82,-140,11 9585,-55,-93,8 8698,-1,-2,0 8680,-34,-58,5
8647,-854,-1447,116 8636,-231,-392,31 9943,-21,-36,3 9465,-49,-82,7 8670,-128,-218,17 8658,-582,-987,79 8659,-153,-259,21 8648,-486,-824,66
8637,-43,-73,6 8624,-53,-90,7 9425,-5,-9,1 8906,-1,-2,0 9962,-3,-6,0 8649,-162,-275,22 8650,0,-1,0
"""

def evaluated_snapshot(*, obj):
    graph = bpy.context.evaluated_depsgraph_get()
    evaluated = obj.evaluated_get(graph)
    mesh = evaluated.data
    world = evaluated.matrix_world.copy()
    return {
        "points": [world @ vertex.co for vertex in mesh.vertices],
        "faces": tuple(tuple(poly.vertices) for poly in mesh.polygons),
    }

def repair_medial_lids(*, body, samples):
    name = "PH2_C108_MedialCanthusVolume"
    vertex_count = len(body.data.vertices)
    world_deltas = {}
    for token in samples.split():
        index, dx, dy, dz = map(int, token.split(","))
        if index in world_deltas or not 0 <= index < vertex_count:
            raise RuntimeError(f"Invalid c108 control index: {index}")
        world_deltas[index] = Vector((dx, dy, dz)) * 1e-6
    if len(world_deltas) != 167:
        raise RuntimeError("Expected exactly 167 c108 controls")
    if body.mode != 'OBJECT' or body.show_only_shape_key:
        raise RuntimeError("Expected the checkpoint in Object Mode with the fitted key stack visible")
    keys = body.data.shape_keys
    if keys and (not keys.use_relative or keys.key_blocks.get(name) is not None):
        raise RuntimeError("Expected the uncorrected checkpoint with relative shape keys")

    bpy.context.view_layer.update()
    before = evaluated_snapshot(obj=body)
    direct = len(before["points"]) == vertex_count and not any(
        modifier.show_viewport for modifier in body.modifiers
    )
    if direct and any(not 1.54 < before["points"][i].z < 1.75 for i in world_deltas):
        raise RuntimeError("Evaluated controls do not match the checkpoint's facial region")

    basis = keys.reference_key if keys else body.shape_key_add(name="Basis", from_mix=False)
    linear = body.matrix_world.to_3x3()
    inverse = linear.inverted()
    key = body.shape_key_add(name=name, from_mix=False)
    key.relative_key = basis
    for index, control in enumerate(key.data):
        base = key.relative_key.data[index].co
        target = world_deltas.get(index)
        control.co = base if target is None else base + inverse @ target
    key.value = 1.0
    body.active_shape_key_index = body.data.shape_keys.key_blocks.find(name)
    body.data.update()
    bpy.context.view_layer.update()

    tolerance = 6e-7
    zero = Vector((0.0, 0.0, 0.0))
    stored_error = max(
        (linear @ (control.co - key.relative_key.data[i].co) - world_deltas.get(i, zero)).length
        for i, control in enumerate(key.data)
    )
    if stored_error > tolerance or key.mute or key.value != 1.0 or body.active_shape_key != key:
        raise RuntimeError("The stored Basis-relative correction is not exact and active")
    after = evaluated_snapshot(obj=body)
    if len(before["points"]) != len(after["points"]) or before["faces"] != after["faces"]:
        raise RuntimeError("The correction changed evaluated topology")
    changes = [new - old for old, new in zip(before["points"], after["points"])]
    off_head = max((d.length for p, d in zip(before["points"], changes) if p.z < 1.54), default=0.0)
    positive_x = max((-d.y for p, d in zip(before["points"], changes) if p.x > 0.0), default=0.0)
    negative_x = max((-d.y for p, d in zip(before["points"], changes) if p.x < 0.0), default=0.0)
    if off_head > tolerance or min(positive_x, negative_x) < 0.0002:
        raise RuntimeError("Evaluated geometry did not retain a localized bilateral forward correction")
    evaluated_error = None
    if direct:
        evaluated_error = max((d - world_deltas.get(i, zero)).length for i, d in enumerate(changes))
        if evaluated_error > tolerance:
            raise RuntimeError("Evaluated control displacements do not match the c108 field")

    print(json.dumps({
        "phase": "Facial structure",
        "object": body.name,
        "key": key.name,
        "active_value": float(key.value),
        "verified_controls": len(world_deltas),
        "stored_max_error_m": stored_error,
        "evaluated_max_error_m": evaluated_error,
        "evaluated_peak_forward_m": {"positive_x": positive_x, "negative_x": negative_x},
        "evaluated_peak_below_chin_m": off_head,
        "evaluated_topology_unchanged": True,
        "locked_view_review": "pending harness renders and three independent visual reviews",
    }, sort_keys=True))

body = scene.objects.get("SM_BaseBody")
if body is None or body.type != 'MESH':
    raise RuntimeError("SM_BaseBody is missing from the staged checkpoint")
repair_medial_lids(body=body, samples=samples)