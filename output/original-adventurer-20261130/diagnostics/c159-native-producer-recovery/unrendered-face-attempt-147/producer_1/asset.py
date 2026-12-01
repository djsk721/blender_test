from array import array
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

body = scene.objects["SM_BaseBody"]
eye_parts, ear_parts = [], []
for obj in scene.objects:
    n = obj.name.lower()
    if obj.type == "MESH" and obj != body:
        if n.startswith(("sm_eye", "sm_lash", "sm_lid")) and "brow" not in n:
            eye_parts.append(obj)
        elif n.startswith("sm_ear"):
            ear_parts.append(obj)

def snapshot(*, objects):
    graph = bpy.context.evaluated_depsgraph_get()
    vertices, faces = [], []
    for obj in objects:
        evaluated = obj.evaluated_get(graph)
        mesh = evaluated.to_mesh()
        try:
            start = len(vertices)
            vertices.extend(evaluated.matrix_world @ v.co for v in mesh.vertices)
            faces.extend([start + i for i in p.vertices] for p in mesh.polygons)
        finally:
            evaluated.to_mesh_clear()
    return vertices, BVHTree.FromPolygons(vertices, faces) if faces else None

def front(*, tree, x, z, default=None):
    hit = tree.ray_cast((x, -.40, z), (0, 1, 0), .80)[0] if tree else None
    return hit.y if hit is not None else default

def side(*, tree, sign, y, z, default=.065):
    hit = tree.ray_cast((sign * .25, y, z), (-sign, 0, 0), .25)[0]
    return sign * hit.x if hit is not None else default

def clamp(*, value, low, high):
    return min(high, max(low, value))

def bump(*, value):
    return max(0., 1. - value * value) ** 3

def span(*, values):
    return max(values) - min(values)

def fit_eye(*, sign, skin, old_eye):
    visible = []
    for i in range(79):
        u = .013 + i * .00062
        for j in range(59):
            z = 1.642 + j * .00065
            gy = front(tree=old_eye, x=sign*u, z=z)
            if gy is not None and gy < front(tree=skin, x=sign*u, z=z, default=.2) + .00008:
                visible.append({"u": u, "z": z, "y": gy})
    if len(visible) < 18:
        return dict(sign=sign, u=.032, z=1.655, width=.0165, upper=.0054, lower=.0044,
                    tilt=.0009, radius=.0195, slope=.15,
                    apex=front(tree=skin, x=sign*.032, z=1.667, default=-.080) - .0015)
    lo, hi = min(p["u"] for p in visible), max(p["u"] for p in visible)
    u = (lo + hi) * .5
    half = clamp(value=(hi-lo)*.5+.00045, low=.0125, high=.017)
    mid = [p for p in visible if abs(p["u"]-u) < half*.28]
    zs = [p["z"] for p in mid or visible]
    inner = [p["z"] for p in visible if p["u"] < lo+.0018]
    outer = [p["z"] for p in visible if p["u"] > hi-.0018]
    zi = sum(inner)/len(inner)
    zo = sum(outer)/len(outer)
    z = (zi+zo)*.5
    tilt = clamp(value=(zo-zi)*.5, low=-.0015, high=.002)
    q = half*.52
    apex = front(tree=old_eye, x=sign*u, z=z, default=min(p["y"] for p in visible))
    a = front(tree=old_eye, x=sign*(u-q), z=z-tilt*.52, default=apex+.001)
    b = front(tree=old_eye, x=sign*(u+q), z=z+tilt*.52, default=apex+.001)
    sag = max(.0006, (a+b)*.5-apex)
    radius = clamp(value=(q*q+sag*sag)/(2*sag), low=half*1.09, high=.027)
    return dict(sign=sign, u=u, z=z, width=half, upper=max(.0038, max(zs)-z+.00035),
                lower=max(.0033, z-min(zs)+.00035), tilt=tilt, radius=radius,
                slope=clamp(value=(b-a)/(2*q), low=-.10, high=.48), apex=apex)

before, skin_tree = snapshot(objects=[body])
_, old_eye_tree = snapshot(objects=eye_parts)
ear_cloud, _ = snapshot(objects=ear_parts)
eyes = [fit_eye(sign=s, skin=skin_tree, old_eye=old_eye_tree) for s in (-1, 1)]
eye_z = sum(e["z"] for e in eyes)*.5
root = max((eye_z-.007+i*.0006 for i in range(37)),
           key=lambda z: front(tree=skin_tree, x=0, z=z, default=-.3))
tip = min((eye_z-.043+i*.00065 for i in range(50)),
          key=lambda z: front(tree=skin_tree, x=0, z=z, default=0.))
tip = min(tip, root-.017)
nose_y = front(tree=skin_tree, x=0, z=root, default=-.08)

def fit_ear(*, sign):
    points = [v for v in ear_cloud if v.x*sign > .044 and abs(v.z-eye_z) < .047]
    if points:
        yy, zz = [v.y for v in points], [v.z for v in points]
        return dict(sign=sign, y=(min(yy)+max(yy))*.5, z=(min(zz)+max(zz))*.5,
                    ry=clamp(value=span(values=yy)*.5, low=.011, high=.018),
                    rz=clamp(value=span(values=zz)*.5, low=.023, high=.027),
                    outer=max(v.x*sign for v in points), separate=True)
    y0 = front(tree=skin_tree, x=0, z=eye_z, default=-.075)
    back = skin_tree.ray_cast((0, .30, eye_z), (0, -1, 0), .40)[0]
    cy = y0 + .59*((back.y if back is not None else .085)-y0)
    def score(*, y, z):
        x = side(tree=skin_tree, sign=sign, y=y, z=z)
        around = sum(side(tree=skin_tree, sign=sign, y=y+d, z=z) for d in (-.017, .017))*.5
        return x-around-.26*abs(y-cy)-.17*abs(z-eye_z+.003)
    candidates = [dict(y=cy+.0015*i, z=eye_z-.003+.002*j) for i in range(-12, 13) for j in range(-4, 5)]
    peak = max(candidates, key=lambda p: score(**p))
    return dict(sign=sign, y=peak["y"], z=peak["z"], ry=.014, rz=.026, separate=False)

ears = [fit_ear(sign=s) for s in (-1, 1)]
if len(before) == len(body.data.vertices):
    controls = before
else:
    mixed = body.shape_key_add(name="TMP_P02_EvaluatedFit", from_mix=True)
    kd = KDTree(len(before))
    for index, p in enumerate(before):
        kd.insert(p, index)
    kd.balance()
    controls = [kd.find(body.matrix_world @ p.co)[0].copy() for p in mixed.data]
    body.shape_key_remove(mixed)

if not body.data.shape_keys:
    body.shape_key_add(name="Basis", from_mix=False)
assert body.data.shape_keys.use_relative
basis = body.data.shape_keys.reference_key
key = body.shape_key_add(name="P02 | nasal contour, orbital beds and ear roots", from_mix=False)
key.relative_key = basis
inverse = body.matrix_world.to_3x3().inverted()
bridge = root*.40+tip*.60
for i, p in enumerate(controls):
    x, y, z = p
    dx = dy = dz = 0.
    if y < nose_y+.028 and tip-.031 < z < root+.020 and abs(x) < .028:
        front_gate = clamp(value=(nose_y+.028-y)/.020, low=0., high=1.)
        dy += front_gate * (
            -.0042*bump(value=x/.024)*bump(value=(z-root)/.018)
            -.0029*bump(value=x/.019)*bump(value=(z-bridge)/.018)
            +.0016*bump(value=x/.016)*bump(value=(z-tip)/.012)
            +.0019*bump(value=x/.014)*bump(value=(z-tip+.012)/.016)
            -.0011*bump(value=x/.010)*bump(value=(z-tip+.025)/.010))
    for e in eyes:
        u = x*e["sign"]-e["u"]
        zl = e["z"] - e["lower"] + e["tilt"]*u/e["width"]
        if y < e["apex"]+.022:
            dy += bump(value=u/(e["width"]+.006)) * (
                .00155*bump(value=(z-zl+.0038)/.0065)
                -.0012*bump(value=(z-zl+.011)/.009))
    for e in ears:
        if e["separate"] or x*e["sign"] < .056:
            continue
        v = (z-e["z"])/e["rz"]
        u = (y-e["y"]-.0045*v)/e["ry"]
        r = math.hypot(u, v)
        weight = clamp(value=(x*e["sign"]-.056)/.010, low=0., high=1.)
        ridge = bump(value=(r-.53)/.16)*bump(value=(u-.12)/.79)*bump(value=(v-.20)/.96)
        lobe = bump(value=(v+.78)/.32)*bump(value=(u+.07)/.72)
        dx += e["sign"]*weight*(.0023*ridge+.0016*lobe-.0008*bump(value=r/.46))
        dy += weight*.0012*lobe
        dz += weight*.0023*lobe
    key.data[i].co = basis.data[i].co + inverse @ Vector((dx, dy, dz))
key.value = 1.
bpy.context.view_layer.update()
after, skin_tree = snapshot(objects=[body])
assert len(after) == len(before)
unchanged = max(((p-q).length for p, q in zip(before, after)
                 if p.z < 1.535 or p.z > 1.725 or p.y > .105), default=0.)
assert unchanged < .00002, unchanged

for name in [obj.name for obj in eye_parts+ear_parts]:
    bt.remove_object_if_exists(name=name)

skin_mat = next(m for m in body.data.materials if m is not None)
segments = 56
angles = [math.tau*i/segments for i in range(segments)]
LANDMARKS = {"nasal_root": (0, front(tree=skin_tree, x=0, z=root), root),
             "nasal_tip": (0, front(tree=skin_tree, x=0, z=tip), tip)}
report = {"max_outside_delta_m": unchanged, "new_meshes": {}}

def surface(*, name, rings, material, uv, cyclic=False, first=None, last=None):
    bt.remove_object_if_exists(name=name)
    points = [p for ring in rings for p in ring]
    faces = []
    for k in range(len(rings) if cyclic else len(rings)-1):
        a, b = k*segments, ((k+1)%len(rings))*segments
        for i in range(segments):
            j = (i+1)%segments
            faces.append((a+i, a+j, b+j, b+i))
    for center, start in ((first, 0), (last, (len(rings)-1)*segments)):
        if center is not None:
            pole = len(points)
            points.append(center)
            faces.extend((pole, start+i, start+(i+1)%segments) for i in range(segments))
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(points, [], faces)
    bm = bmesh.new()
    bm.from_mesh(mesh)
    assert all(edge.is_manifold for edge in bm.edges), name
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    mesh.materials.append(material)
    layer = mesh.uv_layers.new(name="UVMap")
    coords = [uv(v.co) for v in mesh.vertices]
    for loop in mesh.loops:
        layer.data[loop.index].uv = coords[loop.vertex_index]
    for poly in mesh.polygons:
        poly.use_smooth = True
    obj = bpy.data.objects.new(name, mesh)
    bt.link_to_collection(obj=obj, col=col_export)
    mesh.calc_loop_triangles()
    report["new_meshes"][name] = dict(source_tris=len(mesh.loop_triangles), quads=sum(len(p.vertices)==4 for p in mesh.polygons))
    return obj

eye_mat = bt.make_pbr_material(name="Tarin_P02_AmberOcular", base_color="#DED2C4", roughness=.27, surface_type="skin")
size = 192
image = bpy.data.images.new(name="Tarin_P02_AmberOcular_BaseColor", width=size, height=size, alpha=False)
pixels = array("f")
for j in range(size):
    for i in range(size):
        x, z = (i+.5)/size-.5, (j+.5)/size-.5
        r, a = math.hypot(x, z), math.atan2(z, x)
        if r < .087:
            color = (.068, .037, .034)
        elif r < .188:
            grain = .5+.22*math.sin(41*a+23*r)+.16*math.sin(67*a-39*r)+.10*math.cos(97*a+56*r)
            light = (.58+.42*grain)*(.64+.36*bump(value=(r-.133)/.052))
            color = (.63*light, .37*light, .15*light)
        elif r < .205:
            color = (.20, .108, .071)
        else:
            edge = min(1., max(0., (abs(x)-.27)*4.))
            color = (.88-.14*edge, .82-.21*edge, .75-.22*edge)
        pixels.extend((*color, 1.))
image.pixels.foreach_set(pixels)
image.update()
image.pack()
nodes = eye_mat.node_tree.nodes
tex = nodes.new(type="ShaderNodeTexImage")
tex.image = image
eye_mat.node_tree.links.new(tex.outputs["Color"], next(n for n in nodes if n.type == "BSDF_PRINCIPLED").inputs["Base Color"])

def globe(*, e, u, z):
    d2 = u*u + (z-e["z"])**2
    r = e["radius"]
    return e["apex"] + e["slope"]*u + r-math.sqrt(max((r*.22)**2, r*r-d2))

def opening(*, e, angle, offset=0.):
    c, s = math.cos(angle), math.sin(angle)
    h = e["upper"] if s >= 0. else e["lower"]
    return c*(e["width"]+offset*.79), e["z"]+e["tilt"]*c+s*(h*(.84+.16*abs(s))+offset)

for e in eyes:
    suffix = "L" if e["sign"] > 0 else "R"
    sign, cx, cz = e["sign"], e["u"], e["z"]
    uv_eye = lambda p: (.5+(p.x-sign*cx)/.038, .5+(p.z-cz)/.038)
    uv_lid = lambda p: (.5+(p.x-sign*cx)/.071, .5+(p.z-cz)/.056)
    caps = []
    for t in (.08, .17, .26, .36, .47, .59, .71, .84, .96, 1.05, 1.10, .88, .47):
        k = len(caps)
        ring = []
        for a in angles:
            u0, z0 = opening(e=e, angle=a)
            u, z = u0*t, cz+(z0-cz)*t
            y = globe(e=e, u=u, z=z)+(.00018 if k<10 else (.0025 if k==10 else .011+.005*(12-k)))
            ring.append((sign*(cx+u), y, z))
        caps.append(ring)
    surface(name="SM_Eye_Ocular_"+suffix, rings=caps, material=eye_mat, uv=uv_eye,
            first=(sign*cx,e["apex"]+.00018,cz), last=(sign*cx,e["apex"]+.023,cz))
    lids = []
    for d, mix, roll in ((-.00065,0.,.00065), (0.,0.,-.00043), (.00145,.05,-.00152),
                         (.0032,.42,-.0009), (.0060,.82,-.00042), (.0095,.98,-.00018),
                         (.013,1.,.00068), (.011,1.,.0022), (.003, .63,.0028), (-.0006,0.,.0022)):
        ring = []
        for a in angles:
            u, z = opening(e=e, angle=a, offset=d)
            x = sign*(cx+u)
            gy = globe(e=e, u=u, z=z)
            fy = front(tree=skin_tree, x=x, z=z, default=gy+.002)
            sy = min(fy, gy+.009) if d < .009 else fy
            y = gy*(1.-mix)+sy*mix+roll
            if .0008 < d < .010 and fy < gy+.009:
                y = min(y, fy-.00013)
            ring.append((x, y, z))
        lids.append(ring)
    surface(name="SM_Eye_OrbitalWrap_"+suffix, rings=lids, material=skin_mat, uv=uv_lid, cyclic=True)
    for label, a in (("inner", math.pi), ("outer", 0.)):
        u, z = opening(e=e, angle=a)
        LANDMARKS[f"canthus_{label}_{suffix}"] = (sign*(cx+u), globe(e=e,u=u,z=z), z)

for e in ears:
    s, cy, cz = e["sign"], e["y"], e["z"]
    suffix = "L" if s > 0 else "R"
    LANDMARKS["ear_center_"+suffix] = (s*side(tree=skin_tree,sign=s,y=cy,z=cz),cy,cz)
    if not e["separate"]:
        continue
    rings = []
    for r, relief in ((.13,.0012),(.28,.0015),(.43,.0021),(.54,.0033),(.65,.0023),
                      (.74,.0036),(.84,.0058),(.94,.0043),(1.,.0018),(1.015,-.0007),(.80,-.002)):
        ring = []
        for a in angles:
            c, t = math.cos(a), math.sin(a)
            y = cy+r*(e["ry"]*c*(.90+.10*t)+.0045*t)
            z = cz+e["rz"]*r*t
            bed = side(tree=skin_tree,sign=s,y=y,z=z)
            ridge = .00135*bump(value=(r-.54)/.15)*bump(value=(c-.18)/.87)*bump(value=(t-.18)/1.05)
            lobe = .0021*bump(value=(r-.76)/.27)*bump(value=(t+.92)/.50)
            x = min(e["outer"]+.00075, bed+relief+ridge+lobe)
            ring.append((s*x,y,z))
        rings.append(ring)
    bed = side(tree=skin_tree,sign=s,y=cy,z=cz)
    surface(name="SM_Ear_ConchalShell_"+suffix, rings=rings, material=skin_mat,
            uv=lambda p: (.5+(p.y-cy)/.054,.5+(p.z-cz)/.062),
            first=(s*(bed+.001),cy,cz), last=(s*(bed-.003),cy,cz))
bpy.context.view_layer.update()
for name, metrics in report["new_meshes"].items():
    obj = scene.objects.get(name) or bpy.data.objects[name]
    mesh = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    mesh.calc_loop_triangles()
    metrics["evaluated_tris"] = len(mesh.loop_triangles)
report["eye_spacing_m"] = sum(e["u"]-e["width"] for e in eyes)
report["eye_widths_m"] = [2.*e["width"] for e in eyes]
print("TARIN_P02", json.dumps(report, sort_keys=True))