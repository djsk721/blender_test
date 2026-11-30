from bisect import bisect_right
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

body = bpy.data.objects["SM_BaseBody"]
src, world = body.data, body.matrix_world.copy()
inv, pitch = world.inverted(), .00020
front = Vector((0, 1, 0))
target = Vector((.00001372396946, .008266426623, 1.640435379744))
views = {"front": (0,-.906681132317,.004317529202), "quarter_L": (.598409547329,-.670944037914,.008635058403), "quarter_R": (-.598409547329,-.670944037914,.008635058403), "side_L": (.906681132317,0,.004317529202), "side_R": (-.906681132317,0,.004317529202)}

def snapshot(obj):
    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = ev.to_mesh()
    try:
        return [ev.matrix_world @ v.co for v in mesh.vertices], [tuple(p.vertices) for p in mesh.polygons]
    finally:
        ev.to_mesh_clear()

def controls():
    mods = [m for m in body.modifiers if m.show_viewport]
    try:
        for m in mods: m.show_viewport = False
        bpy.context.view_layer.update()
        return snapshot(obj=body)
    finally:
        for m in mods: m.show_viewport = True
        bpy.context.view_layer.update()

def scan(skin, side, offset, approximate=False):
    offset = Vector(offset)
    cam, direction = target + offset, -offset.normalized()
    if approximate:
        right = Vector((0,0,1)).cross(-direction).normalized()
        up = right.cross(direction)
        ref = Vector((side*.032,-.062,1.655)) - target
        center = cam + right*ref.dot(right) + up*ref.dot(up)
    else:
        basis = direction.to_track_quat('-Z','Y')
        right, up = basis @ Vector((1,0,0)), basis @ Vector((0,1,0))
        stride = Vector((side*.032,-.057,1.656)) - cam
        center = cam + stride*(stride.length/stride.dot(direction))
    visible, hits = {}, {}
    for i in range(-96,97):
        line = center + right*(i*pitch)
        for j in range(-73,74):
            pixel = line + up*(j*pitch)
            origin, ray = (pixel,direction) if approximate else (cam,(pixel-cam).normalized())
            eye, _, _, d = optics.ray_cast(origin,ray,1.15)
            if eye is None or side*eye.x <= 0: continue
            hit, _, idx, s = skin.ray_cast(origin,ray,1.15)
            if approximate and hit is not None: hits[i,j] = idx
            if hit is None or d < s-.000014: visible[i,j] = eye
    if not approximate: return round(len(visible)*pitch**2*1e6,2)
    assert visible, f"No source optic visible: {side}"
    xs = [side*p.x for p in visible.values()]
    rim = {hits[k] for i,j in visible for k in ((i-1,j),(i+1,j),(i,j-1),(i,j+1)) if k in hits and k not in visible}
    return {"span": (min(xs),max(xs)), "rim": rim}

bpy.context.view_layer.update()
evp, evf = snapshot(obj=body)
polys = [tuple(p.vertices) for p in src.polygons]
old_controls, cf = controls()
assert cf == polys, "Cannot recover the index-preserving source pose"
posed = evp if evf == polys else old_controls
local_pose = [inv @ p for p in posed]
old_skin, control_skin = BVHTree.FromPolygons(evp,evf), BVHTree.FromPolygons(posed,polys)
op, of = [], []
for obj in scene.objects:
    name = obj.name.lower()
    if obj.type == "MESH" and name.startswith("sm_eye") and not any(t in name for t in ("lid","socket","lash","tear","brow")):
        ps, fs = snapshot(obj=obj)
        of.extend(tuple(len(op)+i for i in f) for f in fs)
        op.extend(ps)
assert of, "Original eye optics not found"
optics = BVHTree.FromPolygons(op,of)
baseline = {s: scan(skin=old_skin,side=s,offset=views["front"],approximate=True) for s in (1,-1)}
keys = src.shape_keys
assert keys and keys.use_relative and len(keys.key_blocks)==18 and body.vertex_groups.get("ANAT_Head"), "Wrong source key stack or anatomy"
def key_state(stack):
    return [(k.name,k.relative_key.name,k.value,k.mute,k.vertex_group,k.interpolation) for k in stack.key_blocks]
state = key_state(stack=keys)
key_coords = {k.name:[v.co.copy() for v in k.data] for k in keys.key_blocks}
raw = [v.co.copy() for v in src.vertices]
bm = bmesh.new()
bm.from_mesh(src)
bm.verts.index_update()
bm.faces.index_update()
ids = bm.verts.layers.int.new("Tarin_Orbit_Source")
for v in bm.verts: v[ids] = v.index+1
uvs = list(bm.loops.layers.uv.values())
deform = bm.verts.layers.deform.active or bm.verts.layers.deform.verify()
src.calc_loop_triangles()
tri_by_face = {}
for tri in src.loop_triangles: tri_by_face.setdefault(tri.polygon_index,[]).append(tri)
patches, samples, report = set(), {}, {}
uniform = [i/48 for i in range(48)]

def loop_phases(ring, chart, winding):
    angles = [chart(posed[v[ids]-1]) for v in ring]
    start = min(range(len(ring)),key=lambda i: abs(angles[i]))
    ring, angles = ring[start:]+ring[:start], angles[start:]+angles[:start]
    times = [0.]
    for a,b in zip(angles,angles[1:]+angles[:1]):
        times.append(times[-1]+max(.045,math.remainder(winding*(b-a),math.tau)))
    return ring,[t/times[-1] for t in times]

def anchor(ring, times, t):
    j = bisect_right(times,t)-1
    return posed[ring[j][ids]-1].lerp(posed[ring[(j+1)%len(ring)][ids]-1],(t-times[j])/(times[j+1]-times[j]))

def bridge(a,b,ta,tb,out):
    i = j = 0
    while i < len(a) or j < len(b):
        u,v = (ta[i+1] if i<len(a) else 2), (tb[j+1] if j<len(b) else 2)
        ia,jb = u<=v+.006,v<=u+.006
        verts = [a[i%len(a)]]+([a[(i+1)%len(a)]] if ia else [])+([b[(j+1)%len(b)]] if jb else [])+[b[j%len(b)]]
        out.append(bm.faces.new(verts))
        i,j = i+ia,j+jb

def depth(p):
    hit = optics.ray_cast(Vector((p.x,-.30,p.z)),front,.39)[0]
    return hit.y if hit is not None else None

for side, spec in {1:{"faces":400,"counts":[32,34],"means":[-.056611,-.044347]},-1:{"faces":409,"counts":[32,32],"means":[-.056629,-.045014]}}.items():
    eligible = set()
    for f in bm.faces:
        p = sum((posed[v[ids]-1] for v in f.verts),Vector())/len(f.verts)
        if side*p.x>0 and p.y<-.034 and ((abs(p.x)-.032)/.021)**2+((p.z-1.6554)/.013)**2<1: eligible.add(f)
    components = []
    while eligible:
        stack = [eligible.pop()]
        for f in stack:
            for e in f.edges:
                for g in e.link_faces:
                    if g in eligible: eligible.remove(g); stack.append(g)
        components.append(set(stack))
    patch = max(components,key=lambda c:(sum(f.index in baseline[side]["rim"] for f in c) if evf==polys else 0,len(c)))
    edges, verts = {e for f in patch for e in f.edges}, {v for f in patch for v in f.verts}
    border = [l for f in patch for l in f.loops if sum(g in patch for g in l.edge.link_faces)==1]
    follow = {l.vert:l.link_loop_next.vert for l in border}
    assert len(patch)==spec["faces"] and len(verts)-len(edges)+len(patch)==0 and len(follow)==len(set(follow.values()))==len(border), f"Wrong source annulus: {side}, {len(patch)}"
    cycles = []
    while follow:
        first = next(iter(follow))
        ring,v = [first],follow.pop(first)
        while v != first: ring.append(v); v = follow.pop(v)
        cycles.append(ring)
    avg = lambda ring: sum(posed[v[ids]-1].y for v in ring)/len(ring)
    cycles.sort(key=avg)
    assert sorted(map(len,cycles))==spec["counts"] and all(abs(avg(r)-y)<.0008 for r,y in zip(cycles,spec["means"])), f"Wrong source frontier: {side}"
    outer,inner = cycles[0],cycles[1][::-1]
    xmin,xmax = baseline[side]["span"]
    cx,w,z0 = max(.0314,min(.0326,(xmin+xmax)/2)),max(.0125,min(.0133,(xmax-xmin)/2+.00015)),1.65476
    chart = lambda p: math.atan2((p.z-z0-.00065*(side*p.x-cx)/w)/.0048,(side*p.x-cx)/w)
    winding = 1 if sum(math.remainder(chart(posed[b[ids]-1])-chart(posed[a[ids]-1]),math.tau) for a,b in zip(outer,outer[1:]+outer[:1]))>0 else -1
    outer,ot = loop_phases(ring=outer,chart=chart,winding=winding)
    inner,it = loop_phases(ring=inner,chart=chart,winding=winding)
    patches.update(patch)
    samples[side] = {"outer":outer,"inner":inner,"ot":ot,"it":it,"winding":winding,"cx":cx,"w":w,"z":z0,"tris":[tri for f in patch for tri in tri_by_face[f.index]],"edges":edges,"verts":verts}
    report[str(side)] = {"cut_faces":len(patch),"boundary_vertices":[len(r) for r in cycles]}

retained = {f:f.index for f in bm.faces if f not in patches}
seams, at_vertex = {}, {}
for f in patches:
    for l in f.loops:
        if any(g not in patches for g in l.edge.link_faces):
            pair = (l,l.link_loop_next)
            data = {k.vert:[k[u].uv.copy() for u in uvs] for k in pair}
            seams[l.edge] = data
            at_vertex.update(data)
bmesh.ops.delete(bm,geom=list(patches),context="FACES_ONLY")
for e in {e for d in samples.values() for e in d["edges"]}:
    if e.is_valid and not e.link_faces: bm.edges.remove(e)
for v in {v for d in samples.values() for v in d["verts"]}:
    if v.is_valid and not v.link_edges: bm.verts.remove(v)
wanted, transfer = {}, {}
for side,d in samples.items():
    tris = d["tris"]
    tree = BVHTree.FromPolygons(posed,[tuple(t.vertices) for t in tris],all_triangles=True)
    def match(p):
        q,_,idx,_ = tree.find_nearest(p)
        tri = tris[idx]
        a,b,c = [posed[i] for i in tri.vertices]
        u,v,h = b-a,c-a,q-a
        uu,vv,uv = u.dot(u),v.dot(v),u.dot(v)
        den = uu*vv-uv*uv
        t,k = ((vv*u.dot(h)-uv*v.dot(h))/den,(uu*v.dot(h)-uv*u.dot(h))/den) if den>1e-24 else (0.,0.)
        weights = [max(0.,v) for v in (1-t-k,t,k)]
        return tri,[v/sum(weights) for v in weights]
    def almond(a):
        s,c = math.sin(a),math.cos(a)
        return Vector((side*(d["cx"]+d["w"]*c),0,d["z"]+.00065*c+s*(.00498 if s>=0 else .00439)*(.84+.16*abs(s))))
    rings, faces = [[] for _ in range(8)],[]
    for t in uniform:
        a = t*math.tau*d["winding"]
        rim = almond(a=a)
        tangent = almond(a=a+.001)-almond(a=a-.001)
        normal = Vector((tangent.z,0,-tangent.x)).normalized()
        if normal.dot(rim-Vector((side*d["cx"],0,d["z"])))<0: normal.negate()
        o,h = anchor(ring=d["outer"],times=d["ot"],t=t),anchor(ring=d["inner"],times=d["it"],t=t)
        g = depth(p=rim)
        if g is None:
            rim.x = side*d["cx"]+(rim.x-side*d["cx"])*.978
            g = depth(p=rim)
        if g is None: g = optics.find_nearest(Vector((rim.x,-.061,rim.z)))[0].y
        rim.y = g-.00022
        s = math.sin(a)
        taper = .37+.63*abs(s)**.65
        roll = taper*(.00148 if s>=0 else .00083)
        wide = rim+normal*.00079; wide.y -= .69*roll
        crest = rim+normal*(.00130+.00040*abs(s)); crest.y -= roll
        crease = rim+normal*((.00275+.00065*abs(s)) if s>=0 else .00325)
        crease.y += (.00238 if s>=0 else .00155)*taper
        blend = o.lerp(crease,.33)
        probe = o+(o-rim)*.13
        near = control_skin.ray_cast(Vector((probe.x,-.30,probe.z)),front,.39)[0]
        if near is not None and abs(near.y-o.y)<.0017: blend.y = .60*blend.y+.40*(o.y-2.1*(near.y-o.y))
        wet = [rim-normal*x for x in (.00009,.00028)]
        for p,bump in zip(wet,(.00044,.00122)):
            yy = depth(p=p)
            p.y = max(rim.y+bump,yy+.00012 if yy is not None else rim.y+bump)
        drop = wet[1].lerp(h,.57)
        yy = depth(p=drop)
        if yy is not None: drop.y = max(drop.y,yy+.00105)
        for row,p in zip(rings,[blend,crease,crest,wide,rim,*wet,drop]):
            yy = depth(p=p) if row is rings[0] or row is rings[1] else None
            if yy is not None: p.y = min(p.y,yy-.00026)
            v = bm.verts.new(inv @ p)
            row.append(v); wanted[v] = v.co.copy(); transfer[v] = match(p=p)
            tri,ws = transfer[v]
            groups = {}
            for i,weight in zip(tri.vertices,ws):
                for entry in src.vertices[i].groups: groups[entry.group] = groups.get(entry.group,0.)+weight*entry.weight
            for group,weight in groups.items(): v[deform][group] = weight
    loops,phases = [d["outer"],*rings,d["inner"]],[d["ot"],*[uniform+[1.]]*len(rings),d["it"]]
    for a,b,ta,tb in zip(loops,loops[1:],phases,phases[1:]): bridge(a=a,b=b,ta=ta,tb=tb,out=faces)
    for f in faces:
        tri,_ = match(p=sum((world@v.co if not v[ids] else posed[v[ids]-1] for v in f.verts),Vector())/len(f.verts))
        f.material_index,f.smooth = src.polygons[tri.polygon_index].material_index,True
        for l in f.loops:
            if l.vert in transfer:
                tri,ws = transfer[l.vert]
                for uv in uvs: l[uv].uv = sum((src.uv_layers[uv.name].data[i].uv*w for i,w in zip(tri.loops,ws)),Vector((0,0)))
            else:
                data = seams.get(l.edge) or seams.get(l.link_loop_prev.edge) or at_vertex
                for uv,val in zip(uvs,data[l.vert]): l[uv].uv = val
    report[str(side)].update(new_vertices=sum(map(len,rings)),new_faces=len(faces))

assert all(e.is_manifold and e.is_contiguous for e in bm.edges), "Open, nonmanifold, or inconsistently wound skin"
stack = [next(iter(bm.verts))]
seen = set(stack)
for v in stack:
    for e in v.link_edges:
        u = e.other_vert(v)
        if u not in seen: seen.add(u); stack.append(u)
assert len(seen)==len(bm.verts), "Disconnected skin"
for v in bm.verts:
    if v[ids]: v.co = local_pose[v[ids]-1]
assert all(f.calc_area()>1e-13 for f in bm.faces), "Degenerate posed face"
for v in bm.verts:
    if v[ids]: v.co = raw[v[ids]-1]
bm.verts.index_update()
bm.faces.index_update()
remap = {v[ids]-1:v.index for v in bm.verts if v[ids]}
new = {v.index:{"pose":wanted[v],"vertices":tuple(t.vertices),"weights":w} for v,(t,w) in transfer.items()}
faces_kept = {old:f.index for f,old in retained.items()}
bm.verts.layers.int.remove(ids)
dst = src.copy()
assert dst.shape_keys != keys and key_state(stack=dst.shape_keys)==state, "Mesh copy did not duplicate the relative key stack"
bm.to_mesh(dst)
bm.free()

def write_coords(points, data):
    result = [None]*len(dst.vertices)
    for i,j in remap.items(): result[j] = points[i]
    for j,d in new.items():
        result[j] = d["pose"]+sum(((points[i]-local_pose[i])*w for i,w in zip(d["vertices"],d["weights"])),Vector())
    data.foreach_set("co",[c for p in result for c in p])

assert key_state(stack=dst.shape_keys)==state and all(len(k.data)==len(dst.vertices) for k in dst.shape_keys.key_blocks), "BMesh write did not preserve key layout"
write_coords(points=raw,data=dst.vertices)
for k in dst.shape_keys.key_blocks: write_coords(points=key_coords[k.name],data=k.data)
for i,j in faces_kept.items():
    a,b = src.polygons[i],dst.polygons[j]
    assert tuple(remap[k] for k in a.vertices)==tuple(b.vertices) and a.material_index==b.material_index, f"Unscoped face changed: {i}"
    for uv in src.uv_layers:
        assert all(uv.data[x].uv==dst.uv_layers[uv.name].data[y].uv for x,y in zip(a.loop_indices,b.loop_indices)), f"Unscoped UV changed: {i}"
assert len(dst.polygons)==len(faces_kept)+sum(d["new_faces"] for d in report.values())
try:
    body.data = dst
    for attempt in range(4):
        dst.update()
        body.update_tag(refresh={'DATA'})
        bpy.context.view_layer.update()
        cp,cpf = controls()
        assert body.data==dst and cpf==[tuple(p.vertices) for p in dst.polygons], "Rebuilt mesh not attached"
        residual = {j:d["pose"]-inv@cp[j] for j,d in new.items()}
        if max(v.length for v in residual.values())<.000002: break
        assert attempt<3, "New lid controls did not settle into the working pose"
        for j,delta in residual.items():
            dst.vertices[j].co += delta
            for k in dst.shape_keys.key_blocks: k.data[j].co += delta
    assert max((cp[j]-old_controls[i]).length for i,j in remap.items())<.000002, "A surviving posed control moved"
    assert key_state(stack=dst.shape_keys)==state and body.vertex_groups.get("ANAT_Head")
    outp,outf = snapshot(obj=body)
    final_skin = BVHTree.FromPolygons(outp,outf)
    kd = KDTree(len(outp))
    for j,p in enumerate(outp): kd.insert(p,j)
    kd.balance()
    outside = max(kd.find(p)[2] for p in evp if p.z<1.51 or p.z>1.70 or p.y>.005)
    assert outside<.000003, f"Unscoped evaluated geometry moved: {outside} m"
    assert any(old_skin.find_nearest(p)[3]>.0003 for p in outp if p.y<-.038 and abs(abs(p.x)-.032)<.021 and abs(p.z-1.6554)<.013), "No visible evaluated cuff displacement"
    area = {name:{label:{"before":scan(skin=old_skin,side=s,offset=o),"after":scan(skin=final_skin,side=s,offset=o)} for label,s in (("L",1),("R",-1))} for name,o in views.items()}
    assert all(d["after"]>0 for d in area["front"].values()), "A front iris is fully occluded"
except Exception:
    body.data = src
    bpy.context.view_layer.update()
    raise
scene["Tarin_Phase2_Orbit_Receipt"] = json.dumps({"mesh":body.name,"annuli":report,"vertices_before":len(raw),"vertices_after":len(dst.vertices),"shape_keys":len(state),"preserved_anatomy":"ANAT_Head; surviving posed skin and native group weights","outside_drift_m":outside,"visible_optic_image_plane_mm2":area})