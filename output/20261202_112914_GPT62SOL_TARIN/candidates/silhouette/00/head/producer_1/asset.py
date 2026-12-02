from mathutils.bvhtree import BVHTree
from statistics import median

body = bpy.data.objects["SM_BaseBody"]
head = body.vertex_groups["ANAT_Head"]
ids = [v.index for v in body.data.vertices if any(g.group == head.index for g in v.groups)]
assert ids
topology = (len(body.data.vertices), len(body.data.edges), len(body.data.polygons))
mw = body.matrix_world.copy()
im = mw.inverted()

def smooth(x, lo, hi):
    t = max(0.0, min(1.0, (x-lo)/(hi-lo)))
    return t*t*(3.0-2.0*t)

def bell(x, center, radius):
    return math.exp(-((x-center)/radius)**2)

def sculpt(p):
    x, y, z = p
    a = abs(x)
    side = 1.0 if x >= 0 else -1.0
    w = smooth(z, 1.540, 1.592)
    front = 1.0-smooth(y, -.091, -.037)
    jaw = bell(z, 1.583, .027)*bell(a, .052, .032)*front
    chin = bell(z, 1.574, .026)*bell(a, 0, .029)*front
    ear = smooth(a, .084, .104)*bell(y, .046, .038)*bell(z, 1.661, .039)
    rim = smooth(abs(z-1.656), .010, .031)
    socket = bell(a, .036, .017)*bell(z, 1.655, .010)*front
    back = smooth(y, .016, .104)
    return Vector((
        x*(1-.107*w)+side*w*(.0048*jaw-ear*(.004+.006*rim)),
        y+w*(-.009*back-.0038*chin+.0032*socket)-.004*ear,
        z-.021*smooth(z, 1.689, 1.790)-w*(.020*chin+.003*jaw)-ear*(.003+.14*(z-1.656))
    ))

keys = body.data.shape_keys
for coords in ([k.data for k in keys.key_blocks] if keys else [body.data.vertices]):
    for i in ids:
        p = mw @ coords[i].co
        if p.z > 1.540:
            coords[i].co = im @ sculpt(p)
body.data.update()
bpy.context.view_layer.update()

ev = body.evaluated_get(bpy.context.evaluated_depsgraph_get())
mesh = ev.to_mesh()
pts = [ev.matrix_world @ v.co for v in mesh.vertices]
faces = [tuple(f.vertices) for f in mesh.polygons if any(pts[i].z > 1.525 for i in f.vertices)]
ev.to_mesh_clear()
tree = BVHTree.FromPolygons(pts, faces, all_triangles=False)
direction = Vector((0, 1, 0))

def skin(x, z):
    hit, _, _, _ = tree.ray_cast(Vector((x, -.24, z)), direction, .24)
    return hit.y if hit is not None and hit.y < -.044 else None

def fit_eye(label, x):
    name = "SM_Eye_" + label
    obj = bpy.data.objects.get(name) or bpy.data.objects["SM_BaseBody_Eye_" + label]
    obj.name = name
    z = 1.655
    left, right = skin(x-.013, z), skin(x+.013, z)
    slope = (right-left)/.026 if left is not None and right is not None else .20*math.copysign(1, x)
    slope = max(-.48, min(.48, slope))
    rx, ry, rz = .023, .021, .017
    def sag(u, v):
        return ry*(1-math.sqrt(max(0.0, 1-(u/rx)**2-(v/rz)**2)))
    seats = []
    for i in range(32):
        theta = math.tau*i/32
        u = .0145*math.cos(theta)
        v = (.0067 if i < 16 else .0055)*math.sin(theta)+.066*math.copysign(1, x)*u
        depth = skin(x+u, z+v)
        if depth is not None:
            seats.append(depth-slope*u-sag(u, v))
    apex = median(seats) if seats else -.079
    middle = skin(x, z)
    if middle is not None:
        apex = min(apex, middle-.0014)
    obj_m = obj.matrix_world.copy()
    obj_i = obj_m.inverted()
    source = [obj_m @ v.co for v in obj.data.vertices]
    mins = [min(p[j] for p in source) for j in range(3)]
    maxs = [max(p[j] for p in source) for j in range(3)]
    center = [(a+b)*.5 for a,b in zip(mins,maxs)]
    span = [(b-a)*.5 for a,b in zip(mins,maxs)]
    assert min(span) > 0
    blocks = obj.data.shape_keys
    for coords in ([k.data for k in blocks.key_blocks] if blocks else [obj.data.vertices]):
        for v in coords:
            p = obj_m @ v.co
            u, d, h = [(p[j]-center[j])/span[j] for j in range(3)]
            v.co = obj_i @ Vector((x+rx*u, apex+ry*(1+d)+slope*rx*u, z+rz*h))
    obj.data.update()
    if col_export.objects.get(obj.name) is None:
        col_export.objects.link(obj)
    return (x, apex+ry, z), (x, apex, z)

LANDMARKS = {
    "shoulder_L": (.1873,.0538,1.4431), "shoulder_R": (-.1873,.0538,1.4431),
    "elbow_L": (.2926,.074,1.211), "elbow_R": (-.2926,.074,1.211),
    "wrist_L": (.388,.0373,.9547), "wrist_R": (-.388,.0373,.9547),
    "hip_L": (.07434,.01697,.94), "hip_R": (-.07434,.01697,.94),
    "knee_L": (.0908,.0377,.4831), "knee_R": (-.0908,.0377,.4831),
    "ankle_L": (.1051,.0402,.0976), "ankle_R": (-.1051,.0402,.0976),
    "hair_crown_target": (-.020,.024,1.790)
}
for label, x in (("L", .0325), ("R", -.0325)):
    LANDMARKS["eye_"+label], LANDMARKS["eye_apex_"+label] = fit_eye(label, x)
bpy.context.view_layer.update()
hp = list(bt.evaluated_world_vertices(obj=body, group_index=head.index))
assert hp and all(math.isfinite(value) for p in hp for value in p)
assert topology == (len(body.data.vertices), len(body.data.edges), len(body.data.polygons))
LANDMARKS["crown"] = tuple(max(hp, key=lambda p: p[2]))
chin_pts = [p for p in hp if abs(p[0]) < .027 and p[1] < -.065 and p[2] < 1.583]
LANDMARKS["chin"] = tuple(min(chin_pts or hp, key=lambda p: p[2]+.35*p[1]))
for label, sign in (("L", 1), ("R", -1)):
    region = [p for p in hp if sign*p[0] > .078 and 1.625 < p[2] < 1.694 and -.006 < p[1] < .094]
    if region:
        LANDMARKS["ear_"+label] = tuple(max(region, key=lambda p: sign*p[0]))
body["HeadSilhouetteReport"] = json.dumps({
    "world_min_m": [min(p[j] for p in hp) for j in range(3)],
    "world_max_m": [max(p[j] for p in hp) for j in range(3)],
    "eye_axis_spacing_m": .065, "opening_width_target_m": .029,
    "body_topology_preserved": True, "source_body": body.name
})