from mathutils.bvhtree import BVHTree

rows = """
8873,0,-5,0 8874,0,-2,0 8875,0,-113,0 8876,0,-53,0 8877,0,64,0 8878,0,-223,0 8879,0,-130,0 8880,0,-51,0 8881,0,-40,0 8882,0,-402,0
8883,0,-239,0 8884,0,-185,0 8885,0,-2,0 8886,0,-78,0 8887,0,-372,0 8888,0,-318,0 8890,0,280,0 8894,0,-3,0 8895,0,-226,0 8896,0,-107,0
8898,0,-110,0 8899,0,-312,0 8902,0,-177,0 8903,0,352,0 8904,0,-51,0 8905,0,-812,0 8906,0,-1829,0 8907,0,-1850,0 8908,0,-1756,0 8909,0,-654,0
8910,0,-52,0 8912,0,-89,0 8913,0,-144,0 8914,0,-159,0 8915,0,189,0 8916,0,-34,0 8917,0,-100,0 8918,0,-43,0 8938,0,-109,0 8949,0,-1,0
8950,0,-367,0 8968,0,-98,0 8969,0,-42,0 8976,0,-318,0 8979,0,154,0 9009,0,-761,0 9012,0,901,0 9013,0,-151,0 9032,0,456,0 9033,0,1717,0
9034,0,433,0 9059,0,426,0 9060,0,-173,0 9066,0,-678,0 9067,0,-911,0 9080,0,290,0 9096,0,76,0 9097,0,1608,0 9098,0,1250,0 9123,0,-210,0
9159,0,-1190,0 9160,0,1346,0 9161,0,10,0 9171,0,76,0 9172,0,-213,0 9173,0,363,0 9179,0,-280,0 9180,0,879,0 9181,0,41,0 9186,0,-613,0
9187,0,-305,0 9188,0,606,0 9189,0,-352,0 9190,0,-248,0 9191,0,-542,0 9196,0,353,0 9197,0,1265,0 9198,0,2969,0 9327,0,473,0 9332,0,1154,0
9333,0,361,0 9343,0,3000,0 9344,0,1686,0 9345,0,711,0 9398,0,505,0 9399,0,1700,0 9400,0,597,0 9401,0,-1265,0 9402,0,-1214,0 9403,0,-1764,0
9404,0,-1717,0 9408,0,-472,0 9409,0,-433,0 9410,0,171,0 9411,0,-317,0 9419,0,802,0 9420,0,2380,0 9421,0,2608,0 9422,0,2462,0 9423,0,1242,0
9424,0,883,0 9425,0,148,0 9426,0,-250,0 9464,0,-482,0 9465,0,164,0 9470,0,-1840,0 9471,0,-144,0 9472,0,-103,0 9473,0,-351,0 9474,0,-380,0
9475,0,-187,0 9476,0,-8,0 9477,0,-100,0 9478,0,-2,0 9569,0,209,0 9570,0,276,0 9571,0,345,0 9572,0,-511,0 9573,0,-215,0 9577,0,-325,0
9580,0,357,0 9581,0,917,0 9582,0,1266,0 9583,0,664,0 9584,0,1039,0 9585,0,319,0 9587,0,190,0 9588,0,-137,0 9721,0,-211,0 9726,0,-202,0
9727,0,-38,0 9728,0,-120,0 9732,0,22,0 9744,0,-293,0 9745,0,16,0 9898,0,-31,0 9902,0,-117,0 9903,0,-2,0 9905,0,-171,0 9906,0,301,0
9915,0,-8,0 9919,0,-78,0 9940,0,-16,0 9941,0,-122,0 9942,0,-120,0 9946,0,-117,0 9949,0,-120,0 9950,0,-4,0 9951,0,-81,0 9952,0,-58,0
9953,0,-36,0 9954,0,-1,0 9961,0,-107,0 9963,0,-106,0 9964,0,-129,0 10233,0,-149,0 10234,0,-14,0 10235,0,52,0 10236,0,-246,0 10237,0,-130,0
10238,0,-58,0 10239,0,-33,0 10240,0,-359,0 10241,0,-240,0 10242,0,-186,0 10243,0,-3,0 10244,0,-107,0 10245,0,-321,0 10246,0,-342,0 10248,0,278,0
10249,0,-10,0 10253,0,-223,0 10254,0,-107,0 10256,0,-10,0 10257,0,-240,0 10260,0,-85,0 10261,0,336,0 10262,0,-86,0 10263,0,-914,0 10264,0,-1850,0
10265,0,-1850,0 10266,0,-1746,0 10267,0,-645,0 10268,0,-62,0 10270,0,-50,0 10271,0,-132,0 10272,0,-134,0 10273,0,196,0 10274,0,-30,0 10275,0,-101,0
10276,0,-8,0 10296,0,-112,0 10307,0,-5,0 10308,0,-388,0 10326,0,-89,0 10327,0,-42,0 10334,0,71,0 10337,0,148,0 10351,0,-71,0 10367,0,-751,0
10370,0,901,0 10371,0,-144,0 10390,0,442,0 10391,0,1717,0 10392,0,433,0 10417,0,420,0 10418,0,-167,0 10423,0,-342,0 10424,0,-672,0 10425,0,-910,0
10438,0,287,0 10454,0,76,0 10455,0,1598,0 10456,0,1249,0 10481,0,-17,0 10517,0,-1190,0 10518,0,1348,0 10519,0,10,0 10529,0,147,0 10530,0,-200,0
10531,0,382,0 10537,0,-599,0 10538,0,871,0 10539,0,39,0 10544,0,-637,0 10545,0,-317,0 10546,0,684,0 10547,0,-616,0 10548,0,-204,0 10549,0,-513,0
10554,0,345,0 10555,0,1256,0 10556,0,2969,0 10685,0,436,0 10690,0,1142,0 10691,0,354,0 10701,0,3000,0 10702,0,1675,0 10703,0,702,0 10756,0,496,0
10757,0,1700,0 10758,0,560,0 10759,0,-1257,0 10760,0,-1278,0 10761,0,-1758,0 10762,0,-1724,0 10766,0,-472,0 10767,0,-437,0 10768,0,180,0 10769,0,-313,0
10777,0,800,0 10778,0,2374,0 10779,0,2600,0 10780,0,2455,0 10781,0,1231,0 10782,0,915,0 10783,0,243,0 10784,0,-247,0 10822,0,-688,0 10823,0,138,0
10828,0,-1840,0 10829,0,-125,0 10830,0,-103,0 10831,0,-344,0 10832,0,-379,0 10833,0,-203,0 10835,0,-89,0 10927,0,204,0 10928,0,388,0 10929,0,254,0
10930,0,-511,0 10931,0,-329,0 10932,0,-10,0 10935,0,-419,0 10938,0,362,0 10939,0,911,0 10940,0,1258,0 10941,0,657,0 10942,0,1190,0 10943,0,352,0
10945,0,29,0 10946,0,-153,0 11079,0,-222,0 11084,0,-163,0 11085,0,-40,0 11086,0,-119,0 11087,0,6,0 11090,0,18,0 11102,0,-400,0 11103,0,-144,0
11254,0,-29,0 11258,0,-96,0 11259,0,-3,0 11261,0,-189,0 11262,0,95,0 11271,0,-8,0 11275,0,-82,0 11296,0,-2,0 11297,0,-114,0 11298,0,-102,0
11302,0,-102,0 11359,0,-928,0 11360,0,-1190,0 11361,0,1151,0 11362,0,3000,0 11363,0,2999,0 11364,0,1561,0 11365,0,60,0 11398,0,-78,0 11399,0,-79,0
11400,0,-85,0 11401,0,-56,0 11402,0,-36,0 11403,0,-2,0 11410,0,-93,0 11412,0,-89,0 11413,0,-141,0 11417,0,-2,0
"""

def snapshot(*, obj):
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    try:
        world = evaluated.matrix_world.copy()
        mesh.calc_loop_triangles()
        return {
            "positions": [world @ v.co for v in mesh.vertices],
            "faces": [tuple(p.vertices) for p in mesh.polygons],
            "triangles": [tuple(t.vertices) for t in mesh.loop_triangles],
        }
    finally:
        evaluated.to_mesh_clear()

def tree(*, sample):
    return BVHTree.FromPolygons(sample["positions"], sample["triangles"], all_triangles=True)

def area2(*, points, indices):
    a, b, c = (points[i] for i in indices)
    return (b - a).cross(c - a).length

def profile(*, skin, x, heights_mm):
    ray = Vector((0.0, 1.0, 0.0))
    section = []
    for z in heights_mm:
        point, _, _, _ = skin.ray_cast(Vector((x, -0.5, z * 0.001)), ray, 1.0)
        section.append(round(point.y * 1000.0, 4) if point is not None else None)
    return section

def eyes_by_side(*, objects):
    samples = [snapshot(obj=obj) for obj in objects]
    eyes = {}
    for label, sign in (("R", -1), ("L", 1)):
        vertices, triangles = [], []
        for sample in samples:
            points = sample["positions"]
            index_map = {}
            for tri in sample["triangles"]:
                if sign * sum(points[i].x for i in tri) <= 0.0:
                    continue
                for i in tri:
                    if i not in index_map:
                        index_map[i] = len(vertices)
                        vertices.append(points[i])
                triangles.append(tuple(index_map[i] for i in tri))
        if triangles:
            eyes[label] = {"positions": vertices, "triangles": triangles}
    return eyes

def aperture_probe(*, skin_before, skin_after, sample, yaw_deg):
    yaw = math.radians(yaw_deg)
    ray = Vector((math.sin(yaw), math.cos(yaw), 0.0))
    right = Vector((ray.y, -ray.x, 0.0))
    step = 0.0005
    globe = tree(sample=sample)
    us = [p.dot(right) / step for p in sample["positions"]]
    zs = [p.z / step for p in sample["positions"]]
    masks = [{}, {}]
    optical_pixels = 0
    neighbors = ((1, 0), (-1, 0), (0, 1), (0, -1))
    for i in range(math.floor(min(us)), math.ceil(max(us)) + 1):
        for j in range(math.floor(min(zs)), math.ceil(max(zs)) + 1):
            start = right * ((i + 0.5) * step) - ray * 0.5
            start.z = (j + 0.5) * step
            hit, _, _, depth = globe.ray_cast(start, ray, 1.0)
            if hit is None:
                continue
            optical_pixels += 1
            for skin, mask in zip((skin_before, skin_after), masks):
                _, _, _, skin_depth = skin.ray_cast(start, ray, 1.0)
                if skin_depth is None or depth < skin_depth:
                    mask[(i, j)] = hit
    result = {"unoccluded_globe_mm2": optical_pixels * 0.25}
    for label, skin, mask in zip(("before", "after"), (skin_before, skin_after), masks):
        gaps = []
        for (i, j), hit in mask.items():
            if any((i + di, j + dj) not in mask for di, dj in neighbors):
                _, _, _, gap = skin.find_nearest(hit)
                if gap is not None:
                    gaps.append(gap * 1000.0)
        pending = set(mask)
        sizes = []
        while pending:
            stack = [pending.pop()]
            size = 0
            while stack:
                i, j = stack.pop()
                size += 1
                for di, dj in neighbors:
                    adjacent = (i + di, j + dj)
                    if adjacent in pending:
                        pending.remove(adjacent)
                        stack.append(adjacent)
            sizes.append(size)
        gaps.sort()
        result[label] = {
            "visible_mm2": len(mask) * 0.25,
            "largest_connected_mm2": max(sizes, default=0) * 0.25,
            "secondary_pixels": len(mask) - max(sizes, default=0),
            "edge_to_skin_p95_mm": round(gaps[int(0.95 * (len(gaps) - 1))], 4) if gaps else None,
        }
    return result

controls = {}
for row in rows.split():
    index, x_um, y_um, z_um = map(int, row.split(","))
    assert index not in controls
    controls[index] = Vector((x_um, y_um, z_um)) * 1.0e-6
assert len(controls) == 318

body = scene.objects.get("SM_BaseBody")
assert body is not None and body.type == "MESH", "Continuous checkpoint body not found"
keys = body.data.shape_keys
assert keys is not None and keys.use_relative, "Expected native relative shape keys"
basis = keys.reference_key
assert len(basis.data) == len(body.data.vertices) and max(controls) < len(basis.data)
name = "Face_C108_ContinuousPalpebralRoll"
prior = {k.name: (k.value, k.mute, k.relative_key.name if k.relative_key else None)
         for k in keys.key_blocks if k.name != name}
inventory = sorted(o.name for o in scene.objects if o.type == "MESH")
bpy.context.view_layer.update()
before = snapshot(obj=body)
to_local = body.matrix_world.to_3x3().inverted()
local_delta = {i: to_local @ d for i, d in controls.items()}

key = keys.key_blocks.get(name)
existing = key is not None
if not existing:
    key = body.shape_key_add(name=name, from_mix=False)
    key.relative_key = basis
assert key.relative_key == basis and not key.mute and not key.vertex_group
for i, point in enumerate(key.data):
    coord = key.relative_key.data[i].co.copy()
    if i in local_delta:
        coord = coord + local_delta[i]
    if existing:
        assert (point.co - coord).length < 2.0e-7, "Existing checkpoint layer differs"
    else:
        point.co = coord
key.value = 1.0
body.data.update()
bpy.context.view_layer.update()
after = snapshot(obj=body)

assert prior == {k.name: (k.value, k.mute, k.relative_key.name if k.relative_key else None)
                 for k in keys.key_blocks if k.name != name}
assert inventory == sorted(o.name for o in scene.objects if o.type == "MESH")
assert before["faces"] == after["faces"]
p0, p1 = before["positions"], after["positions"]
movement = [(b - a).length for a, b in zip(p0, p1)]
moved = {i for i, dist in enumerate(movement) if dist > 2.0e-7}
ratios = []
for tri in before["triangles"]:
    if moved.intersection(tri):
        initial = area2(points=p0, indices=tri)
        if initial > 1.0e-12:
            ratios.append(area2(points=p1, indices=tri) / initial)
assert existing or moved, "The new layer did not evaluate on the continuous skin"

skin_before, skin_after = tree(sample=before), tree(sample=after)
eye_objects = [o for o in scene.objects if o.type == "MESH" and (
    o.name.lower().startswith("sm_eye") or
    any(token in o.name.lower() for token in ("eyeball", "sclera", "globe", "sm_iris"))
)]
eye_samples = eyes_by_side(objects=eye_objects)
diagnostics = {
    "layer": key.name,
    "controls": len(controls),
    "strength": key.value,
    "already_present": existing,
    "max_evaluated_displacement_mm": round(max(movement, default=0.0) * 1000.0, 5),
    "max_displacement_below_face_mm": round(max(
        (d for p, d in zip(p0, movement) if p.z < 1.54), default=0.0
    ) * 1000.0, 5),
    "minimum_moved_triangle_area_ratio": round(min(ratios), 6) if ratios else None,
    "mouth_region_max_displacement_mm": round(max(
        (d for p, d in zip(p0, movement) if abs(p.x) < 0.031 and 1.567 <= p.z <= 1.599),
        default=0.0
    ) * 1000.0, 5),
    "sections": {},
    "eye_objects": [o.name for o in eye_objects],
    "skin_only_aperture_probe": {},
}
if len(p0) == len(basis.data):
    diagnostics["max_displacement_off_control_indices_mm"] = round(
        max((d for i, d in enumerate(movement) if i not in controls), default=0.0) * 1000.0, 5
    )
for label, x in (("midline", 0.0), ("right_orbit", -0.032), ("left_orbit", 0.032)):
    heights = list(range(1550, 1701, 2))
    diagnostics["sections"][label] = {
        "x_m": x, "z_mm": heights,
        "before_y_mm": profile(skin=skin_before, x=x, heights_mm=heights),
        "after_y_mm": profile(skin=skin_after, x=x, heights_mm=heights),
    }
for side, sample in eye_samples.items():
    diagnostics["skin_only_aperture_probe"][side] = {
        label: aperture_probe(skin_before=skin_before, skin_after=skin_after, sample=sample, yaw_deg=yaw)
        for label, yaw in (("front", 0), ("right_three_quarter", 35), ("left_three_quarter", -35),
                           ("right_profile", 90), ("left_profile", -90))
    }
print(json.dumps(diagnostics, sort_keys=True))