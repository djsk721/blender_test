from bisect import bisect_right
from heapq import heappop, heappush
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

body = bpy.data.objects["SM_BaseBody"]
bpy.context.view_layer.update()
dg = bpy.context.evaluated_depsgraph_get()

def snapshot(obj):
    eo = obj.evaluated_get(depsgraph=dg)
    mesh = eo.to_mesh()
    try:
        mesh.calc_loop_triangles()
        return {"p": [(eo.matrix_world @ v.co) * 1000 for v in mesh.vertices],
                "t": [tuple(t.vertices) for t in mesh.loop_triangles]}
    finally:
        eo.to_mesh_clear()

def tree(data):
    return BVHTree.FromPolygons(data["p"], data["t"], all_triangles=True)

base = snapshot(obj=body)
p, tris = base["p"], base["t"]
head = body.vertex_groups.get("ANAT_Head")
assert head is not None and len(p) == len(body.data.vertices)
head_ids = {v.index for v in body.data.vertices if any(g.group == head.index for g in v.groups)}
adj = [[] for _ in p]
for edge in body.data.edges:
    i, j = edge.vertices
    d = (p[i] - p[j]).length
    adj[i].append((j, d))
    adj[j].append((i, d))

skin = tree(data=base)
eye_data = {"p": [], "t": []}
eyes, brow_pts = [], []
for obj in scene.objects:
    if obj.type != "MESH" or obj == body:
        continue
    name = obj.name.lower()
    mats = " ".join(s.material.name.lower() for s in obj.material_slots if s.material)
    detail = any(k in name for k in ("lid", "lash", "brow", "socket", "caruncle", "tear"))
    if name.startswith("sm_brow"):
        brow_pts.extend(snapshot(obj=obj)["p"])
    if not detail and (name.startswith(("sm_eye", "sm_iris", "sm_pupil")) or any(k in mats for k in ("sclera", "iris", "pupil"))):
        data = snapshot(obj=obj)
        if data["p"] and all(1620 < v.z < 1695 for v in data["p"]):
            n = len(eye_data["p"])
            eye_data["p"].extend(data["p"])
            eye_data["t"].extend(tuple(i + n for i in t) for t in data["t"])
            eyes.append(obj.name)
assert eye_data["t"], "No fitted optical surfaces found"
optic = tree(data=eye_data)
brow = KDTree(len(brow_pts)) if brow_pts else None
if brow:
    for i, v in enumerate(brow_pts):
        brow.insert(v, i)
    brow.balance()

def smooth(lo, hi, x):
    t = max(0., min(1., (x - lo) / (hi - lo)))
    return t*t*(3-2*t)

def front(bvh, x, z):
    return bvh.ray_cast(Vector((x, -230, z)), Vector((0, 1, 0)), 380)

def sight(bvh, u, z, c, s):
    o = Vector((u*c + 240*s, u*s - 240*c, z))
    d = Vector((-s, c, 0))
    a, b = bvh.ray_cast(o, d, 410), optic.ray_cast(o, d, 410)
    visible = b[0] is not None and (a[0] is None or b[3] + .025 < a[3])
    return {"eye": visible, "loc": b[0] if visible else a[0], "depth": b[3] if visible else a[3]}

def opening(bvh, u, c=1., s=0.):
    def seen(z):
        return sight(bvh=bvh, u=u, z=z, c=c, s=s)["eye"]
    hit = [1640+.5*k for k in range(65) if seen(1640+.5*k)]
    if not hit:
        return None
    bounds = []
    for z, sign in ((hit[0], -1), (hit[-1], 1)):
        inside, outside = z, z+.5*sign
        for _ in range(5):
            m = (inside+outside)*.5
            if seen(m):
                inside = m
            else:
                outside = m
        bounds.append((inside+outside)*.5)
    return {"lower": bounds[0], "upper": bounds[1]}

arcs = {s: [{"u": u, **a} for k in range(147) if (a := opening(bvh=skin, u=s*(u := 11+.30*k)))] for s in (-1, 1)}
assert all(len(a) > 45 for a in arcs.values()), "Fitted apertures not resolved"
axes = {s: [r["u"] for r in a] for s, a in arcs.items()}

def rim(s, u, lane):
    axis, rows = axes[s], arcs[s]
    u = max(axis[0], min(axis[-1], u))
    i = min(len(axis)-2, max(0, bisect_right(axis, u)-1))
    t = (u-axis[i])/(axis[i+1]-axis[i])
    return rows[i][lane]*(1-t)+rows[i+1][lane]*t

def pchip(xs, ys, x):
    h = [b-a for a, b in zip(xs, xs[1:])]
    m = [(b-a)/w for a, b, w in zip(ys, ys[1:], h)]
    d = [m[0]]
    for a, b, l, r in zip(m, m[1:], h, h[1:]):
        d.append(0. if a*b <= 0 else 3*(l+r)/((2*r+l)/a+(r+2*l)/b))
    d.append(m[-1])
    i = max(0, min(len(h)-1, bisect_right(xs, x)-1))
    t = max(0., min(1., (x-xs[i])/h[i]))
    return (1-t)**2*((1+2*t)*ys[i]+t*h[i]*d[i])+t*t*((3-2*t)*ys[i+1]+(t-1)*h[i]*d[i+1])

zs = [1643, 1647, 1651, 1655, 1659, 1663, 1667, 1671, 1677, 1682]
targets = [front(bvh=skin, x=0, z=1643)[0].y, -76.8, -73.6, -71.9, -71.2, -71.45, -72.65, -74.85, -79.9,
           front(bvh=skin, x=0, z=1682)[0].y]
nose, lanes, seeds = {}, {}, {}
for i in sorted(head_ids):
    x, y, z = p[i]
    u, s = abs(x), (-1 if x < 0 else 1)
    if not (u < 63 and 1638 < z < 1683 and y < -29):
        continue
    hit, norm, _, _ = front(bvh=skin, x=x, z=z)
    if hit is None or abs(y-hit.y) > .48 or norm.y > -.10:
        continue
    clear = smooth(1.0, 4.5, brow.find(p[i])[2]) if brow else 1.
    if u < 17 and zs[0] < z < zs[-1]:
        ref = front(bvh=skin, x=0, z=z)[0].y
        dy = pchip(xs=zs, ys=targets, x=z)-ref
        nose[i] = max(-3.8, min(1.6, dy))*(1-smooth(7, 17, u))*smooth(1643, 1648, z)*(1-smooth(1677, 1682, z))*clear
    lo, hi = axes[s][0], axes[s][-1]
    if not lo-2 < u < hi+10:
        continue
    zl, zh = rim(s=s, u=u, lane="lower"), rim(s=s, u=u, lane="upper")
    lane = "lower" if z < (zl+zh)*.5 else "upper"
    d = zl-z if lane == "lower" else z-zh
    outside = max(0., u-hi, lo-u)
    if outside:
        d = math.hypot(outside, max(0., d))
    if .20 < d < 11.2:
        lanes[i] = {"s": s, "u": u, "z": z, "lane": lane, "d": d, "clear": clear}
        if d < 1.55:
            seeds[i] = d

for s, arc in arcs.items():
    for row in arc:
        for lane, sign in (("lower", -1), ("upper", 1)):
            loc, _, tri, _ = front(bvh=skin, x=s*row["u"], z=row[lane]+sign*.55)
            if loc is not None:
                for i in tris[tri]:
                    if i in lanes and lanes[i]["lane"] == lane and lanes[i]["d"] < 4.2:
                        seeds[i] = min(seeds.get(i, 99.), .55+(p[i]-loc).length)

dist, queue = dict(seeds), []
for i, d in seeds.items():
    heappush(queue, (d, i))
while queue:
    d, i = heappop(queue)
    if d != dist[i]:
        continue
    for j, w in adj[i]:
        if j in lanes and d+w < min(15., dist.get(j, 99.)):
            dist[j] = d+w
            heappush(queue, (d+w, j))

orbit, support = {}, {}
for i, g in lanes.items():
    s, u, z, lane, d = (g[k] for k in ("s", "u", "z", "lane", "d"))
    x, y, _ = p[i]
    lo, hi = axes[s][0], axes[s][-1]
    lower = lane == "lower"
    sign = -1 if lower else 1
    gate = smooth(.53, 1.85, d)*(1-smooth(9.3, 14.8, dist.get(i, 99.)))*g["clear"]
    taper = smooth(lo-.5, lo+5.0, u)*(1-.64*smooth(hi-5., hi+4., u))*(1-smooth(hi+4., hi+9., u))
    lift = pchip(xs=[0, 1, 2.6, 4.1, 6.5, 9.7, 11.2],
                 ys=[0, .23, 1.66, 1.78, .76, .04, 0] if lower else [0, .14, .82, .95, .40, 0, 0], x=d)
    samples = []
    if lo+2 < u < hi-2 and 1.15 < d < 8.9:
        for du, dd in ((-1.4, 0), (1.4, 0), (0, -1.05), (0, 1.05)):
            h = front(bvh=skin, x=s*(u+du), z=rim(s=s, u=u+du, lane=lane)+sign*(d+dd))[0]
            if h is not None:
                samples.append(h.y)
    fair = max(-.58, min(.58, sum(samples)/len(samples)-y)) if samples else 0.
    globe = front(bvh=optic, x=x, z=z)[0]
    backing = max(0., min(.50, y-globe.y+.85)) if globe is not None else 0.
    temporal = math.exp(-((u-47.)/5.0)**2-((z-1655.1)/5.5)**2)
    temporal *= smooth(hi-4., hi+.3, u)*smooth(-59, -52, y)*(1-smooth(-44, -35, y))
    dy = gate*(taper*(fair-lift-backing)-1.75*temporal)
    shelf = .86*smooth(16, 23, u)*(1-smooth(38, 49, u))*smooth(1663, 1667, z)*(1-smooth(1669, 1673, z))
    shelf *= smooth(1.4, 4.1, d)*g["clear"]
    orbit[i] = Vector((-s*.37*temporal*gate, max(-2.35, dy)+(0. if lower else shelf), 0.))
    if lower and abs(dy) > .32:
        support[i] = {"side": s, "offset_mm": round(d, 2), "geodesic_mm": round(dist[i], 2)}

def audit(bvh, sections=False):
    result = {}
    for name, yaw in {"front": 0, "quarter_R": -38, "quarter_L": 38, "profile_R": -87, "profile_L": 87}.items():
        c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
        areas, steps, contacts = [0., 0.], [0., 0.], [None, None]
        for k in range(-202, 203):
            u = k*.4
            if yaw == 0 and not 11 < abs(u) < 55:
                continue
            a = opening(bvh=bvh, u=u, c=c, s=s)
            if not a:
                continue
            side = int(u >= 0)
            areas[side] += (a["upper"]-a["lower"])*.4
            for lane, sign in (("lower", -1), ("upper", 1)):
                z = a[lane]
                e = sight(bvh=bvh, u=u, z=z-sign*.22, c=c, s=s)
                f = sight(bvh=bvh, u=u, z=z+sign*.22, c=c, s=s)
                if e["eye"] and not f["eye"] and f["loc"] is not None:
                    delta = abs(e["depth"]-f["depth"])
                    if delta > steps[side]:
                        steps[side] = delta
                        contacts[side] = {"optic_mm": list(e["loc"]), "skin_mm": list(f["loc"])}
        result[name] = {"projected_halves_mm2": areas, "max_cross_surface_step_mm": steps, "step_hits": contacts}
    if sections:
        result["nose"] = [{"x_mm": x, "z_mm": list(range(1645, 1682, 2)), "y_mm": (ys := [round(front(bvh=bvh, x=x, z=z)[0].y, 4) for z in range(1645, 1682, 2)]),
                           "dy_dz": (sl := [round((b-a)/2, 4) for a, b in zip(ys, ys[1:])]), "slope_changes": [round(b-a, 4) for a, b in zip(sl, sl[1:])]} for x in (-12, -8, -4, 0, 4, 8, 12)]
        result["lids"] = [{"x_mm": x, "samples": [{"z_mm": z, "surface": "optic" if h["eye"] else "skin", "y_mm": round(h["loc"].y, 4)}
                           for z in range(1643, 1671) if (h := sight(bvh=bvh, u=x, z=z, c=1., s=0.))["loc"] is not None]}
                          for s in (-1, 1) for x in [s*v for v in (23, 29, 35, 41, 45)]]
    return result

if body.data.shape_keys is None:
    body.shape_key_add(name="Basis", from_mix=False)
assert body.data.shape_keys.use_relative
key = body.shape_key_add(name="P2_R53_ConnectedOrbitalRows_Dorsum", from_mix=False)
rel = key.relative_key
inv = body.matrix_world.inverted().to_3x3()
before = audit(bvh=skin, sections=True)
for gain in (1., .80, .62, .45):
    changed = {}
    for i in range(len(p)):
        v = gain*orbit.get(i, Vector((0, 0, 0))) + Vector((0, nose.get(i, 0.), 0))
        key.data[i].co = rel.data[i].co + inv @ (v*.001)
        if v.length > .00001:
            changed[i] = [round(w, 5) for w in v]
    key.value = 1.
    bpy.context.view_layer.update()
    after_mesh = snapshot(obj=body)
    after = audit(bvh=tree(data=after_mesh), sections=True)
    a, b = before["front"], after["front"]
    if all(min(155., x-2.) <= y <= max(196., x+2.) for x, y in zip(a["projected_halves_mm2"], b["projected_halves_mm2"])) and all(y <= max(1., x+.20) for x, y in zip(a["max_cross_surface_step_mm"], b["max_cross_surface_step_mm"])):
        break
drift = max((v-w).length for i, (v, w) in enumerate(zip(p, after_mesh["p"])) if i not in changed)
assert after_mesh["t"] == tris and drift < .002
bm = bmesh.new()
bm.from_mesh(body.data)
topo = {"vertices": len(bm.verts), "polygons": len(bm.faces), "quads": sum(len(f.verts) == 4 for f in bm.faces),
        "nonmanifold_edges": sum(not e.is_manifold for e in bm.edges), "evaluated_triangles": len(tris)}
bm.free()
report = {"phase": "P2_R53", "method": "Connected geodesic lid rows and section-constrained dorsal replacement", "optics_preserved": eyes,
          "topology_unchanged": topo, "unmasked_drift_mm": drift, "lower_support": support, "orbit_gain": gain,
          "changed_world_delta_mm": changed, "before": before, "after": after, "render_review": "pending harness"}
text = bpy.data.texts.new(name="Tarin_P2_R53_Surface_Validation.json")
text.write(json.dumps(report, separators=(",", ":")))
print(json.dumps({"phase": report["phase"], "changed_vertices": len(changed), "topology": topo, "front_before": a, "front_after": b}))