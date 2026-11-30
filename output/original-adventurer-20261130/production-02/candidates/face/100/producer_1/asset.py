from array import array
from mathutils.bvhtree import BVHTree

orbital = """
8654,0,8,0 8665,0,-7,0 8764,0,-15,0 8873,0,206,0 8874,0,165,0 8875,0,512,0 8876,0,269,0 8877,0,828,0
8878,0,1265,0 8879,0,803,0 8880,0,676,0 8881,0,514,0 8882,0,673,0 8883,0,622,0 8884,0,148,0 8885,0,81,0
8886,0,530,0 8887,0,422,0 8888,0,728,0 8889,0,-76,0 8890,0,861,0 8891,0,112,0 8892,0,107,0 8893,0,66,0
8894,0,-38,0 8895,0,164,0 8896,0,169,0 8898,0,-56,0 8899,0,33,0 8900,0,-17,0 8902,0,464,0 8903,0,370,0
8904,0,479,0 8905,0,1195,0 8906,0,1446,0 8907,0,878,0 8908,0,1493,0 8909,0,927,0 8910,0,245,0 8911,0,-152,0
8912,-55,214,54 8913,0,549,0 8914,0,709,0 8915,0,951,0 8916,0,210,0 8917,0,284,0 8918,0,280,0 8919,0,361,0
8938,0,518,0 8949,-457,-2596,443 8950,-128,-1851,124 8960,-42,-940,41 8965,-10,-34,10 8968,0,-864,0 8969,0,-397,0 8970,-14,-1052,13
8974,-232,-1603,225 8976,-162,-929,157 8979,0,601,0 8981,0,2177,0 8993,0,10,0 8995,-287,-974,278 8996,0,-787,0 8997,0,-1650,0
8998,0,-149,0 8999,0,-30,0 9002,0,226,0 9011,0,2106,0 9012,0,1206,0 9013,0,490,0 9024,0,1274,0 9025,0,432,0
9026,0,188,0 9027,0,126,0 9032,0,721,0 9033,0,-1338,0 9034,0,200,0 9037,-531,-2831,515 9038,0,-861,0 9039,0,-220,0
9040,0,-517,0 9050,-489,-1678,474 9059,0,1862,0 9060,0,221,0 9063,0,-36,0 9065,0,556,0 9068,0,-922,0 9080,0,263,0
9083,-267,-956,258 9084,-526,-2834,510 9091,0,19,0 9092,0,904,0 9093,0,2234,0 9094,0,2407,0 9096,0,2312,0 9097,0,2437,0
9118,0,1678,0 9119,0,1184,0 9120,0,97,0 9121,0,-2056,0 9122,-166,-1439,161 9123,-6,-338,6 9138,-23,-77,22 9139,-331,-1920,320
9140,-474,-2655,459 9141,-50,-1207,49 9142,-408,-2432,396 9166,0,-618,0 9167,0,-649,0 9168,0,-563,0 9171,0,-148,0 9172,0,74,0
9173,0,392,0 9174,0,-118,0 9175,0,-533,0 9177,-92,-312,89 9178,-216,-735,209 9179,0,-499,0 9180,0,2407,0 9181,0,144,0
9186,0,-278,0 9187,0,-1271,0 9188,0,763,0 9189,0,108,0 9190,0,-451,0 9191,0,-877,0 9192,0,2001,0 9193,0,1766,0
9194,0,1513,0 9195,0,1429,0 9196,0,1551,0 9197,0,1835,0 9199,0,-138,0 9327,-78,-841,76 9332,0,2576,0 9333,0,3107,0
9344,0,2312,0 9345,0,2407,0 9348,-32,-109,31 9393,0,77,0 9394,0,965,0 9395,0,2173,0 9396,0,2407,0 9397,0,2526,0
9398,0,981,0 9399,0,-961,0 9400,0,-293,0 9401,0,944,0 9402,0,262,0 9403,0,530,0 9404,0,924,0 9405,0,-105,0
9406,0,-342,0 9407,0,-209,0 9409,0,561,0 9410,0,-106,0 9411,0,382,0 9419,0,126,0 9420,0,303,0 9421,0,274,0
9422,0,953,0 9423,0,1534,0 9424,0,703,0 9425,0,857,0 9426,0,97,0 9464,0,783,0 9465,0,409,0 9470,0,1017,0
9471,0,934,0 9472,-34,249,33 9473,0,204,0 9474,0,-44,0 9475,0,1061,0 9476,0,222,0 9477,0,869,0 9478,0,154,0
9569,0,-184,0 9570,0,262,0 9571,0,889,0 9572,0,1394,0 9573,0,713,0 9574,0,453,0 9577,0,23,0 9578,0,-31,0
9581,0,-384,0 9582,0,-671,0 9583,0,-148,0 9584,0,56,0 9585,0,597,0 9587,0,822,0 9588,0,449,0 9589,0,395,0
9690,-92,-491,90 9717,0,829,0 9718,0,1390,0 9721,0,-38,0 9722,0,-25,0 9723,0,-69,0 9724,0,-53,0 9725,0,106,0
9726,0,-1455,0 9727,0,-2190,0 9728,0,-2035,0 9729,0,-2189,0 9732,-121,-2674,117 9733,-43,-1492,42 9734,-531,-2721,515 9735,-487,-2115,472
9738,-375,-1660,363 9739,-212,-740,206 9740,-531,-2669,515 9741,-531,-2242,515 9744,0,-997,0 9745,0,-1054,0 9750,-516,-2350,500 9751,-449,-1925,435
9760,-64,-216,62 9898,0,369,0 9899,-263,-1749,255 9900,-530,-2848,514 9901,-500,-2743,484 9902,-336,-1598,325 9903,0,12,0 9905,-70,-684,68
9906,-2,512,2 9908,-52,-596,51 9910,-35,-1134,34 9911,0,-27,0 9912,-302,-2069,293 9913,-194,-1462,188 9915,0,608,0 9917,0,34,0
9919,0,-398,0 9920,-186,-1676,180 9940,0,305,0 9941,0,292,0 9942,0,258,0 9943,0,18,0 9944,0,350,0 9946,0,244,0
9947,0,200,0 9949,0,128,0 9950,0,128,0 9951,0,-214,0 9952,0,-355,0 9953,0,-321,0 9954,0,-52,0 9960,0,-44,0
9961,0,142,0 9963,0,-64,0 9964,-2,-285,2 9966,0,-112,0 9967,0,-26,0 9968,0,380,0 10122,0,-18,0 10231,0,234,0
10232,0,259,0 10233,0,700,0 10234,0,294,0 10235,0,869,0 10236,0,1223,0 10237,0,787,0 10238,0,735,0 10239,0,438,0
10240,0,683,0 10241,0,623,0 10242,0,161,0 10243,0,59,0 10244,0,659,0 10245,0,430,0 10246,0,692,0 10247,0,-70,0
10248,0,726,0 10249,0,111,0 10250,0,117,0 10251,0,48,0 10252,0,-46,0 10253,0,213,0 10254,0,164,0 10256,0,-11,0
10257,0,37,0 10258,0,-19,0 10260,0,476,0 10261,0,238,0 10262,0,539,0 10263,0,1096,0 10264,0,1623,0 10265,0,840,0
10266,0,1531,0 10267,0,907,0 10268,0,318,0 10269,0,-156,0 10270,59,277,57 10271,0,547,0 10272,0,698,0 10273,0,942,0
10274,0,165,0 10275,0,488,0 10276,0,300,0 10277,0,368,0 10296,0,723,0 10307,452,-2572,438 10308,132,-1861,128 10318,42,-940,41
10323,10,-35,10 10326,0,-912,0 10327,0,-414,0 10328,12,-1045,12 10332,230,-1590,222 10334,166,-900,161 10337,0,619,0 10338,0,2880,0
10339,0,2189,0 10351,0,12,0 10353,293,-994,284 10354,0,-789,0 10355,0,-1650,0 10356,0,-148,0 10357,0,-29,0 10360,0,229,0
10369,0,3733,0 10370,0,1123,0 10371,0,504,0 10382,0,1214,0 10383,0,362,0 10384,0,151,0 10385,0,113,0 10390,0,745,0
10391,0,-1331,0 10392,0,226,0 10395,531,-2834,515 10396,0,-860,0 10397,0,-217,0 10398,0,-529,0 10408,489,-1681,474 10417,0,1531,0
10418,0,236,0 10421,0,-27,0 10423,0,597,0 10426,0,-973,0 10438,0,262,0 10441,266,-956,258 10442,526,-2831,509 10449,0,20,0
10450,0,905,0 10451,0,2227,0 10452,0,2407,0 10453,0,2407,0 10454,0,2407,0 10455,0,2441,0 10476,0,1666,0 10477,0,1188,0
10478,0,104,0 10479,0,-2119,0 10480,166,-1446,161 10481,6,-350,6 10496,23,-77,22 10497,327,-1902,317 10498,474,-2654,459 10499,49,-1202,48
10500,408,-2430,395 10524,0,-616,0 10525,0,-646,0 10526,0,-556,0 10529,0,-231,0 10530,0,49,0 10531,0,426,0 10532,0,-132,0
10533,0,-538,0 10535,96,-327,93 10536,218,-742,211 10537,0,-550,0 10538,0,2407,0 10539,0,140,0 10544,0,-309,0 10545,0,-1305,0
10546,0,802,0 10547,0,96,0 10548,0,-463,0 10549,0,-905,0 10550,0,1991,0 10551,0,1722,0 10552,0,1469,0 10553,0,1411,0
10554,0,1547,0 10555,0,1838,0 10557,0,-118,0 10685,81,-854,78 10690,0,2592,0 10691,0,2860,0 10702,0,2322,0 10703,0,2407,0
10706,32,-108,31 10751,0,34,0 10752,0,866,0 10753,0,2138,0 10754,0,2407,0 10755,0,2514,0 10756,0,940,0 10757,0,-1006,0
10758,0,-326,0 10759,0,978,0 10760,0,228,0 10761,0,506,0 10762,0,1123,0 10763,0,-128,0 10764,0,-356,0 10765,0,-209,0
10767,0,688,0 10768,0,-195,0 10769,0,277,0 10777,0,131,0 10778,0,319,0 10779,0,291,0 10780,0,977,0 10781,0,1544,0
10782,0,727,0 10783,0,772,0 10784,0,105,0 10822,0,648,0 10823,0,442,0 10828,0,997,0 10829,0,909,0 10830,35,244,34
10831,0,198,0 10832,0,-42,0 10833,0,1090,0 10834,0,235,0 10835,0,884,0 10836,0,152,0 10927,0,-261,0 10928,0,342,0
10929,0,392,0 10930,0,1481,0 10931,0,812,0 10932,0,461,0 10935,0,43,0 10936,0,-31,0 10938,0,99,0 10939,0,-339,0
10940,0,-707,0 10941,0,-164,0 10942,0,287,0 10943,0,558,0 10945,0,658,0 10946,0,801,0 10947,0,407,0 11048,89,-476,86
11075,0,826,0 11076,0,1380,0 11079,0,-42,0 11080,0,-17,0 11081,0,-69,0 11082,0,-50,0 11083,0,-27,0 11084,0,-1484,0
11085,0,-2233,0 11086,0,-2071,0 11087,0,-2192,0 11090,126,-2685,122 11091,46,-1486,45 11092,531,-2720,515 11093,487,-2114,472 11096,371,-1646,360
11097,212,-737,205 11098,531,-2683,515 11099,531,-2255,515 11102,0,-981,0 11103,0,-1183,0 11108,518,-2353,501 11109,453,-1929,438 11118,62,-210,60
11254,0,323,0 11255,260,-1732,251 11256,530,-2848,514 11257,498,-2738,483 11258,336,-1610,325 11259,0,20,0 11261,70,-629,68 11262,1,552,1
11264,50,-582,48 11266,34,-1135,34 11267,0,-19,0 11268,303,-2071,293 11269,196,-1470,190 11271,0,-139,0 11273,0,8,0 11275,0,-470,0
11276,184,-1669,178 11296,0,305,0 11297,0,489,0 11298,0,456,0 11299,0,20,0 11300,0,373,0 11302,0,384,0 11303,0,208,0
11398,0,92,0 11399,0,112,0 11400,0,-223,0 11401,0,-340,0 11402,0,-346,0 11403,0,-122,0 11409,0,-23,0 11410,0,157,0
11412,0,-73,0 11413,3,-294,3 11415,0,-92,0 11416,0,-20,0 11417,0,400,0
"""
oral = """
8829,0,128,101 8830,0,140,1260 8831,0,0,1150 8832,0,0,1150 8846,0,340,46 8848,0,340,12 8849,0,-352,-40 8850,0,-91,96
8851,0,-145,523 8852,0,0,1150 8853,0,340,0 8854,0,340,244 8855,0,340,499 8856,0,67,393 8859,0,0,113 8865,0,-160,1185
8867,0,340,0 8868,0,340,10 8869,0,280,205 8870,0,-160,1185 8871,0,340,68 8872,0,340,0 8954,0,85,83 8955,0,35,28
8962,0,-1209,136 8975,0,-1615,-173 8985,0,180,66 8988,0,0,46 9201,0,0,175 9202,0,0,136 9203,0,0,-68 9204,0,0,-25
9250,0,-133,-16 9251,0,-1244,134 9381,0,140,185 9557,0,-1309,35 9558,0,-1077,44 9559,0,0,-30 9560,0,0,-30 9651,0,0,1150
9652,0,0,1150 9659,0,-647,20 9660,0,-1033,3 9671,0,-1151,-60 9672,0,-1267,184 9681,0,0,1150 10188,0,0,1150 10189,0,0,1150
10190,0,0,1150 10204,0,340,343 10206,0,340,34 10207,0,-495,-119 10208,0,-225,-23 10209,0,-14,814 10210,0,0,1150 10211,0,340,0
10212,0,340,213 10213,0,340,459 10214,0,-321,299 10217,0,0,45 10218,0,0,406 10223,-44,-92,1184 10225,0,340,0 10226,0,340,37
10227,0,340,537 10228,-44,-92,1184 10229,0,340,360 10230,0,340,0 10312,0,0,-174 10320,-110,-1403,308 10333,0,-1580,-187 10343,0,0,94
10346,0,0,46 10559,0,58,277 10561,0,0,21 10609,-110,-1548,336 10739,0,211,0 10914,0,0,46 10915,-44,-1242,-21 10916,-44,-1430,-41
11009,0,0,1150 11010,0,0,1150 11017,0,-1061,4 11018,0,-1247,-28 11029,0,-1041,13 11030,0,-1203,251 11039,0,0,1150
"""

def parse_offsets(*, text, count, size):
    rows = [tuple(map(int, token.split(","))) for token in text.split()]
    out = {i: Vector((x, y, z)) * 0.000001 for i, x, y, z in rows}
    assert len(rows) == len(out) == count and all(0 <= i < size for i in out)
    return out

def snapshot(*, obj):
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    try:
        world = evaluated.matrix_world.copy()
        return {"v": [world @ v.co for v in mesh.vertices],
                "p": [tuple(p.vertices) for p in mesh.polygons]}
    finally:
        evaluated.to_mesh_clear()

def coordinates(*, key, size):
    values = array("f", [0.0]) * (3 * size)
    key.data.foreach_get("co", values)
    return values

def install(*, obj, basis, name, offsets, base, transforms):
    expected = array("f", base)
    for i, world_delta in offsets.items():
        local = Vector(base[3*i:3*i+3]) + transforms["inverse"] @ world_delta
        expected[3*i:3*i+3] = array("f", local)
    key = obj.data.shape_keys.key_blocks.get(name)
    if key is None:
        key = obj.shape_key_add(name=name, from_mix=False)
        key.relative_key = basis
        key.data.foreach_set("co", expected)
    assert key.relative_key == basis and not key.vertex_group and not key.mute
    actual = coordinates(key=key, size=len(base)//3)
    assert actual == expected
    support = {i for i in range(len(base)//3) if actual[3*i:3*i+3] != base[3*i:3*i+3]}
    assert support == offsets.keys()
    error = max((transforms["world"] @ (Vector(actual[3*i:3*i+3]) - Vector(base[3*i:3*i+3])) - offsets[i]).length for i in support)
    assert error < 1.0e-6
    return key, {"support_vertices": len(support), "zero_off_support": True, "max_world_error_m": error}

def triangles(*, polygons):
    return [(p[0], p[i], p[i+1]) for p in polygons for i in range(1, len(p)-1)]

def tree(*, vertices, faces):
    return BVHTree.FromPolygons(vertices, faces, all_triangles=True)

def movement(*, start, end):
    assert start["p"] == end["p"] and len(start["v"]) == len(end["v"])
    return {i for i, (a, b) in enumerate(zip(start["v"], end["v"])) if (a-b).length_squared > 1.0e-14}

def crossings(*, start, end, faces, moved):
    if not moved:
        return {"before": 0, "after": 0, "new": 0}
    a, b = start["v"], end["v"]
    lo = [min(a[i][k] for i in moved)-0.012 for k in range(3)]
    hi = [max(a[i][k] for i in moved)+0.012 for k in range(3)]
    inside = {i for i, v in enumerate(a) if all(lo[k] <= v[k] <= hi[k] for k in range(3))}
    patch = [f for f in faces if any(i in inside for i in f)]
    sets = [set(f) for f in patch]
    affected = {j for j, f in enumerate(sets) if not f.isdisjoint(moved)}
    def pairs(*, vertices):
        bvh = tree(vertices=vertices, faces=patch)
        return {(min(i,j), max(i,j)) for i,j in bvh.overlap(bvh)
                if (i in affected or j in affected) and sets[i].isdisjoint(sets[j])}
    pre, post = pairs(vertices=a), pairs(vertices=b)
    return {"before": len(pre), "after": len(post), "new": len(post-pre)}

def front_hit(*, surface, x, z):
    return surface.ray_cast(Vector((x,-1,z)), Vector((0,1,0)), 2.0)

def visible_eye(*, skin, optics, origin, direction):
    p, _, _, depth = optics.ray_cast(origin, direction, 2.0)
    if p is None:
        return None
    _, _, _, covering = skin.ray_cast(origin, direction, 2.0)
    return p if covering is None or depth+0.00001 < covering else None

def aperture(*, skin, optics, points, outward, step=0.00045):
    across = Vector((-outward.y, outward.x, 0))
    direction = -outward
    uv = [v.dot(across) for v in points]
    u0, z0 = min(uv), min(v.z for v in points)
    cols = math.ceil((max(uv)-u0)/step)
    rows = math.ceil((max(v.z for v in points)-z0)/step)
    pixels = {"R": set(), "L": set()}
    for i in range(cols):
        origin = outward + across*(u0+(i+0.5)*step)
        for j in range(rows):
            p = visible_eye(skin=skin, optics=optics, origin=origin+Vector((0,0,z0+(j+0.5)*step)), direction=direction)
            if p is not None:
                pixels["L" if p.x > 0 else "R"].add((i,j))
    out = {}
    for side, remaining in pixels.items():
        sizes = []
        while remaining:
            stack, size = [remaining.pop()], 0
            while stack:
                i, j = stack.pop()
                size += 1
                for dx, dz in ((1,0),(-1,0),(0,1),(0,-1),(1,1),(1,-1),(-1,1),(-1,-1)):
                    q = (i+dx,j+dz)
                    if q in remaining:
                        remaining.remove(q)
                        stack.append(q)
            sizes.append(size)
        out[side] = {"areas_mm2": [round(n*(1000*step)**2, 2) for n in sorted(sizes, reverse=True)]}
    return out

def oral_profile(*, surface, samples):
    depths, misses, steps = [], 0, []
    for x, center in samples:
        hits = [front_hit(surface=surface, x=x, z=center+0.00025*j)[0] for j in range(-16,17)]
        misses += hits.count(None)
        if any(p is None for p in hits):
            continue
        ys = [p.y for p in hits]
        depths.append(max(y-(ys[0]+(ys[-1]-ys[0])*i/32) for i,y in enumerate(ys)))
        steps.extend(abs(a-b) for a,b in zip(ys,ys[1:]))
    return {"sections": len(samples), "missed_rays": misses, "deepest_recess_mm": 1000*max(depths, default=0),
            "largest_depth_step_mm": 1000*max(steps, default=0)}

body = scene.objects["SM_BaseBody"]
keys = body.data.shape_keys
assert keys is not None and keys.use_relative and body.vertex_groups.get("ANAT_Head") is not None
assert not body.show_only_shape_key and body.mode == "OBJECT"
mesh_ids = {o.name: o.as_pointer() for o in scene.objects if o.type == "MESH"}
eyes = [o for o in scene.objects if o.type == "MESH" and o.name.startswith("SM_Eye") and not o.hide_render]
size = len(body.data.vertices)
orbit = parse_offsets(text=orbital, count=509, size=size)
mouth = parse_offsets(text=oral, count=87, size=size)
assert orbit.keys().isdisjoint(mouth)
names = ("P2_C103_OrbitToCheek", "P2_C103_OralClosure")
original = {k.name: (k.value, k.mute, k.relative_key.name) for k in keys.key_blocks if k.name not in names}
active = body.active_shape_key_index
basis = keys.reference_key
base = coordinates(key=basis, size=size)
world = body.matrix_world.to_3x3()
transforms = {"world": world, "inverse": world.inverted()}
lid, lid_log = install(obj=body, basis=basis, name=names[0], offsets=orbit, base=base, transforms=transforms)
lip, lip_log = install(obj=body, basis=basis, name=names[1], offsets=mouth, base=base, transforms=transforms)
body.active_shape_key_index = active
lid.value = lip.value = 0.0
bpy.context.view_layer.update()
before = snapshot(obj=body)
eye_before = {o.name: snapshot(obj=o) for o in eyes}
lid.value = 1.0
bpy.context.view_layer.update()
with_lids = snapshot(obj=body)
lip.value = 1.0
bpy.context.view_layer.update()
after = snapshot(obj=body)
assert coordinates(key=basis, size=size) == base
assert all((keys.key_blocks[n].value, keys.key_blocks[n].mute, keys.key_blocks[n].relative_key.name) == s for n,s in original.items())
assert mesh_ids == {o.name: o.as_pointer() for o in scene.objects if o.type == "MESH"}
orb_moved = movement(start=before, end=with_lids)
oral_moved = movement(start=with_lids, end=after)
moved = movement(start=before, end=after)
assert orb_moved and oral_moved and all(before["v"][i].z > 1.515 for i in moved | orb_moved | oral_moved)
faces = triangles(polygons=before["p"])
head_faces = [f for f in faces if any(before["v"][i].z > 1.515 for i in f)]
skin0 = tree(vertices=before["v"], faces=head_faces)
skin1 = tree(vertices=after["v"], faces=head_faces)
report = {"keys": {lid.name: lid_log, lip.name: lip_log}, "source_triangles": sum(len(p.vertices)-2 for p in body.data.polygons),
          "evaluated_triangles": len(faces), "evaluated_changed_vertices": len(moved),
          "skin_crossings_orbital": crossings(start=before, end=with_lids, faces=faces, moved=orb_moved),
          "skin_crossings_combined": crossings(start=before, end=after, faces=faces, moved=moved)}
anchors = [with_lids["v"][i] for i in oral_moved if after["v"][i].z-with_lids["v"][i].z > 0.00035]
sections = []
for x in (i*0.003 for i in range(-7,8)):
    zs = sorted(p.z for p in anchors if abs(p.x-x) < 0.003)
    if zs:
        sections.append((x,zs[len(zs)//2]))
report["oral_section_depth"] = {"before": oral_profile(surface=skin0, samples=sections),
                                "after": oral_profile(surface=skin1, samples=sections)}
if eye_before:
    points, optic_faces = [], []
    for o in eyes:
        src = eye_before[o.name]
        assert not movement(start=src, end=snapshot(obj=o)), o.name
        optic_faces.extend(tuple(i+len(points) for i in f) for f in triangles(polygons=src["p"]))
        points.extend(src["v"])
    if optic_faces:
        optics = tree(vertices=points, faces=optic_faces)
        views = {"front": (0,-1,0), "right_quarter": (-1,-1,0), "left_quarter": (1,-1,0), "right_profile": (-1,0,0)}
        report["optics_unchanged"] = sorted(eye_before)
        report["diagnostic_orthographic_apertures"] = {
            name: {label: aperture(skin=s, optics=optics, points=points, outward=Vector(axis).normalized())
                   for label,s in (("before",skin0),("after",skin1))} for name,axis in views.items()}
        x = 0.033
        z0, z1 = min(v.z for v in points), max(v.z for v in points)
        hits = [z0+i*0.0001 for i in range(math.ceil((z1-z0)/0.0001)+1)
                if visible_eye(skin=skin0, optics=optics, origin=Vector((x,-1,z0+i*0.0001)), direction=Vector((0,1,0))) is not None]
        if hits:
            report["x33_section"] = {}
            offsets = {"upper_1p4": max(hits)+0.0014, "upper_6p5": max(hits)+0.0065,
                       "brow_15p5": max(hits)+0.0155, "lower_9p1": min(hits)-0.0091}
            for name,z in offsets.items():
                a, b = (front_hit(surface=s, x=x, z=z)[0] for s in (skin0,skin1))
                if a is not None and b is not None:
                    report["x33_section"][name] = {"z_m": z, "forward_mm": (a.y-b.y)*1000}
print("TARIN_P2_NATIVE", json.dumps(report, sort_keys=True))