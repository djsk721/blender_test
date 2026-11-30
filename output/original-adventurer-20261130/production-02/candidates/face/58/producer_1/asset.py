from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

body = bpy.data.objects["SM_BaseBody"]
graph = bpy.context.evaluated_depsgraph_get()
def geometry(obj):
    evaluated = obj.evaluated_get(graph)
    mesh = evaluated.to_mesh()
    try:
        matrix = evaluated.matrix_world.copy()
        return [matrix @ v.co for v in mesh.vertices], [tuple(p.vertices) for p in mesh.polygons]
    finally:
        evaluated.to_mesh_clear()

bpy.context.view_layer.update()
base, polygons = geometry(obj=body)
if polygons != [tuple(p.vertices) for p in body.data.polygons] or len(base) != len(body.data.vertices):
    raise RuntimeError("Orbital repair requires checkpoint skin with identical source and evaluated topology.")
adj = [set() for p in base]
for edge in body.data.edges:
    a, b = edge.vertices
    adj[a].add(b)
    adj[b].add(a)

optics = [o for o in scene.objects if o.type == 'MESH' and o.name.startswith("SM_Eye") and not o.hide_render]
optical_state = {o.name: geometry(obj=o) for o in optics}
opt_points, opt_faces = [], []
for vertices, faces in optical_state.values():
    start = len(opt_points)
    opt_points.extend(vertices)
    opt_faces.extend(tuple(start+k for k in face) for face in faces)
sides = {"L": 1, "R": -1}
lenses = {}
for side, sign in sides.items():
    faces = [f for f in opt_faces if sign*sum(opt_points[k].x for k in f) > 0]
    if not faces:
        raise RuntimeError(f"No evaluated optical surface found for {side}.")
    lenses[side] = BVHTree.FromPolygons(opt_points, faces)

target = Vector((0.00001372396946, 0.008266426623, 1.640435379744))
offsets = {"F": (0,-0.906681132317,0.004317529202), "P": (0.598409547329,-0.670944037914,0.008635058403),
           "N": (-0.598409547329,-0.670944037914,0.008635058403)}
origins = {name: target+Vector(offset) for name, offset in offsets.items()}
steps = ((0,1),(0,-1),(1,0),(-1,0))
pitch = .00020
patches = {}
for view, offset in offsets.items():
    origin = origins[view]
    forward = -Vector(offset).normalized()
    q = forward.to_track_quat('-Z','Y')
    right, up = q @ Vector((1,0,0)), q @ Vector((0,1,0))
    for side, sign in sides.items():
        stride = Vector((sign*.032,-.057,1.656))-origin
        plane = origin+stride*(stride.length/stride.dot(forward))
        rays, hits = {}, {}
        for i in range(-88,89):
            for j in range(-50,51):
                d = (plane+pitch*(i*right+j*up)-origin).normalized()
                rays[i,j] = d
                hit = lenses[side].ray_cast(origin, d, 2.)
                if hit[3] is not None:
                    hits[i,j] = hit
        domain = set(hits)
        domain.update((i+a,j+b) for i,j in hits for a,b in steps if (i+a,j+b) in rays)
        patches[view,side] = {"origin": origin, "rays": {ij:rays[ij] for ij in domain}, "optics": hits}

def measure(points, trace=False):
    tree = BVHTree.FromPolygons(points, polygons)
    report, rims, contact = {}, {}, {}
    for (view,side), patch in patches.items():
        origin, optics = patch["origin"], patch["optics"]
        skin = {ij:tree.ray_cast(origin,d,2.) for ij,d in patch["rays"].items()}
        visible = {ij for ij,o in optics.items() if skin[ij][3] is None or o[3]+.00006 < skin[ij][3]}
        depths, columns = [], {}
        if trace and view == "F":
            rims[side], contact[side] = {"upper":[], "lower":[]}, []
            for i,j in visible:
                columns.setdefault(i, []).append(j)
            columns = {i:(min(js),max(js)) for i,js in columns.items()}
        for i,j in visible:
            differences = []
            for a,b in steps:
                ij = (i+a,j+b)
                if ij in visible or ij not in skin or skin[ij][3] is None:
                    continue
                point, normal, poly, distance = skin[ij]
                depth = distance-optics[i,j][3]
                differences.append(depth)
                if columns and abs(depth) < .0028:
                    contact[side].append((point,poly))
                    if a == 0 and columns[i][1]-columns[i][0] >= 3 and j == columns[i][int(b>0)]:
                        rims[side]["upper" if b>0 else "lower"].append((point,optics[i,j][1]))
            if differences:
                depths.append(max(differences))
        report[view+side] = {"area_mm2":round(len(visible)*(pitch*1000)**2,2),
                             "peak_mm":round(1000*max(depths,default=0.),3),
                             "over_2mm":sum(d>.002 for d in depths)}
    return report, rims, contact

baseline, rim_samples, contacts = measure(points=base, trace=True)
reference = {"FL":{"area_mm2":178.60},"FR":{"area_mm2":178.24},"PL":{"area_mm2":143.20,"peak_mm":2.286,"over_2mm":3},
             "NR":{"area_mm2":142.48,"peak_mm":2.622,"over_2mm":2},"PR":{"area_mm2":102.24,"peak_mm":8.271,"over_2mm":33},
             "NL":{"area_mm2":101.96,"peak_mm":8.339,"over_2mm":35}}
comparison = {k:{field:round(baseline[k][field]-value,3) for field,value in record.items()} for k,record in reference.items()}
print("TARIN_ORBIT_BASELINE "+json.dumps({"measured":baseline,"independent":reference,"delta":comparison}))
if any(abs(r["area_mm2"]) > 24 for r in comparison.values()):
    raise RuntimeError("Measured perspective aperture does not match the intended checkpoint.")

def index(samples):
    if not samples:
        raise RuntimeError("The optical aperture has no traceable skin contact.")
    kd = KDTree(len(samples))
    for i, sample in enumerate(samples):
        kd.insert(sample[0], i)
    kd.balance()
    return kd

def ramp(t):
    t = min(1.,max(0.,t))
    return t*t*(3.-2.*t)

walls = {"R":{"ids":[6731,6533,6798,6239,6282,6224,6280,6225],"hits":[8,6,5,4,3,2,2,2],
              "anchor":(-.046615,-.049969,1.655105),"view":"P"},
         "L":{"ids":[5393,974,5460,729,686,671,672,606],"hits":[9,5,5,4,4,2,2,2],
              "anchor":(.046638,-.049947,1.655105),"view":"N"}}
wall_field, lid_field = {}, {}
for side, wall in walls.items():
    sign, anchor = sides[side], Vector(wall["anchor"])
    kd = index(samples=contacts[side])
    supporting = {k for _,pi in contacts[side] for k in polygons[pi]}
    def allowed(k):
        return sign*base[k].x > .041 and (base[k]-anchor).length < .016
    seeds = {}
    for pi,count in zip(wall["ids"],wall["hits"]):
        if pi >= len(polygons) or not any(allowed(k=k) for k in polygons[pi]):
            raise RuntimeError(f"{side} sidewall checkpoint polygon {pi} is not in the measured orbital locality.")
        for k in polygons[pi]:
            if allowed(k=k):
                seeds[k] = seeds.get(k,0)+count
    weights = {k:.40+.60*v/max(seeds.values()) for k,v in seeds.items()}
    ring = {}
    for k,w in weights.items():
        for n in adj[k]:
            if n not in weights and allowed(k=n):
                ring[n] = max(ring.get(n,0.),.33*w)
    for k,w in (weights | ring).items():
        distance = kd.find(base[k])[2]
        damping = max(.80 if k in supporting else 0.,ramp(t=(.0033-distance)/.0026))
        wall_field[k] = {"vector":w*(origins[wall["view"]]-base[k]).normalized(),"contact":damping}
    for lid,samples in rim_samples[side].items():
        track = index(samples=samples)
        for k,p in enumerate(base):
            x = sign*p.x
            if not (.0195 < x < .0485 and 1.643 < p.z < 1.668 and p.y < -.038):
                continue
            _,sample,distance = track.find(p)
            support = ramp(t=(x-.0195)/.0065)*ramp(t=(.0485-x)/.0055)*ramp(t=(1.668-p.z)/.003)
            core = support*ramp(t=(.0032-distance)/.0027)
            following = support*.28*ramp(t=(.0048-distance)/.0032)*(1.-ramp(t=(.0022-distance)/.0014))
            if core+following < .001:
                continue
            n = samples[sample][1]
            slope = max(-.72,min(.72,-n.z/n.y)) if abs(n.y) > .12 else 0.
            dz = (core+following)*(1. if lid == "upper" else -1.)
            dy = slope*dz*core/max(core+following,.001)-(.40*following if lid == "lower" else 0.)
            lid_field.setdefault(k,{})[lid] = Vector((0.,dy,dz))

mask = set(wall_field) | set(lid_field)
if not wall_field or not lid_field:
    raise RuntimeError("No measured wall or connected lid-return support was found.")
zero = Vector((0.,0.,0.))
edge_limits = {k:[(n,.00014+.83*(base[k]-base[n]).length) for n in adj[k]] for k in mask}
key_data = body.data.shape_keys
if key_data and not key_data.use_relative:
    raise RuntimeError("Expected a relative pose and proportion stack on SM_BaseBody.")
def key_state():
    keys = body.data.shape_keys
    return {k.name:(k.value,k.mute,k.relative_key.name) for k in keys.key_blocks} if keys else {}
original = key_state()
active_key = body.active_shape_key_index
if not key_data:
    body.shape_key_add(name="Basis",from_mix=False)
    original = key_state()
key = body.shape_key_add(name="P2_OrbitalContactReturn",from_mix=False)
relative = [v.co.copy() for v in key.relative_key.data]
to_local = body.matrix_world.to_3x3().inverted()
key.slider_min, key.slider_max, key.value = 0., 1., 1.

def apply(wall_mm, damping, upper_mm, lower_mm):
    field = {k:zero.copy() for k in mask}
    for k,w in wall_field.items():
        field[k] += .001*wall_mm*(1.-damping*w["contact"])*w["vector"]
    for k,lids in lid_field.items():
        field[k] += .001*(upper_mm*lids.get("upper",zero)+lower_mm*lids.get("lower",zero))
    for iteration in range(5):
        for k in sorted(mask,key=lambda i:field[i].length_squared,reverse=True):
            for n,limit in edge_limits[k]:
                other = field.get(n,zero)
                diff = field[k]-other
                if diff.length > limit and field[k].length_squared >= other.length_squared:
                    field[k] = other+diff*(limit/diff.length)
    for i,v in enumerate(key.data):
        v.co = relative[i]+to_local @ field.get(i,zero)
    body.data.shape_keys.update_tag()
    body.update_tag(refresh={'DATA'})
    bpy.context.view_layer.update()
    points, faces = geometry(obj=body)
    if faces != polygons or max(((p-base[i]).length for i,p in enumerate(points) if i not in mask),default=0.) > .0000003:
        raise RuntimeError("Trial changed topology or displaced skin outside the orbital mask.")
    movement = {i:(points[i]-base[i]).length for i in mask}
    return points, sum(v>.00001 for v in movement.values()), max(movement.values())

configs = [dict(wall_mm=w,damping=d,upper_mm=u,lower_mm=l) for w,d,u,l in
           [(2.,.60,.48,.32),(3.5,.60,.68,.52),(3.5,.48,.78,.63),(3.5,.38,.80,.70),
            (3.5,.60,.35,.27),(3.1,.54,.80,.68),(2.5,.50,.70,.56)]]
trials = []
for params in configs:
    points,count,peak = apply(**params)
    report,_,_ = measure(points=points)
    front,near,far = [report[k] for k in ("FL","FR")],[report[k] for k in ("PL","NR")],[report[k] for k in ("PR","NL")]
    improvement = sum(baseline[k]["peak_mm"]-report[k]["peak_mm"] for k in ("PR","NL"))
    viable = count >= 8 and peak > .00030 and min(r["area_mm2"] for r in front) >= 164 and min(r["area_mm2"] for r in near) >= 128 and improvement > .55
    loss = sum(r["peak_mm"]+.038*r["over_2mm"] for r in far)
    loss += sum(.50*max(0.,170-r["area_mm2"])+.09*max(0.,r["area_mm2"]-185)+.45*max(0.,r["peak_mm"]-1.) for r in front)
    loss += sum(.47*max(0.,137-r["area_mm2"])+.12*max(0.,r["peak_mm"]-2.7) for r in near)
    trials.append({"parameters":params,"metrics":report,"changed_vertices":count,"peak_movement_mm":round(peak*1000,3),"loss":round(loss,5),"viable":viable})
eligible = [t for t in trials if t["viable"]]
if not eligible:
    raise RuntimeError("No trial improved the orbital return with a preserved aperture: "+json.dumps(trials))
selected = min(eligible,key=lambda t:t["loss"])
points,count,peak = apply(**selected["parameters"])
body.active_shape_key_index = active_key
bpy.context.view_layer.update()
final,_,_ = measure(points=geometry(obj=body)[0])
if final != selected["metrics"] or not count or any(key_state().get(k) != v for k,v in original.items()):
    raise RuntimeError("Selected orbital correction did not reproduce or altered the approved key stack.")
if any(geometry(obj=o) != optical_state[o.name] for o in optics):
    raise RuntimeError("The untouched optic geometry did not survive evaluation.")
audit = {"baseline":baseline,"independent_delta":comparison,"selected":selected,
         "rejected":[t for t in trials if t is not selected],"native_polygons":len(polygons),
         "source_triangles":sum(len(f)-2 for f in polygons),"evaluated_triangles":sum(len(f)-2 for f in polygons),
         "outside_mask":"unchanged within 0.3 micrometres"}
body["P2_OrbitalContactAudit"] = json.dumps(audit)
print("TARIN_ORBIT_RESULT "+body["P2_OrbitalContactAudit"])