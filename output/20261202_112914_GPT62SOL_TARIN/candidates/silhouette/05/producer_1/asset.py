from mathutils.bvhtree import BVHTree

body = scene.objects["SM_BaseBody"]
cap = scene.objects["SM_Hair_Taper"]
dg = bpy.context.evaluated_depsgraph_get()
host = body.evaluated_get(dg)
mesh = host.to_mesh()
skin = BVHTree.FromPolygons([host.matrix_world @ v.co for v in mesh.vertices],
                            [tuple(p.vertices) for p in mesh.polygons])
host.to_mesh_clear()

def smooth(*, a, b, value):
    t = max(0.0, min(1.0, (value - a) / (b - a)))
    return t * t * (3.0 - 2.0 * t)

def roof(*, x, y):
    hit, _, _, _ = skin.ray_cast(Vector((x, y, 1.90)), Vector((0, 0, -1)), .215)
    return hit.z if hit is not None else None

anchor = Vector((.003, .017, 1.677))
world = cap.matrix_world.copy()
local = world.inverted()
for v in cap.data.vertices:
    p = world @ v.co
    rear = smooth(a=.040, b=.074, value=p.y) * smooth(a=1.705, b=1.731, value=p.z)
    crown = smooth(a=1.736, b=1.767, value=p.z) * smooth(a=-.060, b=-.027, value=p.y)
    weight = max(rear, crown)
    if weight > 0:
        axis = (p - anchor).normalized()
        hit, normal, _, _ = skin.ray_cast(anchor + .20 * axis, -axis, .20)
        if hit is not None and normal.dot(axis) > .45:
            allowance = (.0034 + .0007 * rear) / normal.dot(axis)
            delta = (hit + allowance * axis - p).dot(axis)
            if delta < 0 or delta < .007:
                v.co = local @ (p + weight * delta * axis)
cap.data.update()

rolls = {
    "Forelock": [
        dict(x=.066, y=-.018, z=1.729, front=.008, back=.011, drop=.006),
        dict(x=.050, y=-.025, z=1.752, front=.024, back=.028, drop=.019),
        dict(x=.025, y=-.034, z=1.776, front=.036, back=.036, drop=.023),
        dict(x=-.004, y=-.043, z=1.792, front=.042, back=.043, drop=.026),
        dict(x=-.027, y=-.046, z=1.802, front=.042, back=.048, drop=.027),
        dict(x=-.044, y=-.040, z=1.798, front=.043, back=.048, drop=.026),
        dict(x=-.060, y=-.027, z=1.777, front=.035, back=.041, drop=.022),
        dict(x=-.071, y=-.008, z=1.751, front=.024, back=.025, drop=.015),
        dict(x=-.073, y=.008, z=1.726, front=.006, back=.011, drop=.006),
    ],
    "CrownRoll": [
        dict(x=.070, y=.031, z=1.729, front=.010, back=.010, drop=.006),
        dict(x=.054, y=.038, z=1.758, front=.027, back=.024, drop=.016),
        dict(x=.029, y=.030, z=1.776, front=.034, back=.034, drop=.021),
        dict(x=.005, y=.017, z=1.789, front=.035, back=.040, drop=.021),
        dict(x=-.013, y=.012, z=1.792, front=.037, back=.042, drop=.022),
        dict(x=-.031, y=.019, z=1.787, front=.037, back=.044, drop=.022),
        dict(x=-.051, y=.036, z=1.768, front=.032, back=.040, drop=.017),
        dict(x=-.068, y=.046, z=1.744, front=.018, back=.027, drop=.013),
        dict(x=-.071, y=.046, z=1.721, front=.006, back=.008, drop=.005),
    ],
    "RearRoll": [
        dict(x=.052, y=.069, z=1.727, front=.007, back=.008, drop=.005),
        dict(x=.032, y=.073, z=1.751, front=.023, back=.023, drop=.013),
        dict(x=.009, y=.063, z=1.771, front=.031, back=.034, drop=.016),
        dict(x=-.013, y=.055, z=1.779, front=.030, back=.043, drop=.019),
        dict(x=-.034, y=.060, z=1.777, front=.033, back=.043, drop=.018),
        dict(x=-.054, y=.068, z=1.760, front=.031, back=.035, drop=.015),
        dict(x=-.070, y=.066, z=1.741, front=.021, back=.022, drop=.012),
        dict(x=-.070, y=.061, z=1.722, front=.006, back=.008, drop=.005),
    ],
}

def replace_roll(*, name, sections):
    old = scene.objects[name]
    mats = [m for m in old.data.materials if m] or [m for m in cap.data.materials if m]
    vertices, faces = [], []
    n = 20
    last = len(sections) - 1
    for i, s in enumerate(sections):
        x, y = s["x"], s["y"]
        rise, drop = s["z"], s["drop"]
        base = roof(x=x, y=y)
        if i in (0, last) and base is not None:
            rise = min(rise, base + .001)
        root_weight = min(1., i / 2., (last - i) / 2.)
        for j in range(n):
            a = math.tau * j / n
            side, arc = math.cos(a), math.sin(a)
            under = max(0., -arc)
            front = side < 0
            width = s["front"] if front else s["back"]
            py = y + width * side * (1. - .20 * under) - .004 * root_weight * max(0., arc)
            edge = rise - drop * (1.08 if front else .88)
            seat = roof(x=x, y=py)
            if arc >= 0:
                z = edge + (rise - edge) * arc ** .86
                if seat is not None:
                    z = max(z, min(rise, seat + .005 * root_weight))
            else:
                z = edge - (.010 + .70 * drop) * under
                if seat is not None:
                    z += under * min(0., seat - .005 - z)
            vertices.append((x, py, z))
    faces.append(tuple(range(n)))
    for i in range(last):
        for j in range(n):
            k = (j + 1) % n
            faces.append((i*n+j, (i+1)*n+j, (i+1)*n+k, i*n+k))
    faces.append(tuple(last*n+j for j in reversed(range(n))))
    bt.remove_object_if_exists(name=name)
    data = bpy.data.meshes.new(name=name + "_Cage")
    data.from_pydata(vertices=vertices, edges=[], faces=faces)
    data.update()
    obj = bpy.data.objects.new(name=name, object_data=data)
    bt.link_to_collection(obj=obj, col=col_export)
    for mat in mats:
        data.materials.append(mat)
    for face in data.polygons:
        face.use_smooth = True
    sub = obj.modifiers.new(name="Rounded curl folds", type="SUBSURF")
    sub.levels = sub.render_levels = 2

for part, sections in rolls.items():
    replace_roll(name="SM_Hair_" + part, sections=sections)