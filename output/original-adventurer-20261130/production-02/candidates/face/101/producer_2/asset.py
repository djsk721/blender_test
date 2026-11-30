from mathutils.bvhtree import BVHTree

def decode(*, table):
    fields = ("index", "dx", "dy", "dz")
    result = {}
    for token in table.split():
        columns = token.split(",")
        if len(columns) != len(fields):
            raise ValueError(f"Expected index,dx,dy,dz; got {token!r}")
        row = {field: int(columns[i]) for i, field in enumerate(fields)}
        index = row["index"]
        if index in result:
            raise ValueError(f"Duplicate native control {index}")
        result[index] = Vector((row["dx"], row["dy"], row["dz"])) * 1e-6
    return result

ORBIT = """
8614,159,-181,0 8615,79,0,0 8624,734,-269,0 8625,517,0,0 8626,241,0,0 8627,70,0,0 8628,21,0,0 8629,33,0,0
8630,45,0,0 8634,1580,-422,0 8635,1651,-15,0 8636,1472,0,0 8637,748,0,0 8644,2069,-462,0 8645,1990,-104,0 8654,2169,-415,-8
8655,2038,-82,0 8665,2036,-503,-8 8666,2037,-134,0 8676,1696,-613,0 8677,1926,-247,0 8678,1915,-25,0 8679,1114,0,0 8687,904,-496,0
8688,646,-72,0 8689,372,0,0 8690,196,0,0 8691,93,0,0 8692,10,0,0 8698,237,-343,0 8699,97,0,0 8700,3,0,0
8709,-192,-307,0 8710,-14,0,0 8720,-699,-365,0 8721,-162,-2,0 8722,-5,0,0 8731,-1532,-464,0 8732,-861,-24,0 8733,-423,0,0
8734,-145,0,0 8735,-13,0,0 8742,-2367,-606,0 8743,-2348,-106,0 8744,-2096,-4,0 8745,-938,0,0 8746,-18,-1,0 8753,-2748,-557,0
8754,-3046,-287,0 8755,-2946,-77,0 8756,-1161,-38,0 8764,-2891,-480,-25 8765,-3196,-311,0 8766,-3034,-112,0 8767,-1148,-55,0 8775,-2746,-524,0
8776,-3030,-387,0 8777,-3039,-160,0 8778,-1477,-71,0 8779,-51,-32,0 8786,-2321,-458,0 8787,-1924,-123,0 8788,-1537,0,0 8789,-1107,0,0
8790,-411,0,0 8797,-1428,-263,0 8798,-648,0,0 8799,-236,0,0 8800,-50,0,0 8801,-9,0,0 8802,-5,0,0 8808,-671,-169,0
8809,-124,0,0 8819,-212,-126,0 8820,-11,0,0 8873,1597,-620,-184 8874,2006,-552,-138 8875,2138,-30,-26 8876,2079,-13,-19 8877,2522,-147,-64
8878,1501,-525,-196 8879,137,-461,-197 8880,-597,-588,-197 8881,-1921,-580,-196 8882,1228,-572,-390 8883,-1513,-574,-348 8884,-2227,-632,-371 8885,-2756,-574,-290
8886,1832,-33,-23 8887,-611,-664,-383 8888,1910,-506,-322 8889,-2924,-451,-71 8890,2426,-151,-64 8891,100,-706,-186 8892,-652,-728,-190 8893,-1926,-710,-179
8894,-2533,-711,-176 8895,1251,-677,-375 8896,-1327,-712,-62 8897,-2085,-683,-16 8898,-2584,-813,-182 8899,-457,-836,-145 8900,-2741,-548,-72 8902,1954,-496,-295
8903,2462,-159,-66 8904,1588,-28,-15 8905,1968,-701,-306 8906,1268,-902,-394 8907,-744,-902,-394 8908,-1738,-902,-394 8909,-2465,-880,-381 8910,-2680,-481,-337
8911,-3070,-253,-90 8912,-2009,-619,-196 8913,-561,-477,-195 8914,195,-469,-197 8915,1460,-469,-196 8916,-2602,-816,-180 8917,-2747,-538,-161 8918,1926,-10,-16
8919,1687,-6,-7 8938,1304,-718,-198 8949,-999,-523,0 8950,-632,-558,0 8968,901,-453,0 8969,-3268,-327,-87 8976,-2035,-377,-8 8979,-1338,286,0
8981,-139,0,0 8993,1097,-10,-4 8997,0,-164,0 9012,-110,653,0 9032,1954,35,0 9033,326,108,0 9034,-2023,589,0 9035,-3055,118,0
9036,-1858,-1,0 9037,-16,0,0 9038,-2104,-26,-9 9040,410,-189,0 9059,60,352,0 9065,1349,0,-3 9068,0,-38,0 9120,-1745,11,0
9121,65,-495,0 9122,-2138,-115,0 9123,-3006,-229,-44 9168,-1128,-5,-3 9171,1925,-70,-7 9172,280,-774,-222 9173,-1874,-620,-160 9174,-3174,-96,-121
9179,-417,-279,-40 9186,223,-280,-84 9187,-243,-558,0 9188,1974,221,0 9189,807,-313,-105 9190,610,-342,-14 9191,198,-477,0 9199,0,-6,0
9327,-1135,-317,-21 9332,26,0,0 9398,-572,594,0 9399,-954,269,0 9400,-821,-686,-185 9401,-1838,-902,-344 9402,-805,-902,-329 9403,314,-902,-357
9404,1282,-902,-365 9405,-3055,-235,-40 9406,-2746,-52,-43 9407,-1902,-27,-28 9408,-3139,-503,-193 9409,-2844,-816,-303 9410,-2716,-387,-90 9411,-2613,-818,-288
9423,748,14,0 9424,907,494,0 9425,2030,-83,-26 9464,1992,-683,-238 9465,1914,-527,-139 9470,334,-902,-394 9471,896,-469,-197 9472,-1345,-539,-195
9473,342,-620,-381 9474,408,-789,-269 9475,881,-350,-197 9476,868,-630,-176 9477,-1332,-525,-197 9478,-1379,-708,-190 9569,1808,-232,-34 9570,2003,-346,-132
9571,2089,-377,-135 9572,2471,-331,-145 9573,2422,0,-117 9574,2388,-8,-16 9577,1309,-283,-90 9578,-1955,-77,-32 9579,-3342,-160,-47 9580,-3046,-57,-7
9581,-2075,-134,-20 9582,-928,-400,-89 9583,297,-583,-147 9584,1500,-430,-98 9585,2250,-383,-104 9587,2195,-353,-118 9588,2392,-72,-83 9589,2446,-17,0
9721,-3169,-483,-206 9722,-2726,-563,-259 9723,-2987,-287,-114 9724,-2923,-432,-111 9725,-2923,-277,-244 9726,224,-558,0 9727,204,-558,0 9728,-89,-558,0
9729,-4,-535,0 9732,-124,-549,0 9733,0,-205,0 9744,772,-466,0 9745,926,-558,0 9750,-1,-44,0 9898,-2304,-696,-196 9900,-718,-10,0
9902,-2308,-323,0 9903,-2285,-759,-188 9905,-2690,-412,0 9906,-2460,-609,-188 9910,-2018,-34,-2 9911,-2679,-589,-132 9915,-2931,-522,-140 9917,-2805,-644,-157
9919,-3195,-312,-87 9940,2486,-13,-14 9941,1477,-16,-15 9942,1799,-18,-19 9944,2100,-405,0 9946,998,-10,-9 9949,1603,-746,-134 9950,1970,-557,-136
9951,162,-753,-81 9952,-616,-802,-98 9953,-1932,-880,-106 9954,-2583,-677,-52 9955,1367,-556,0 9956,-1160,-667,0 9957,-1935,-669,0 9958,-2427,-654,0
9959,-292,-640,0 9960,-2729,-514,-242 9961,1952,-723,-123 9962,566,-590,0 9963,930,-743,-96 9964,-1359,-859,-120 9965,-2644,-586,0 9966,-2319,-794,-64
9967,-2713,-546,-116 9968,2075,-460,-22 9972,-153,-177,0 9973,-75,0,0 9982,-723,-299,0 9983,-506,0,0 9984,-232,0,0 9985,-64,0,0
9986,-17,0,0 9987,-28,0,0 9988,-43,0,0 9992,-1570,-427,0 9993,-1635,-7,0 9994,-1459,0,0 9995,-748,0,0 10002,-2062,-481,0
10003,-2598,-150,0 10004,-1408,-1,0 10012,-2174,-439,0 10013,-2035,-100,0 10023,-2040,-516,-3 10024,-2593,-199,0 10025,-1433,-2,0 10034,-1683,-630,0
10035,-1926,-224,0 10036,-1931,-24,0 10037,-1138,0,0 10045,-898,-498,0 10046,-648,-100,0 10047,-379,0,0 10048,-204,0,0 10049,-98,0,0
10050,-11,0,0 10056,-232,-345,0 10057,-98,0,0 10058,-4,0,0 10067,197,-309,0 10068,15,0,0 10078,706,-367,0 10079,165,-2,0
10080,6,0,0 10089,1542,-464,0 10090,868,-24,0 10091,430,0,0 10092,148,0,0 10093,13,0,0 10100,2378,-623,0 10101,2358,-121,0
10102,2103,-5,0 10103,931,-1,0 10104,15,-2,0 10111,2759,-553,0 10112,3055,-282,0 10113,2940,-77,0 10114,1143,-38,0 10122,2900,-471,-9
10123,3205,-305,0 10124,3025,-107,0 10125,1134,-56,0 10133,2756,-524,0 10134,3039,-394,0 10135,3040,-162,0 10136,1472,-72,0 10137,50,-32,0
10144,2328,-461,0 10145,1922,-119,0 10146,1530,0,0 10147,1098,0,0 10148,409,0,0 10149,1,0,0 10155,1429,-264,0 10156,644,0,0
10157,230,0,0 10158,47,0,0 10159,7,0,0 10160,4,0,0 10166,672,-141,0 10167,122,0,0 10177,214,-121,0 10178,11,0,0
10231,-1562,-644,-190 10232,-2046,-591,-149 10233,-2163,-54,-32 10234,-2115,-24,-28 10235,-2552,-160,-67 10236,-1485,-400,-197 10237,-125,-468,-197 10238,608,-573,-197
10239,1936,-610,-195 10240,-1214,-586,-387 10241,1518,-581,-348 10242,2234,-623,-372 10243,2759,-495,-284 10244,-1823,-52,-30 10245,614,-660,-378 10246,-1892,-556,-339
10247,2907,-474,-46 10248,-2407,-155,-66 10249,-88,-705,-186 10250,663,-729,-191 10251,1942,-699,-178 10252,2550,-717,-177 10253,-1238,-685,-375 10254,1335,-711,-61
10255,2095,-672,-14 10256,2590,-657,-37 10257,459,-811,-121 10258,2752,-537,-23 10260,-1946,-717,-325 10261,-2469,-172,-66 10262,-1585,-37,-19 10263,-1954,-741,-323
10264,-1258,-901,-394 10265,750,-902,-394 10266,1743,-902,-394 10267,2470,-877,-380 10268,2752,-396,-323 10269,3078,-240,-66 10270,2020,-564,-196 10271,571,-478,-195
10272,-184,-469,-197 10273,-1448,-469,-196 10274,2620,-730,-178 10275,2759,-532,-162 10276,-1880,-20,-25 10277,-1644,-12,-12 10296,-1293,-805,-238 10307,1002,-530,0
10308,635,-558,0 10326,-897,-475,0 10327,3291,-290,-84 10334,2048,-375,-8 10337,1319,306,0 10339,130,0,0 10351,-1100,-15,-6 10355,0,-161,0
10370,112,653,0 10390,-1976,53,0 10391,-319,104,0 10392,2018,588,0 10393,3042,99,0 10394,1865,-1,0 10395,15,0,0 10396,2069,-26,-9
10398,-411,-185,0 10417,-59,353,0 10423,-1341,0,-7 10426,0,-39,0 10469,-1091,-3,0 10478,1726,10,0 10479,-64,-494,0 10480,2129,-112,0
10481,3017,-232,-56 10526,1123,-4,-3 10529,-2462,-129,-3 10530,-272,-771,-222 10531,1877,-613,-158 10532,3059,-57,-68 10537,424,-281,-38 10544,-213,-280,-82
10545,247,-558,0 10546,-1963,280,0 10547,-794,-314,-103 10548,-599,-345,-13 10549,-190,-483,0 10557,0,-3,0 10685,1143,-318,-21 10690,-27,0,0
10756,571,626,0 10757,959,267,0 10758,825,-588,-149 10759,1844,-902,-345 10760,813,-902,-334 10761,-306,-902,-356 10762,-1269,-902,-366 10763,3120,-156,-7
10764,2684,-32,-32 10765,1854,-20,-22 10766,3165,-480,-195 10767,2908,-733,-285 10768,2710,-431,-103 10769,2608,-831,-287 10781,-760,13,0 10782,-903,516,0
10783,-2022,-97,-28 10822,-1978,-701,-224 10823,-1899,-569,-152 10828,-336,-902,-394 10829,-883,-469,-197 10830,1357,-535,-195 10831,-336,-622,-380 10832,-404,-786,-274
10833,-868,-360,-197 10834,-852,-641,-179 10835,1342,-514,-197 10836,1388,-698,-187 10927,-1797,-243,-35 10928,-2001,-346,-128 10929,-2101,-397,-140 10930,-2460,-376,-164
10931,-2420,-7,-162 10932,-2389,-4,-58 10935,-1296,-281,-88 10936,1933,-72,-30 10937,3333,-168,-53 10938,3039,-101,-17 10939,2076,-128,-19 10940,933,-405,-91
10941,-288,-584,-148 10942,-1492,-450,-104 10943,-2236,-364,-93 10945,-2230,-358,-120 10946,-2523,-152,-72 10947,-2477,-9,-7 11079,3230,-305,-187 11080,2738,-558,-231
11081,2992,-276,-63 11082,2909,-455,-54 11083,3005,-159,-174 11084,-216,-558,0 11085,-199,-558,0 11086,90,-558,0 11087,5,-533,0 11090,123,-548,0
11091,0,-203,0 11102,-761,-469,0 11103,-917,-558,0 11108,1,-43,0 11254,2317,-722,-196 11256,713,-11,0 11258,2315,-319,0 11259,2302,-762,-189
11261,2698,-362,-4 11262,2477,-592,-187 11266,1998,-29,-3 11267,2692,-577,-117 11271,2940,-454,-138 11273,2816,-564,-144 11275,3203,-310,-92 11296,-2555,-9,-37
11297,-1448,-27,-20 11298,-1808,-32,-25 11300,-2140,-431,-14 11302,-979,-18,-13 11398,-1552,-778,-125 11399,-1996,-637,-148 11400,-151,-757,-83 11401,627,-793,-97
11402,1946,-892,-106 11403,2596,-722,-64 11404,-1357,-566,0 11405,1167,-667,0 11406,1944,-669,0 11407,2437,-653,0 11408,294,-649,0 11409,2740,-511,-216
11410,-1943,-691,-129 11411,-561,-592,0 11412,-911,-727,-88 11413,1370,-860,-123 11414,2653,-585,0 11415,2338,-766,-49 11416,2724,-543,-81 11417,-2098,-478,-82
"""
MOUTH = """
8829,0,128,101 8830,0,140,1260 8831,0,0,1150 8832,0,0,1150 8846,0,340,46 8848,0,340,12 8849,0,-352,-40 8850,0,-91,96
8851,0,-145,523 8852,0,0,1150 8853,0,340,0 8854,0,340,244 8855,0,340,594 8856,0,67,393 8859,0,0,113 8865,0,-160,1185
8867,0,340,0 8868,0,340,10 8869,0,280,241 8870,0,-160,1185 8871,0,340,68 8872,0,340,0 8954,0,85,83 8955,0,35,28
8962,0,-1209,136 8975,0,-1615,-173 8985,0,180,66 8988,0,0,46 9201,0,0,175 9202,0,0,224 9203,0,0,-68 9204,0,0,-25
9250,0,-133,-16 9251,0,-1244,134 9381,0,140,261 9557,0,-1309,35 9558,0,-1077,44 9559,0,0,-30 9560,0,0,-30 9651,0,0,1150
9652,0,0,1150 9659,0,-647,20 9660,0,-1033,3 9671,0,-1151,-60 9672,0,-1267,184 9681,0,0,1150 10188,0,0,1150 10189,0,0,1150
10190,0,0,1150 10204,0,340,343 10206,0,340,34 10207,0,-495,-119 10208,0,-225,-23 10209,0,-14,814 10210,0,0,1150 10211,0,340,0
10212,0,340,213 10213,0,340,459 10214,0,-321,299 10217,0,0,45 10218,0,0,406 10223,-44,-92,1184 10225,0,340,0 10226,0,340,37
10227,0,340,537 10228,-44,-92,1184 10229,0,340,360 10230,0,340,0 10312,0,0,-174 10320,-110,-1403,308 10333,0,-1580,-187 10343,0,0,94
10346,0,0,46 10559,0,58,277 10561,0,0,21 10609,-110,-1548,336 10739,0,211,0 10914,0,0,46 10915,-44,-1242,-21 10916,-44,-1430,-41
11009,0,0,1150 11010,0,0,1150 11017,0,-1061,4 11018,0,-1247,-28 11029,0,-1041,13 11030,0,-1203,251 11039,0,0,1150
"""

def native_state(*, obj):
    mesh = obj.data
    return dict(mesh=mesh.as_pointer(), transform=tuple(map(tuple, obj.matrix_world)),
                edges=tuple((tuple(e.vertices), e.use_seam, e.use_edge_sharp) for e in mesh.edges),
                faces=tuple((tuple(p.vertices), p.material_index, p.use_smooth) for p in mesh.polygons),
                points=tuple((tuple(v.co), tuple((g.group, g.weight) for g in v.groups)) for v in mesh.vertices),
                groups=tuple((g.name, g.index, g.lock_weight) for g in obj.vertex_groups),
                slots=tuple((s.link, s.material.as_pointer() if s.material else None) for s in obj.material_slots),
                uv=tuple((u.name, u.active_render, tuple(tuple(d.vector) for d in u.uv)) for u in mesh.uv_layers))

def key_state(*, obj, prefix=None):
    keys = obj.data.shape_keys
    if keys is None:
        return ()
    return tuple((k.name, k.relative_key.name if k.relative_key else None, k.value, k.mute,
                  k.vertex_group, k.slider_min, k.slider_max, k.interpolation, tuple(tuple(p.co) for p in k.data))
                 for k in list(keys.key_blocks)[:prefix])

def evaluated(*, obj):
    eo = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = eo.to_mesh()
    try:
        matrix = eo.matrix_world.copy()
        mesh.calc_loop_triangles()
        return dict(v=[matrix @ v.co for v in mesh.vertices],
                    faces=tuple(tuple(p.vertices) for p in mesh.polygons),
                    tris=tuple(tuple(t.vertices) for t in mesh.loop_triangles))
    finally:
        eo.to_mesh_clear()

def layer(*, obj, name, sparse=None, uniform=None):
    assert (sparse is None) != (uniform is None)
    if obj.data.shape_keys is None:
        obj.shape_key_add(name="Basis", from_mix=False)
    basis = obj.data.shape_keys.reference_key
    key = obj.shape_key_add(name=name, from_mix=False)
    key.relative_key = basis
    linear = obj.matrix_world.to_3x3()
    inverse = linear.inverted()
    zero = Vector((0, 0, 0))
    common = inverse @ uniform if uniform is not None else None
    for i, src in enumerate(key.relative_key.data):
        local = common if common is not None else inverse @ sparse.get(i, zero)
        key.data[i].co = src.co + local
    obj.data.shape_keys.update_tag()
    error = max((linear @ (p.co - basis.data[i].co) -
                 (uniform if uniform is not None else sparse.get(i, zero))).length
                for i, p in enumerate(key.data))
    assert key.relative_key == basis and error < 2e-7, (name, error)
    return key

def tree(*, sample):
    return BVHTree.FromPolygons(sample["v"], sample["tris"], all_triangles=True)

def view_direction(*, yaw):
    a = math.radians(yaw)
    return Vector((math.sin(a), math.cos(a), 0.0))

def eye_probe(*, shell, eye_tree, other_tree, skin_tree, yaw):
    direction = view_direction(yaw=yaw)
    across = Vector((direction.y, -direction.x, 0.0))
    up = Vector((0.0, 0.0, 1.0))
    pitch = 0.0004
    u = [p.dot(across) for p in shell["v"]]
    z = [p.z for p in shell["v"]]
    pixels = set()
    for i in range(math.floor(min(u)/pitch), math.ceil(max(u)/pitch)):
        for j in range(math.floor(min(z)/pitch), math.ceil(max(z)/pitch)):
            origin = (across*(i+.5) + up*(j+.5))*pitch - direction*.4
            depth = eye_tree.ray_cast(origin, direction, .8)[3]
            if depth is not None and all(h is None or h >= depth for h in
                                         (t.ray_cast(origin, direction, .8)[3] for t in (skin_tree, other_tree))):
                pixels.add((i, j))
    count = len(pixels)
    largest, components = 0, 0
    while pixels:
        pending = [pixels.pop()]
        size = 0
        while pending:
            i, j = pending.pop()
            size += 1
            for p in ((i-1, j), (i+1, j), (i, j-1), (i, j+1)):
                if p in pixels:
                    pixels.remove(p)
                    pending.append(p)
        largest = max(largest, size)
        components += 1
    return dict(area_mm2=round(count*(pitch*1000)**2, 2), components=components,
                largest_component_pixels=largest)

def mouth_probe(*, sample, skin_tree, controls, yaw):
    direction = view_direction(yaw=yaw)
    across = Vector((direction.y, -direction.x, 0.0))
    up = Vector((0.0, 0.0, 1.0))
    points = [sample["v"][i] for i in controls]
    coords = [p.dot(across) for p in points]
    heights = [p.z for p in points]
    pitch = .0002
    max_run, count, deepest = 0, 0, 0.0
    backing = {i for i, tri in enumerate(sample["tris"]) if controls.intersection(tri)}
    for i in range(math.floor((min(coords)-.004)/pitch), math.ceil((max(coords)+.004)/pitch)):
        run = 0
        hits = []
        for j in range(math.floor((min(heights)-.005)/pitch), math.ceil((max(heights)+.005)/pitch)):
            origin = (across*(i+.5) + up*(j+.5))*pitch - direction*.4
            hit = skin_tree.ray_cast(origin, direction, .8)
            hits.append(dict(triangle=hit[2], depth=hit[3]))
            if hit[2] in backing:
                run += 1
                count += 1
                max_run = max(run, max_run)
            else:
                run = 0
        flank = [h["depth"] for h in hits if h["depth"] is not None and h["triangle"] not in backing]
        if flank:
            baseline = max(flank)
            deepest = max(deepest, max((h["depth"]-baseline for h in hits if h["triangle"] in backing), default=0.0))
    return dict(sample_pitch_mm=pitch*1000, max_visible_backing_run_mm=max_run*pitch*1000,
                backing_area_mm2=count*(pitch*1000)**2, max_recession_beyond_flanking_skin_mm=deepest*1000)

def body_at(*, obj, orbital_key, mouth_key, orbital_value, mouth_value):
    orbital_key.value = orbital_value
    mouth_key.value = mouth_value
    bpy.context.view_layer.update()
    return bt.evaluated_world_vertices(obj=obj)

def normal(*, vertices, tri):
    return (vertices[tri[1]]-vertices[tri[0]]).cross(vertices[tri[2]]-vertices[tri[0]]).normalized()

def local_pairs(*, sample, skin_tree, moved):
    tris = sample["tris"]
    local = [i for i, tri in enumerate(tris) if moved.intersection(tri)]
    if not local:
        return set()
    patch = BVHTree.FromPolygons(sample["v"], [tris[i] for i in local], all_triangles=True)
    return {(min(local[i], j), max(local[i], j)) for i, j in patch.overlap(skin_tree)
            if not set(tris[local[i]]).intersection(tris[j])}

orbit = decode(table=ORBIT)
mouth = decode(table=MOUTH)
body = scene.objects["SM_BaseBody"]
left = scene.objects["SM_Eye_Seated_L"]
right = scene.objects["SM_Eye_Seated_R"]
objects = (body, left, right)
seat = Vector((0, -1968e-6, 0))
zero = Vector((0, 0, 0))
tolerance = 8e-7
names = dict(orbit="C103_OrbitalAperture", mouth="C103_SealedMouth", seat="C103_ForwardEyeSeat")
assert body.vertex_groups.get("ANAT_Head") is not None
indices = orbit.keys() | mouth.keys()
assert 0 <= min(indices) and max(indices) < len(body.data.vertices)
for obj in objects:
    assert obj.type == 'MESH' and obj.data.users == 1 and not obj.show_only_shape_key
    keys = obj.data.shape_keys
    assert keys is None or (keys.use_relative and all(keys.key_blocks.get(n) is None for n in names.values()))

inventory = {o.name: o.as_pointer() for o in bpy.data.objects}
bpy.context.view_layer.update()
native = {o.name: native_state(obj=o) for o in objects}
old_keys = {o.name: key_state(obj=o) for o in objects}
before = {o.name: evaluated(obj=o) for o in objects}
orb = layer(obj=body, name=names["orbit"], sparse=orbit)
lip = layer(obj=body, name=names["mouth"], sparse=mouth)
eye_layers = [layer(obj=o, name=names["seat"], uniform=seat) for o in (left, right)]
orb_only = body_at(obj=body, orbital_key=orb, mouth_key=lip, orbital_value=1.0, mouth_value=0.0)
mouth_only = body_at(obj=body, orbital_key=orb, mouth_key=lip, orbital_value=0.0, mouth_value=1.0)
orb.value = lip.value = 1.0
for key in eye_layers:
    key.value = 1.0
bpy.context.view_layer.update()
after = {o.name: evaluated(obj=o) for o in objects}

assert {o.name: o.as_pointer() for o in bpy.data.objects} == inventory
assert all(k.value == 1.0 and not k.mute for k in (orb, lip, *eye_layers))
eye_error = {}
for obj in objects:
    n = obj.name
    assert native_state(obj=obj) == native[n]
    assert key_state(obj=obj, prefix=len(old_keys[n])) == old_keys[n]
    assert len(before[n]["v"]) == len(after[n]["v"]) and before[n]["faces"] == after[n]["faces"]
    if obj != body:
        assert before[n]["tris"] == after[n]["tris"]
        eye_error[n] = max((b-a-seat).length for a, b in zip(before[n]["v"], after[n]["v"]))
        assert eye_error[n] < tolerance, (n, eye_error[n])

initial = before[body.name]
final = after[body.name]
p0, p1 = initial["v"], final["v"]
assert len(orb_only) == len(mouth_only) == len(p1)
additivity_error = max((d-b-c+a).length for a, b, c, d in zip(p0, orb_only, mouth_only, p1))
outside_motion = max(((b-a).length for a, b in zip(p0, p1) if a.z < 1.52), default=0.0)
assert additivity_error < tolerance and outside_motion < tolerance
native_order = len(p0) == len(body.data.vertices) and initial["faces"] == tuple(tuple(p.vertices) for p in body.data.polygons)
body_error = None
if native_order and not any(m.show_viewport for m in body.modifiers):
    body_error = dict(
        orbit=max((b-a-orbit.get(i, zero)).length for i, (a, b) in enumerate(zip(p0, orb_only))),
        mouth=max((b-a-mouth.get(i, zero)).length for i, (a, b) in enumerate(zip(p0, mouth_only))),
        combined=max((b-a-orbit.get(i, zero)-mouth.get(i, zero)).length for i, (a, b) in enumerate(zip(p0, p1))))
    assert max(body_error.values()) < tolerance, body_error

moved = {i for i, (a, b) in enumerate(zip(p0, p1)) if (b-a).length > tolerance/2}
affected = [t for t in final["tris"] if moved.intersection(t)]
skin0 = tree(sample=initial)
skin1 = tree(sample=final)
new_pairs = None
if initial["tris"] == final["tris"]:
    new_pairs = len(local_pairs(sample=final, skin_tree=skin1, moved=moved) -
                    local_pairs(sample=initial, skin_tree=skin0, moved=moved))
report = dict(phase=PHASE, orbit_controls=len(orbit), mouth_controls=len(mouth), moved_evaluated_points=len(moved),
              new_nonadjacent_triangle_pairs=new_pairs, body_motion_error_m=body_error,
              eye_seat_error_m=eye_error, additivity_error_m=additivity_error, outside_motion_m=outside_motion,
              minimum_normal_agreement=min((normal(vertices=p0, tri=t).dot(normal(vertices=p1, tri=t))
                                            for t in affected), default=1.0))
samples = (dict(label="original", state=before, skin=skin0), dict(label="corrected", state=after, skin=skin1))
for sample in samples:
    state = sample["state"]
    skin = sample["skin"]
    bounds = [tree(sample=state[o.name]) for o in (left, right)]
    record = {}
    for i, obj in enumerate((left, right)):
        record[obj.name] = dict(shell_skin_triangle_pairs=len(bounds[i].overlap(skin)),
                                exposure={str(y): eye_probe(shell=state[obj.name], eye_tree=bounds[i],
                                                            other_tree=bounds[1-i], skin_tree=skin, yaw=y)
                                          for y in (0, -35, 35, -90)})
    if native_order:
        record["mouth_backing_probe"] = {str(y): mouth_probe(sample=state[body.name], skin_tree=skin,
                                                            controls={8865, 8870, 10223, 10228}, yaw=y)
                                         for y in (0, -35, 35, -72, 72)}
    report[sample["label"]] = record
print(json.dumps(report, sort_keys=True))