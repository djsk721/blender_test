# Tarin Vey complete and attach the native eyelid reconstruction

Use native OpenCode character-artist, sculpting and retopology through Blender MCP. Start again from the original verified c078 scene, SHA-256 41a896e02b8f427b6485b221c8bcc1eec5b174c2b9a3c405d7344f2dd6ac3eca. The previous draft completed Blender topology operations on an in-memory BMesh and closed its code fence without committing the mesh. The archived c081 renders exactly match the source and are discarded as an edit. The same proved insertion between two preserved loops per eye remains the task. The tested detached weld had no nonmanifold edges or winding defects. This corrected job must commit genuine production geometry at the end of the edit. No other mesh scope changes. Preserve original eye optics, original UVs, fixed render lighting and cameras, original broad nose, brow scar, crown, ears, neck and clothing. Keep all previous Blender checkpoints.

The previous draft below is authoritative prior GPT-authored code through the established shape design. Reuse or compact the curated weld and ring geometry, but return a single complete Blender Python script that actually attaches the result. The normal native measured-face script budget is now 320 lines. Prioritize the essential final write and assertions over new measurement code or unnecessary report formatting. Do not stop at a built BMesh, half-applied deformation, inactive corrective key or scene property. Blender will reject exactly unchanged scoped scenes before rendering.

Before to_mesh, preserve source vertex index mapping and intended new posed positions. The draft uses integer layer ids and dictionaries wanted and transfer for the new BMesh vertices and their source triangles. Rebuild only the two measured orbital annuli: 400 L and 409 R faces and external/inner boundaries 32/34 and 32/32. Existing old face material indices and loop UVs outside the selected annuli must remain unchanged. Assign native body group weights to new controls by source triangle barycentric interpolation (same source groups, no newly sparse skin). Remove helper indices from exported data if convenient after deriving post-BMesh map. Require zero open/nonmanifold edges, bad winding, degenerate faces, and full vertex connectivity before attaching.

Create a copy of the source Mesh to preserve the 18 existing key names, values and links. Form remap original index to new index from ids before writing. Record new intended pose and interpolation dictionaries by native index. Call bm.to_mesh(copy); this alone can move old shape-key coordinates, so restore exact source key positions on every surviving vertex. For every newly authored vertex and each original key use intended posed local position plus the interpolation of (source key coordinate minus the actual source posed local coordinate) on the old local triangle from transfer, retaining original relative keys. That is a verified compatible transfer method. Preserve both native loop boundary UV values. Add the resulting data to the existing SM_BaseBody using body.data = copy, then update and inspect evaluated geometry. If the current combination differs at any new control, correct the residual working pose by a common per-point shift across the relevant shape stack, leaving relative deltas and original topology vertices intact. Do not call bm.to_mesh on the old original asset. The actual scene body must show newly created visible structure.

Before returning, assert body.data points to the new data and that original body topology/active pose differs solely at the newly joined lid cuff. Check actual before/after optic area in supplied fixed perspective. For camera position cam=target+offset and forward=-offset.normalized(), local eye patch center is cam+stride*stride.length/stride.dot(forward), stride=Vector((±.032,-.057,1.656))-cam, with the right/up basis from forward.to_track_quat('-Z','Y') and a .0002 pitch. The draft's scan had orthographic rays exclusively for initial approximate patch/rim association; use genuine perspective for final claims. Geometry inspection and native harness rendering are authoritative. Leave a concise receipt with changed faces, vertex counts, preserved shape keys and the original skin anatomy. The standard nine Blender renders and three independent GPT responses own approval. An informative exception is better than returning without attaching the result.

## Archived producer draft to complete

```python
from mathutils.bvhtree import BVHTree
from bisect import bisect_right

body = bpy.data.objects["SM_BaseBody"]
src, world = body.data, body.matrix_world.copy()
inv, step = world.inverted(), .00020
front = Vector((0, 1, 0))
target = Vector((.00001372396946, .008266426623, 1.640435379744))
views = {"front": (0,-.906681132317,.004317529202), "quarter_L": (.598409547329,-.670944037914,.008635058403), "quarter_R": (-.598409547329,-.670944037914,.008635058403), "side_L": (.906681132317,0,.004317529202), "side_R": (-.906681132317,0,.004317529202)}

def snapshot(obj):
    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ev.to_mesh()
    try:
        return [ev.matrix_world @ v.co for v in me.vertices], [tuple(p.vertices) for p in me.polygons]
    finally:
        ev.to_mesh_clear()

def clamp(v, low, high):
    return max(low, min(high, v))

def scan(skin, side, offset, details=False):
    axis = Vector(offset).normalized()
    right = Vector((0,0,1)).cross(axis).normalized()
    up = axis.cross(right)
    ref = Vector((side*.032,-.062,1.655)) - target
    origin = target + Vector(offset) + right*ref.dot(right) + up*ref.dot(up)
    visible, hits = {}, {}
    for i in range(-96,97):
        start = origin + right*(i*step)
        for j in range(-73,74):
            ray = start + up*(j*step)
            eye, _, _, d = optics.ray_cast(ray, -axis, 1.15)
            if eye is None or side*eye.x <= 0:
                continue
            hit, _, idx, s = skin.ray_cast(ray, -axis, 1.15)
            if hit is not None and details:
                hits[i,j] = idx
            if hit is None or d < s-.000014:
                visible[i,j] = eye
    result = {"area_mm2": round(len(visible)*step**2*1e6,2)}
    if details:
        assert visible, f"No original visible optic on side {side}"
        xs = [side*p.x for p in visible.values()]
        result["span"] = (min(xs),max(xs))
        result["rim"] = {hits[n] for i,j in visible for n in ((i-1,j),(i+1,j),(i,j-1),(i,j+1)) if n not in visible and n in hits}
    return result

bpy.context.view_layer.update()
evp, evf = snapshot(body)
polys = [tuple(p.vertices) for p in src.polygons]
posed = evp
if evf != polys:
    mods = [m for m in body.modifiers if m.show_viewport]
    try:
        for mod in mods: mod.show_viewport = False
        bpy.context.view_layer.update()
        posed, control_faces = snapshot(body)
        assert control_faces == polys, "No index-preserving posed control surface"
    finally:
        for mod in mods: mod.show_viewport = True
        bpy.context.view_layer.update()
old_skin, control_skin = BVHTree.FromPolygons(evp,evf), BVHTree.FromPolygons(posed,polys)
op, of = [], []
for obj in scene.objects:
    nm = obj.name.lower()
    if obj.type == "MESH" and nm.startswith("sm_eye") and not any(t in nm for t in ("lid","socket","lash","tear","brow")):
        pts, faces = snapshot(obj)
        of.extend(tuple(len(op)+i for i in f) for f in faces)
        op.extend(pts)
assert of, "Original companion optics not found"
optics = BVHTree.FromPolygons(op,of)
baseline = {s: scan(old_skin,s,views["front"],details=True) for s in (1,-1)}
bm = bmesh.new()
bm.from_mesh(src)
bm.faces.ensure_lookup_table()
ids = bm.verts.layers.int.new("Tarin_Orbit_Source")
for v in bm.verts: v[ids] = v.index+1
uvs = list(bm.loops.layers.uv.values())
src.calc_loop_triangles()
tri_by_face = {}
for tri in src.loop_triangles: tri_by_face.setdefault(tri.polygon_index,[]).append(tri)
patches, samples, report = set(), {}, {}
n = 48
uniform = [i/n for i in range(n)]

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

def bridge(a, b, ta, tb, out):
    i = j = 0
    while i < len(a) or j < len(b):
        u, v = (ta[i+1] if i<len(a) else 2), (tb[j+1] if j<len(b) else 2)
        aa, bb = a[i%len(a)], b[j%len(b)]
        ia, jb = u<=v+.006, v<=u+.006
        verts = [aa]+([a[(i+1)%len(a)]] if ia else [])+([b[(j+1)%len(b)]] if jb else [])+[bb]
        out.append(bm.faces.new(verts))
        i, j = i+ia, j+jb

def depth(p):
    hit = optics.ray_cast(Vector((p.x,-.30,p.z)),front,.39)[0]
    return hit.y if hit is not None else None

for side, expected, counts, means in ((1,400,[32,34],(-.056611,-.044347)),(-1,409,[32,32],(-.056629,-.045014))):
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
    assert len(patch)==expected and len(verts)-len(edges)+len(patch)==0 and len(follow)==len(set(follow.values()))==len(border), f"Checkpoint annulus mismatch: {side}, {len(patch)}"
    cycles = []
    while follow:
        first = next(iter(follow))
        ring, v = [first], follow.pop(first)
        while v != first: ring.append(v); v = follow.pop(v)
        cycles.append(ring)
    avg = lambda ring: sum(posed[v[ids]-1].y for v in ring)/len(ring)
    cycles.sort(key=avg)
    assert sorted(map(len,cycles))==counts and all(abs(avg(r)-y)<.0008 for r,y in zip(cycles,means)), f"Checkpoint frontier mismatch: {side}"
    outer, inner = cycles[0], cycles[1][::-1]
    xmin,xmax = baseline[side]["span"]
    cx,w,z0 = clamp((xmin+xmax)/2,.0314,.0326),clamp((xmax-xmin)/2+.00015,.0125,.0133),1.65476
    chart = lambda p: math.atan2((p.z-z0-.00065*(side*p.x-cx)/w)/.0048,(side*p.x-cx)/w)
    winding = 1 if sum(math.remainder(chart(posed[b[ids]-1])-chart(posed[a[ids]-1]),math.tau) for a,b in zip(outer,outer[1:]+outer[:1]))>0 else -1
    outer, ot = loop_phases(outer,chart,winding)
    inner, it = loop_phases(inner,chart,winding)
    patches.update(patch)
    samples[side] = {"outer":outer,"inner":inner,"ot":ot,"it":it,"winding":winding,"cx":cx,"w":w,"z":z0,"tris":[tri for f in patch for tri in tri_by_face[f.index]],"edges":edges,"verts":verts}
    report[side] = {"cut_faces":len(patch),"cut_vertices":len(verts),"boundary_vertices":[len(r) for r in cycles],"boundary_mean_y_m":[round(avg(r),6) for r in cycles],"old_front_mm2":baseline[side]["area_mm2"]}

seams, at_vertex = {}, {}
for f in patches:
    for e in f.edges:
        retained = [g for g in e.link_faces if g not in patches]
        if retained:
            data = {l.vert:[l[u].uv.copy() for u in uvs] for l in retained[0].loops if l.vert in e.verts}
            seams[frozenset(e.verts)] = data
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
        return tri,(1-t-k,t,k)
    def almond(a):
        s,c = math.sin(a),math.cos(a)
        return Vector((side*(d["cx"]+d["w"]*c),0,d["z"]+.00065*c+s*(.00498 if s>=0 else .00439)*(.84+.16*abs(s))))
    rings, faces, rolls = [[] for _ in range(8)],[],[]
    for t in uniform:
        a = t*math.tau*d["winding"]
        rim = almond(a)
        tangent = almond(a+.001)-almond(a-.001)
        normal = Vector((tangent.z,0,-tangent.x)).normalized()
        if normal.dot(rim-Vector((side*d["cx"],0,d["z"])))<0: normal.negate()
        o,h = anchor(d["outer"],d["ot"],t),anchor(d["inner"],d["it"],t)
        g = depth(rim)
        if g is None:
            rim.x = side*d["cx"]+(rim.x-side*d["cx"])*.978
            g = depth(rim)
        if g is None: g = optics.find_nearest(Vector((rim.x,-.061,rim.z)))[0].y
        rim.y = g-.00022
        s = math.sin(a)
        taper = .37+.63*abs(s)**.65
        roll = taper*(.00148 if s>=0 else .00083)
        rolls.append(roll)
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
            yy = depth(p)
            p.y = max(rim.y+bump,yy+.00012 if yy is not None else rim.y+bump)
        drop = wet[1].lerp(h,.57)
        yy = depth(drop)
        if yy is not None: drop.y = max(drop.y,yy+.00105)
        for row,p in zip(rings,[blend,crease,crest,wide,rim,*wet,drop]):
            yy = depth(p) if row is rings[0] or row is rings[1] else None
            if yy is not None: p.y = min(p.y,yy-.00026)
            local = inv@p
            v = bm.verts.new(local)
            row.append(v); wanted[v] = local; transfer[v] = match(p)
    loops, phases = [d["outer"],*rings,d["inner"]],[d["ot"],*[uniform+[1.]]*len(rings),d["it"]]
    for a,b,ta,tb in zip(loops,loops[1:],phases,phases[1:]): bridge(a,b,ta,tb,faces)
    for f in faces:
        tri,_ = match(sum((world@v.co if not v[ids] else posed[v[ids]-1] for v in f.verts),Vector())/len(f.verts))
        f.material_index, f.smooth = src.polygons[tri.polygon_index].material_index, True
        for l in f.loops:
            if l.vert in transfer:
                tri,ws = transfer[l.vert]
                for uv in uvs: l[uv].uv = sum((src.uv_layers[uv.name].data[i].uv*w for i,w in zip(tri.loops,ws)),Vector((0,0)))
            else:
                data = seams.get(frozenset(l.edge.verts)) or seams.get(frozenset(l.link_loop_prev.edge.verts)) or at_vertex
                for uv,val in zip(uvs,data[l.vert]): l[uv].uv = val
    report[side].update(new_vertices=sum(map(len,rings)),new_faces=len(faces),upper_lower_roll_mm=[round(1000*rolls[i],2) for i in ((12,36) if d["winding"]>0 else (36,12))])
```
