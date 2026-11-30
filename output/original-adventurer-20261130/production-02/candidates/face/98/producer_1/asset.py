from mathutils.bvhtree import BVHTree

field_um = """
8901,2500,675,0 8939,-2330,-2654,0 8940,-5,0,0 8945,181,49,0 8963,-2738,-3119,0 8965,51,14,0 8983,0,-828,0 8987,1075,290,0 8989,36,10,0
8991,-2710,-3087,0 9044,-303,-238,0 9048,-1000,-1139,0 9049,-1570,-1400,0 9051,15,4,0 9057,699,189,0 9083,63,17,0 9085,75,20,0 9087,-59,-67,0
9109,0,-26,0 9130,-26,-7,0 9131,-1096,-863,0 9138,459,124,0 9146,-53,0,0 9147,-250,0,0 9148,-1925,-1072,0 9149,-952,-296,0 9150,-23,-2,0
9151,-291,-66,0 9152,-8,0,0 9178,18,5,0 9208,-2188,-1547,0 9209,-790,-265,0 9210,-13,-1,0 9211,-2800,-3099,0 9212,-2319,-1558,0 9213,-1119,-356,0
9214,-40,-3,0 9215,-307,-114,0 9216,-4,0,0 9220,1116,301,0 9221,658,178,0 9222,2221,600,0 9224,1703,460,0 9225,2478,669,0 9226,2193,592,0
9228,1436,388,0 9229,1551,419,0 9231,-2222,0,0 9232,873,209,384 9233,13,3,6 9237,2008,482,883 9238,-589,0,0 9239,-876,0,0 9240,-2300,0,0
9241,2568,616,1130 9242,1423,342,626 9243,322,77,142 9252,2500,675,0 9300,-197,19,35 9301,1076,258,473 9302,16,4,7 9303,135,32,59 9307,351,84,154
9308,1635,392,719 9309,2183,524,960 9310,1966,472,865 9311,-1332,0,0 9312,94,25,0 9313,666,180,0 9314,924,249,0 9346,440,119,0 9347,260,70,0
9348,287,78,0 9349,872,236,0 9350,2194,592,0 9351,1850,500,0 9352,1309,354,0 9353,386,104,0 9354,-42,0,0 9355,-91,0,0 9358,1069,289,0
9359,786,212,0 9361,2474,668,0 9362,2124,573,0 9363,1422,384,0 9364,74,20,0 9365,2500,675,0 9366,2404,649,0 9368,69,19,0 9369,1304,352,0
9370,1987,536,0 9441,-2,-2,0 9443,10,3,0 9444,643,174,0 9445,580,157,0 9446,445,120,0 9447,211,57,0 9449,-379,-432,0 9450,-2364,-2693,0
9451,-2800,-3190,0 9452,-2800,-3190,0 9453,-2486,-1831,0 9454,-1029,-290,0 9455,-42,-2,0 9456,0,-144,0 9567,174,47,0 9568,1279,345,0 9575,2500,675,0
9576,2500,675,0 9590,2500,675,0 9591,-818,0,0 9592,-755,0,0 9596,334,80,147 9661,1649,445,0 9662,2332,630,0 9679,2016,544,0 9680,1166,315,0
9687,1754,474,0 9688,2137,577,0 9689,285,77,0 9691,601,162,0 9692,427,115,0 9693,7,2,0 9694,40,11,0 9695,1259,340,0 9696,1430,386,0
9730,-2300,0,0 9731,-2300,0,0 9736,176,42,78 9737,84,20,37 9739,119,32,0 9742,2575,618,1133 9743,2478,595,1090 9746,1308,314,576 9747,1137,273,500
9752,1831,494,0 9753,1566,423,0 9754,1940,524,0 9755,2376,642,0 9760,205,55,0 9761,648,175,0 9762,915,247,0 9763,1523,411,0 9896,153,41,0
9897,548,148,0 9904,344,93,0 9907,14,4,0 9948,0,-662,0 10259,-2500,675,0 10297,2326,-2650,0 10298,3,0,0 10303,-186,50,0 10321,2744,-3126,0
10323,-52,14,0 10341,0,-820,0 10345,-1088,294,0 10347,-38,10,0 10349,2708,-3085,0 10402,300,-238,0 10406,999,-1138,0 10407,1570,-1414,0 10409,-16,4,0
10415,-708,191,0 10441,-64,17,0 10443,-21,6,0 10445,61,-69,0 10467,0,-25,0 10488,27,-8,0 10489,1109,-887,0 10496,-459,124,0 10504,36,0,0
10505,253,0,0 10506,1943,-1097,0 10507,970,-308,0 10508,27,-2,0 10509,298,-70,0 10510,8,0,0 10536,-18,5,0 10566,2201,-1573,0 10567,806,-272,0
10568,16,-1,0 10569,2800,-3109,0 10570,2339,-1580,0 10571,1139,-372,0 10572,45,-4,0 10573,316,-120,0 10574,5,0,0 10578,-1119,302,0 10579,-640,173,0
10580,-2226,601,0 10582,-1716,463,0 10583,-2481,670,0 10584,-2203,595,0 10586,-1435,387,0 10587,-57,15,0 10589,2222,0,0 10590,-859,206,378 10591,-11,3,5
10595,-1915,461,846 10596,598,0,0 10597,2145,0,0 10598,2300,0,0 10599,-2574,618,1133 10600,-1423,342,626 10601,-315,76,138 10610,-2500,675,0 10658,-504,121,222
10659,-917,220,403 10660,-15,4,7 10665,-344,83,151 10666,-424,102,187 10667,-2188,525,962 10668,-1967,472,865 10669,1335,0,0 10670,-35,9,0 10671,-671,181,0
10672,-931,251,0 10704,-446,120,0 10705,-266,72,0 10706,-290,78,0 10707,-877,237,0 10708,-2205,595,0 10709,-1858,502,0 10710,-1291,349,0 10711,-101,27,0
10712,570,0,0 10713,87,0,0 10716,-1080,292,0 10717,-797,215,0 10719,-2477,669,0 10720,-2134,576,0 10721,-1433,387,0 10722,-77,21,0 10723,-2500,675,0
10724,-2409,650,0 10726,-72,19,0 10727,-1316,356,0 10728,-2001,540,0 10799,1,-2,0 10801,-12,3,0 10802,-653,176,0 10803,-592,160,0 10804,-455,123,0
10805,-214,58,0 10807,384,-438,0 10808,2368,-2698,0 10809,2800,-3190,0 10810,2800,-3190,0 10811,2499,-1833,0 10812,1049,-299,0 10813,46,-3,0 10814,0,-142,0
10925,-181,49,0 10926,-1289,348,0 10933,-2500,675,0 10934,-2500,675,0 10948,-2500,675,0 10949,442,0,0 10950,763,0,0 10954,-29,7,13 11019,-1654,447,0
11020,-2337,631,0 11037,-2019,545,0 11038,-1169,316,0 11045,-1765,476,0 11046,-2150,580,0 11047,-286,77,0 11049,-613,166,0 11050,-439,119,0 11051,-8,2,0
11052,-42,11,0 11053,-1273,344,0 11054,-1444,390,0 11088,2300,0,0 11089,2300,0,0 11094,-170,41,75 11095,-78,19,34 11097,-119,32,0 11100,-2581,619,1136
11101,-2258,547,1002 11104,-1306,313,575 11105,-1128,271,496 11110,-1826,493,0 11111,-1853,500,0 11112,-1942,524,0 11113,-2377,642,0 11118,-206,56,0 11119,-650,175,0
11120,-917,248,0 11121,-1526,412,0 11252,-154,42,0 11253,-552,149,0 11260,-348,94,0 11263,-14,4,0 11304,0,-656,0 11357,0,-518,0 11358,0,-1150,0
11397,0,-681,0
"""

def inventory(*, target_scene):
    return {ob.name: ob.as_pointer() for ob in target_scene.objects}

def faces_of(*, mesh):
    return tuple(tuple(poly.vertices) for poly in mesh.polygons)

def evaluated_snapshot(*, obj):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    evaluated = obj.evaluated_get(depsgraph)
    matrix = evaluated.matrix_world.copy()
    mesh = evaluated.to_mesh()
    try:
        return {"points": [matrix @ vert.co for vert in mesh.vertices], "faces": faces_of(mesh=mesh)}
    finally:
        evaluated.to_mesh_clear()

def key_settings(*, blocks):
    return tuple((item.name, item.value, item.relative_key.name, item.mute, item.vertex_group,
                  item.slider_min, item.slider_max, item.interpolation) for item in blocks)

def area_vector(*, points, face):
    origin = points[face[0]]
    area = Vector((0.0, 0.0, 0.0))
    for j in range(1, len(face) - 1):
        area += (points[face[j]] - origin).cross(points[face[j + 1]] - origin)
    return area * 0.5

def nonadjacent_overlaps(*, tree, face_sets, changed):
    pairs = set()
    for a, b in tree.overlap(tree):
        if a != b and (a in changed or b in changed) and face_sets[a].isdisjoint(face_sets[b]):
            pairs.add((min(a, b), max(a, b)))
    return pairs

def ray_mm(*, tree, origin, direction, axis):
    point, _, _, _ = tree.ray_cast(Vector(origin), Vector(direction), 0.35)
    return None if point is None else round(point[axis] * 1000.0, 4)

body = scene.objects.get("SM_BaseBody")
key_name = "P2_C108_MandiblePlanes_DorsalBridge"
assert body is not None and body.type == "MESH" and body.mode == "OBJECT"
assert body.vertex_groups.get("ANAT_Head") is not None
mesh = body.data
keys = mesh.shape_keys
assert keys is not None and keys.use_relative and not body.show_only_shape_key
assert keys.key_blocks.get(key_name) is None
basis = keys.key_blocks[0]
basis_coords = tuple(tuple(point.co) for point in basis.data)
source_coords = tuple(tuple(vert.co) for vert in mesh.vertices)
source_faces = faces_of(mesh=mesh)
prior_settings = key_settings(blocks=keys.key_blocks)
prior_objects = inventory(target_scene=scene)
prior_materials = tuple(mesh.materials)
prior_uvs = tuple(layer.name for layer in mesh.uv_layers)

world_offsets = {}
for row in field_um.split():
    index, x_um, y_um, z_um = map(int, row.split(","))
    assert 0 <= index < len(basis_coords) and index not in world_offsets
    assert x_um or y_um or z_um
    world_offsets[index] = Vector((x_um * 1e-6, y_um * 1e-6, z_um * 1e-6))
assert len(world_offsets) == 298

bpy.context.view_layer.update()
base_mesh = evaluated_snapshot(obj=body)
matrix3 = body.matrix_world.to_3x3()
inverse3 = matrix3.inverted()
local_offsets = {i: inverse3 @ offset for i, offset in world_offsets.items()}

key = body.shape_key_add(name=key_name, from_mix=False)
assert key.name == key_name
key.relative_key = basis
zero = Vector((0.0, 0.0, 0.0))
for i, point in enumerate(key.data):
    point.co = key.relative_key.data[i].co + local_offsets.get(i, zero)
key.value = 1.0
body.active_shape_key_index = keys.key_blocks.find(key_name)
bpy.context.view_layer.update()

edited_key_indices = {i for i, point in enumerate(key.data) if tuple(point.co) != basis_coords[i]}
assert edited_key_indices == world_offsets.keys()
storage_error = max(
    (matrix3 @ (key.data[i].co - basis.data[i].co) - offset).length
    for i, offset in world_offsets.items()
)
assert storage_error < 5e-7
assert tuple(tuple(point.co) for point in basis.data) == basis_coords
assert tuple(tuple(vert.co) for vert in mesh.vertices) == source_coords
assert faces_of(mesh=mesh) == source_faces
assert key_settings(blocks=keys.key_blocks)[:-1] == prior_settings
assert inventory(target_scene=scene) == prior_objects
assert tuple(mesh.materials) == prior_materials and tuple(layer.name for layer in mesh.uv_layers) == prior_uvs

result = evaluated_snapshot(obj=body)
before, after = base_mesh["points"], result["points"]
faces = base_mesh["faces"]
assert result["faces"] == faces and len(before) == len(after)
deltas = [b - a for a, b in zip(before, after)]
moved = {i for i, delta in enumerate(deltas) if delta.length > 5e-7}
assert moved, "The active key has no evaluated effect"
same_indexing = len(before) == len(basis_coords) and faces == source_faces
outside_face_m = max((deltas[i].length for i, p in enumerate(before)
                      if not (1.515 <= p.z <= 1.680 and abs(p.x) <= 0.082)), default=0.0)
assert outside_face_m < 2e-6, "Evaluated geometry changed beyond face and upper neck"
outside_field_m = None
field_fit_error_m = None
if same_indexing:
    outside_field_m = max((d.length for i, d in enumerate(deltas) if i not in world_offsets), default=0.0)
    field_fit_error_m = max((deltas[i] - offset).length for i, offset in world_offsets.items())

changed_faces = {j for j, face in enumerate(faces) if any(i in moved for i in face)}
area_ratios, normal_dots = [], []
for j in sorted(changed_faces):
    start_area = area_vector(points=before, face=faces[j])
    end_area = area_vector(points=after, face=faces[j])
    if start_area.length > 1e-12:
        area_ratios.append(end_area.length / start_area.length)
        normal_dots.append(start_area.normalized().dot(end_area.normalized()) if end_area.length > 1e-12 else -1.0)
assert area_ratios and min(area_ratios) > 0.0 and min(normal_dots) > 0.0

base_tree = BVHTree.FromPolygons(before, faces, epsilon=0.0)
result_tree = BVHTree.FromPolygons(after, faces, epsilon=0.0)
face_sets = [set(face) for face in faces]
new_pairs = nonadjacent_overlaps(tree=result_tree, face_sets=face_sets, changed=changed_faces)
new_pairs -= nonadjacent_overlaps(tree=base_tree, face_sets=face_sets, changed=changed_faces)
samples = {
    "below_jaw_x": {"origin": (0.20, -0.024, 1.555), "direction": (-1, 0, 0), "axis": 0},
    "jaw_turn_x": {"origin": (0.20, -0.024, 1.561), "direction": (-1, 0, 0), "axis": 0},
    "lower_cheek_x": {"origin": (0.20, -0.024, 1.586), "direction": (-1, 0, 0), "axis": 0},
    "sagittal_bridge_y": {"origin": (0.0, -0.23, 1.647), "direction": (0, 1, 0), "axis": 1},
}
measurements = {
    label: {"before": ray_mm(tree=base_tree, **sample), "after": ray_mm(tree=result_tree, **sample)}
    for label, sample in samples.items()
}
print(json.dumps({
    "stage": "Phase 2 — Facial structure",
    "object": body.name,
    "active_key": key.name,
    "nonzero_key_points": len(edited_key_indices),
    "source_basis_unchanged": True,
    "prior_keys_unchanged": True,
    "named_objects_unchanged": True,
    "BASE_MESH": {
        "evaluated_points_changed": len(moved),
        "evaluated_topology_unchanged": True,
        "max_storage_error_m": storage_error,
        "max_outside_face_m": outside_face_m,
        "max_outside_field_m": outside_field_m,
        "max_field_fit_error_m": field_fit_error_m,
        "minimum_area_ratio": min(area_ratios),
        "minimum_normal_dot": min(normal_dots),
        "new_nonadjacent_overlap_count": len(new_pairs),
        "ray_measurements_mm": measurements,
    },
    "visual_review": "Pending independent review. The near inner-eye notch is visible in the supplied three-quarter close-up and was not edited. Eyes, ears, hair, optics and oral closure were not targeted.",
}, sort_keys=True))