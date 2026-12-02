from mathutils.kdtree import KDTree

loaded = load_approved_body()
body = loaded['object']
source = loaded['landmarks']['landmarks']
eyes = [bpy.data.objects[name] for name in loaded['companion_eyes']]
head_group = body.vertex_groups['ANAT_Head']
counts = (len(body.data.vertices), len(body.data.edges), len(body.data.polygons))
stack = [(m.name, m.type) for m in body.modifiers]
head_ids = [v.index for v in body.data.vertices if any(g.group == head_group.index and g.weight > .5 for g in v.groups)]

def cage():
    return [body.matrix_world @ v.co for v in body.data.vertices]

def surface():
    bpy.context.view_layer.update()
    return [Vector(p) for p in bt.evaluated_world_vertices(body)]

def clamp(value, limit):
    return max(-limit, min(limit, value))

def key(name):
    return ''.join(c for c in name.lower() if c.isalnum())

def coordinate(value):
    if isinstance(value, dict):
        if all(a in value for a in ('x', 'y', 'z')):
            return Vector((value['x'], value['y'], value['z']))
        value = next((value[a] for a in ('world', 'position', 'co', 'xyz', 'point') if a in value), None)
    return Vector(value) if isinstance(value, (Vector, list, tuple)) and len(value) == 3 else None

raw = {key(name): coordinate(value) for name, value in source.items()}
rest = cage()
p0 = surface()
floor = min(p.z for p in p0)
scale = (max(p.z for p in p0) - floor) / 1.79
targets = dict(ankle=.13, knee=.49, hip=.94, wrist=1.00, elbow=1.22, shoulder=1.47, chin=1.54)
proxies = []

def section(points, z, half_band=.022):
    return [p for p in points if abs(p.z-z) < half_band]

def anchor(part, side=''):
    word = {'L': 'left', 'R': 'right', '': ''}[side]
    aliases = [part+side, side+part, word+part, part+word] if side else [part, 'chin_tip', 'menton']
    found = next((raw[key(a)] for a in aliases if raw.get(key(a)) is not None), None)
    if found is not None:
        return found
    proxies.append(part + ('_' + side if side else ''))
    z = floor + targets[part]*scale
    band = section(p0, z, .035*scale)
    if not side:
        return min((rest[i] for i in head_ids), key=lambda p: abs(p.z-z)+abs(p.x)+.22*p.y)
    sign = 1 if side == 'L' else -1
    low, high = {'hip': (.015,.24), 'shoulder': (.13,.33), 'elbow': (.22,.52),
                 'wrist': (.27,.62), 'ankle': (.025,.32), 'knee': (.02,.30)}[part]
    points = [p for p in band if low < sign*p.x/scale < high]
    if not points:
        points = sorted((p for p in p0 if sign*p.x > 0), key=lambda p: abs(p.z-z)+abs(sign*p.x-(low+high)*scale/2))[:16]
    return Vector(((min(p.x for p in points)+max(p.x for p in points))/2,
                   (min(p.y for p in points)+max(p.y for p in points))/2, z))

tree = KDTree(len(rest))
for i, p in enumerate(rest):
    tree.insert(p, i)
tree.balance()

def bind(p):
    samples = [(i, 1/max(d, .003)**2) for _, i, d in tree.find_n(p, 12)]
    total = sum(w for i, w in samples)
    return p.copy(), [(i, w/total) for i, w in samples]

def follow(binding, points):
    point, weights = binding
    return point + sum(((points[i]-rest[i])*w for i, w in weights), Vector((0, 0, 0)))

bindings = {part+'_'+s: bind(anchor(part, s)) for part in targets if part != 'chin' for s in ('L','R')}
bindings['chin'] = bind(anchor('chin'))
socket_bindings = [(eye, bind(eye.matrix_world.translation)) for eye in eyes]

def mid_z(anchors, part):
    return (anchors[part+'_L'].z + anchors[part+'_R'].z)/2

def width(points, z, limit):
    xs = [p.x for p in section(points, z) if abs(p.x) < limit]
    return max(xs)-min(xs) if len(xs) > 1 else None

initial = {name: b[0] for name, b in bindings.items()}
span = (mid_z(initial, 'shoulder')-mid_z(initial, 'hip'))/scale
neck = (initial['chin'].z-mid_z(initial, 'shoulder'))/scale
controls = dict(head_scale=0.0, shoulder_width=.025, waist_taper=.055, hip_width=-.015,
                torso_length=clamp(.53/max(span,.35)-1,.07), limb_slenderness=-.035,
                jaw_width=.045, ear_pointedness=0.0, neck_length=clamp((.07-neck)*1.3,.055))
bmo.apply_semantic_stylization(body, controls, strict=True)
shaped = {name: follow(binding, cage_now) for cage_now in [cage()] for name, binding in bindings.items()}
leg_error = sum(w*(targets[k]-(mid_z(shaped,k)-floor)/scale) for k,w in [('hip',.72),('knee',.23),('ankle',.05)])
bmo.reproportion_character_assembly(body, target_objects=eyes, target_height_m=1.79,
                                  target_heads_tall=7.2, leg_length=clamp(leg_error/.85,.075))
points = surface()
current = cage()
anchors = {name: follow(binding, current) for name, binding in bindings.items()}
sw = width(points, mid_z(anchors,'shoulder'), .48)
hw = width(points, mid_z(anchors,'hip'), .24)
bmo.reproportion_character_assembly(body, target_objects=eyes,
                                  shoulder_width_delta_m=clamp(.43-sw,.038) if sw else 0.0,
                                  hip_width_delta_m=clamp(.30-hw,.034) if hw else 0.0)
points = surface()
current = cage()
for eye, binding in socket_bindings:
    center = follow(binding, current)
    transform = eye.matrix_world.copy()
    if (transform.translation-center).length > .004:
        transform.translation = center
        eye.matrix_world = transform

anchors = {name: follow(binding, current) for name, binding in bindings.items()}
anchors['crown'] = max(points, key=lambda p: p.z)
LANDMARKS = {name: tuple(round(c, 5) for c in p) for name, p in anchors.items()}
bm = bmesh.new()
bm.from_mesh(body.data)
nonmanifold = sum(not e.is_manifold for e in bm.edges)
quad_ratio = sum(len(f.verts) == 4 for f in bm.faces)/max(1, len(bm.faces))
bm.free()
assert counts == (len(body.data.vertices), len(body.data.edges), len(body.data.polygons))
assert stack == [(m.name, m.type) for m in body.modifiers]
bpy.context.view_layer.update()
ground = min(p.z for p in points)
print(json.dumps(dict(stage='silhouette_body', landmarks=LANDMARKS, section_proxies=proxies,
    ground_m=ground, height_m=anchors['crown'].z-ground,
    shoulder_width_m=width(points,mid_z(anchors,'shoulder'),.48),
    hip_width_m=width(points,mid_z(anchors,'hip'),.24), waist_width_m=width(points,1.07,.23),
    quad_ratio=quad_ratio, nonmanifold_edges=nonmanifold,
    socket_tracking_error_m={eye.name: (eye.matrix_world.translation-follow(b,current)).length for eye,b in socket_bindings})))