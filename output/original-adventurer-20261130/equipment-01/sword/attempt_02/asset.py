from array import array

# Cinder Span sword | metres | broad faces +/-Y | grip pivot at the origin.
asset = bpy.data.collections.new("COL_Tarin_HookedSword")
col_export.children.link(asset)
root = bpy.data.objects.new("ROOT_Tarin_HookedSword", None)
asset.objects.link(root)
root.empty_display_type = 'PLAIN_AXES'
root.empty_display_size = .023
root["asset"] = "Tarin Vey | Cinder Span Warden"
root["attachment"] = "Rigid accessory; grip at origin, blade along +Z"
root["fit_scope"] = "Standalone prop; carrier and animated clearance require the assembled character"

parts, charts = {}, {}
PFX = "SM_Acc_Tarin_HookedSword"
TAU = 2 * math.pi

def stage(part, vertices, faces):
    pv, pf = parts.setdefault(part, ([], []))
    offset = len(pv)
    pv.extend(vertices)
    for ids, uvs, label, finish, smooth in faces:
        key = (part, label)
        box = charts.setdefault(key, [finish, math.inf, math.inf, -math.inf, -math.inf])
        assert box[0] == finish
        for u, v in uvs:
            box[1], box[2] = min(box[1], u), min(box[2], v)
            box[3], box[4] = max(box[3], u), max(box[4], v)
        pf.append((tuple(i + offset for i in ids), uvs, key, finish, smooth))

def cap_uv(points):
    p = points[0]
    u = (points[1] - p).normalized()
    n = max((u.cross(q - p) for q in points[2:]), key=lambda t: t.length_squared).normalized()
    v = n.cross(u)
    return [(u.dot(q - p), v.dot(q - p)) for q in points]

def loft(part, label, rings, finish, caps=None, smooth=True):
    rings = [[Vector(p) for p in ring] for ring in rings]
    n, m = len(rings[0]), len(rings)
    u, v = [0.], [0.]
    for j in range(n):
        u.append(u[-1] + sum((r[(j+1) % n] - r[j]).length for r in rings) / m)
    for a, b in zip(rings, rings[1:]):
        v.append(v[-1] + sum((p-q).length for p, q in zip(a, b)) / n)
    faces = []
    style = finish if callable(finish) else lambda i, j: finish
    for i in range(m-1):
        for j in range(n):
            k = (j+1) % n
            ids = (i*n+j, i*n+k, (i+1)*n+k, (i+1)*n+j)
            uv = [(u[j], v[i]), (u[j+1], v[i]), (u[j+1], v[i+1]), (u[j], v[i+1])]
            f = style(i, j)
            faces.append((ids, uv, label + "_Strip_" + f, f, smooth))
    c = caps or (style(0, 0), style(m-2, 0))
    for i, side, f in [(0, "Start", c[0]), (m-1, "End", c[1])]:
        faces.append((tuple(i*n+j for j in range(n)), cap_uv(rings[i]), label+"_"+side, f, False))
    stage(part, [p for r in rings for p in r], faces)

def turn(part, label, profile, finish, n=20, caps=None):
    angles = [TAU * (j/n + .25) for j in range(n)]
    rings = [[(rx*math.cos(a), ry*math.sin(a), z) for a in angles] for z, rx, ry in profile]
    loft(part, label, rings, finish, caps)

def sample_path(knots, count):
    pts = [Vector(k) for k in knots]
    out = []
    for i in range(len(pts)-1):
        a, b, c, d = pts[max(0, i-1)], pts[i], pts[i+1], pts[min(i+2, len(pts)-1)]
        for j in range(count):
            t = j / count
            out.append(.5 * (2*b + (c-a)*t + (2*a-5*b+4*c-d)*t*t + (3*b-a-3*c+d)*t*t*t))
    return out + [pts[-1]]

CHAMFER = [(-.69,-1),(.69,-1),(.94,-.74),(1,-.41),(1,.41),(.94,.74),
           (.69,1),(-.69,1),(-.94,.74),(-1,.41),(-1,-.41),(-.94,-.74)]

def sweep_xz(part, label, knots, y, finish, steps=3):
    rows = sample_path(knots, steps)
    rings = []
    for i, (x, z, width, depth) in enumerate(rows):
        a, b = rows[max(0, i-1)], rows[min(len(rows)-1, i+1)]
        dx, dz = b[0]-a[0], b[1]-a[1]
        l = math.hypot(dx, dz)
        rings.append([(x-dz/l*w*width, y+d*depth, z+dx/l*w*width) for w, d in CHAMFER])
    loft(part, label, rings, finish)

# Section stations: Z, cutting edge X, spine X, half thickness, fuller depth/width control.
stations = [
    (.077,-.0180,.0190,.0048,0), (.091,-.0210,.0220,.0053,0),
    (.105,-.0265,.0300,.0055,0), (.125,-.0355,.0350,.0055,0),
    (.144,-.0398,.0345,.00535,.24), (.172,-.0415,.0340,.00515,.80),
    (.216,-.0432,.0330,.00495,1), (.283,-.0460,.0318,.00470,1),
    (.348,-.0458,.0298,.00445,.92), (.385,-.0442,.0280,.00420,.56),
    (.412,-.0414,.0260,.00395,0), (.432,-.0380,.0230,.00365,0),
    (.459,-.0324,.0050,.00285,0), (.485,-.0258,-.0100,.00180,0),
    (.501,-.0212,-.0163,.00078,0)]
blade = []
for z, edge, spine, h, g in stations:
    c = .633 + .031 * g
    w = .018 + .088 * g
    section = [(0,.082), (.275,1), (c-w,1), (c-.49*w,1-.35*g),
               (c+.51*w,1-.35*g), (c+w,1), (.921,1), (1,.60)]
    half = [(edge+(spine-edge)*u, -h*d, z) for u, d in section]
    blade.extend(half + [(x,-y,z) for x,y,z in reversed(half)])
point = len(blade)
blade.append((-.0190, 0., .508))
faces = [(tuple(range(16)), [(x,y) for x,y,z in blade[:16]], "SeatedHeel", "socket", False)]
for i in range(len(stations)):
    for j in range(16):
        k = (j+1) % 16
        ids = [16*i+j, 16*i+k]
        ids += [point] if i == len(stations)-1 else [16*(i+1)+k, 16*(i+1)+j]
        if j in (7, 15):
            side = "SpineLand" if j == 7 else "EdgeLand"
            f = "socket" if j == 7 else "edge"
            uv = [(blade[a][1], blade[a][2]) for a in ids]
        else:
            back = j >= 8
            strip = 14-j if back else j
            side = "Back_" if back else "Front_"
            g = stations[i][4]
            ng = stations[min(i+1, len(stations)-1)][4]
            f = ("edge" if strip == 0 and i >= 2 else "heel" if strip == 0
                 else "clip" if strip == 6 and i >= 11 else "heel" if strip == 6
                 else "fuller" if strip == 3 and g+ng > .30 else "flat")
            side += f
            uv = [((-1 if back else 1)*blade[a][0], blade[a][2]) for a in ids]
        faces.append((tuple(ids), uv, side, f, False))
stage(PFX, blade, faces)

# The rising hook and short thumb-side counterlug are one continuous closed loft.
sweep_xz(PFX+"_CrescentGuard", "HookAndCounterlug", [
    (-.058,.137,.0010,.0017), (-.068,.131,.0036,.0039),
    (-.076,.117,.0065,.0060), (-.077,.103,.0077,.0074),
    (-.069,.089,.0091,.0086), (-.054,.076,.0104,.0099),
    (-.035,.070,.0114,.0108), (-.013,.071,.0125,.0115),
    (.009,.073,.0121,.0116), (.029,.075,.0090,.0096),
    (.044,.080,.0069,.0075), (.051,.090,.0040,.0054),
    (.049,.098,.0011,.0020)], 0.,
    lambda i,j: "guard" if j in (0,6) else "heel", steps=3)

turn(PFX+"_GuardSeat", "Socket", [
    (.045,.0126,.0107), (.048,.0143,.0116), (.051,.0144,.0118),
    (.053,.0145,.0118), (.056,.0137,.0111), (.061,.0131,.0109),
    (.067,.0155,.0112), (.081,.0174,.0111), (.086,.0162,.0090)],
    lambda i,j: "copper_rim" if i == 2 else "heel" if i in (0,3,7) else "socket", n=16)
turn(PFX+"_Pommel", "StakeCap", [
    (-.082,.0104,.0084), (-.080,.0131,.0102), (-.075,.0151,.0118),
    (-.065,.0154,.0117), (-.061,.0145,.0110), (-.058,.0138,.0104),
    (-.056,.0139,.0106), (-.053,.0148,.0112), (-.047,.0132,.0104)],
    lambda i,j: "copper_rim" if i == 5 else "heel" if i in (0,1,6,7) else "socket", n=16)

# An oval leather bed, with two low, rounded tapes alternating over and under.
grip = [(-.052,.0139,.0110), (-.041,.0135,.0104), (-.023,.0124,.00955),
        (0.,.01195,.0093), (.022,.0120,.0095), (.041,.0126,.0102), (.052,.0132,.0107)]
turn(PFX+"_LeatherBed", "OvalGrip", grip, "leather", n=24)

def grip_radii(z):
    for a,b in zip(grip, grip[1:]):
        if z <= b[0]:
            t = max(0., (z-a[0])/(b[0]-a[0]))
            return (a[1]+t*(b[1]-a[1]), a[2]+t*(b[2]-a[2]))
    return grip[-1][1:]

tape_section = [(.71,-.00085),(1,-.00044),(.94,.00023),(.60,.00070),
                (0,.00087),(-.60,.00070),(-.94,.00023),(-1,-.00044),(-.71,-.00085)]
for hand, phase, label, finish in [(1,.98,"RightHandTape","braid_ash"), (-1,-.12,"LeftHandTape","braid_warm")]:
    centers, normals, lifts = [], [], []
    for i in range(79):
        t = i/78
        z = -.0515+.103*t
        q = TAU*2.22*t
        a = hand*q+phase
        rx, ry = grip_radii(z)
        ca, sa = math.cos(a), math.sin(a)
        centers.append(Vector((rx*ca,ry*sa,z)))
        normals.append(Vector((ca/rx,sa/ry,0.)).normalized())
        hide_end = min(1., 22*t, 22*(1-t))
        lifts.append(.00055+.00172*hide_end*max(0., hand*math.cos(q+.55))**10)
    rings = []
    for i,p in enumerate(centers):
        tangent = (centers[min(78,i+1)]-centers[max(0,i-1)]).normalized()
        across = tangent.cross(normals[i]).normalized()
        up = across.cross(tangent).normalized()
        rings.append([p+across*(.00295*w)+up*(lifts[i]+d) for w,d in tape_section])
    loft(PFX+"_InterlacedGraphiteBraid", label, rings, finish)

# Two struck medallion faces. The copper arch and deck stand proud of a dark field.
badge_z = .0725
coin = [(math.cos(TAU*j/28),math.sin(TAU*j/28)) for j in range(28)]
keystone = [(-.80,.43),(-.46,.86),(.46,.86),(.80,.43),(.49,-.44),(0.,-.86),(-.49,-.44)]

def badge_plate(part, label, outline, rings, sign, z, finish, caps):
    loft(part, label, [[(r*x, sign*y, z+r*w) for x,w in outline] for r,y in rings], finish, caps)

for sign, face in [(-1,"Front"), (1,"Back")]:
    med = PFX+"_CopperMedallion"
    badge_plate(med, face, coin, [(.0125,.0086),(.0146,.0105),(.0156,.0119),
        (.0156,.0129),(.01455,.01425),(.01275,.01425),(.0118,.0126)], sign, badge_z,
        lambda i,j: "copper_rim" if 2 <= i <= 4 else "copper_recess", ("copper_recess","copper_field"))
    crest = PFX+"_BridgeArchDevice"
    arch = [(-.0091,-.0059),(-.0083,-.0017),(-.0053,.0027),(-.0027,.0051),
            (0.,.00645),(.0027,.0051),(.0053,.0027),(.0083,-.0017),(.0091,-.0059)]
    sweep_xz(crest, face+"_Span", [(x,badge_z+z,.00092,.0010) for x,z in arch],
             sign*.0131, "copper_rim", steps=2)
    sweep_xz(crest, face+"_Deck", [(-.0101,badge_z-.0060,.00043,.00066),
             (-.0087,badge_z-.0060,.00069,.00088),(.0087,badge_z-.0060,.00069,.00088),
             (.0101,badge_z-.0060,.00043,.00066)], sign*.0130, "copper_rim", steps=1)
    badge_plate(med, face+"_KeystoneBezel", keystone, [(.00355,.01226),(.00380,.01335),
        (.00344,.01420)], sign, badge_z-.0008, "copper_rim", ("copper_recess","copper_recess"))
    badge_plate(PFX+"_BottleGreenCeramic", face, keystone, [(.00305,.01398),(.00312,.01434),
        (.00249,.01528),(.00180,.01550)], sign, badge_z-.0008, "ceramic", ("ceramic","ceramic"))

# Global metric UV atlas: blade face projections, developed loft strips, planar caps.
# Chart-local color, metallic/roughness and micro normals share this same UV layout.
W, H, D, PAD = 1024, 512, 960., 4
layout, skyline = {}, [0]*W
def chart_size(box):
    _, x0, y0, x1, y1 = box
    return (math.ceil((x1-x0)*D)+1, math.ceil((y1-y0)*D)+1)

for key, box in sorted(charts.items(), key=lambda item: chart_size(item[1])[::-1], reverse=True):
    iw, ih = chart_size(box)
    w, h = iw+2*PAD, ih+2*PAD
    y, x = min((max(skyline[i:i+w]), i) for i in range(W-w+1))
    assert y+h <= H, ("Atlas overflow", key)
    skyline[x:x+w] = [y+h]*w
    layout[key] = x, y, iw, ih

# finish : material family, sRGB swatch, perceptual roughness, metallic
finishes = {
    "flat":           ("Iron","596571",.43,.89),
    "fuller":         ("Iron","424C56",.54,.83),
    "socket":         ("Iron","363D45",.52,.87),
    "guard":          ("Iron","424950",.47,.87),
    "heel":           ("Iron","606972",.39,.88),
    "clip":           ("Iron","717C85",.37,.91),
    "edge":           ("Steel","A8B5BD",.27,.96),
    "copper_rim":     ("Copper","B8835C",.33,.88),
    "copper_field":   ("Copper","654738",.54,.70),
    "copper_recess":  ("Copper","755440",.49,.76),
    "leather":        ("Leather","29262B",.72,0.),
    "braid_ash":      ("Leather","4A474D",.50,0.),
    "braid_warm":     ("Leather","494044",.52,0.),
    "ceramic":        ("Ceramic","285848",.28,0.),
}
def rgb(h):
    return tuple(int(h[i:i+2],16)/255. for i in (0,2,4))

def clamp(x, lo=0., hi=1.):
    return max(lo,min(x,hi))

color = array('f',[.25,.25,.25,1.])*(W*H)
orm = array('f',[1.,.5,0.,1.])*(W*H)
normal = array('f',[.5,.5,1.,1.])*(W*H)
patina = rgb("6B8677")
for key,(x,y,iw,ih) in layout.items():
    finish = charts[key][0]
    family, swatch, rough, metal = finishes[finish]
    cr,cg,cb = rgb(swatch)
    braid = finish.startswith("braid")
    for iy in range(-PAD,ih+PAD):
        v = clamp(iy,0,ih-1)
        for ix in range(-PAD,iw+PAD):
            u = clamp(ix,0,iw-1)
            noise = (((int(u+17*x)*73856093) ^ (int(v+11*y)*19349663)) & 1023)/1023.-.5
            a = .145*u+.092*v+.83*math.sin(.137*v)
            b = .34*u-.31*v
            mottling = math.sin(.19*u+.057*v)+.56*math.sin(.081*u-.118*v+1.8)
            streak = math.sin(1.78*u+.013*v+.38*math.sin(.07*v))
            amp = 1.+.050*mottling+.032*noise
            r, m, pat = rough+.025*mottling+.021*noise, metal, 0.
            nx, ny = .012*math.cos(a), .010*math.cos(b)
            if family in ("Iron","Steel"):
                amp += .017*streak
                r += .018*streak
                nx += .021*math.cos(1.78*u+.013*v)
            elif family == "Copper":
                threshold = 1.11 if finish == "copper_rim" else .32
                pat = clamp((mottling+.23*noise-threshold)*.50,0.,.59)
                r += .13*pat
                m -= .41*pat
                nx *= 2.5
                ny *= 2.5
            elif family == "Leather":
                crest = max(0.0, math.sin(math.pi * u / max(1, iw - 1))) ** 0.72 if braid else 0.
                amp *= (.77+.31*crest) if braid else 1.
                amp += .040*math.sin(a)+.035*noise
                r += .16*(1.-crest) if braid else 0.
                nx += .084*math.cos(a)+.030*math.cos(b)
                ny += .054*math.cos(a)-.024*math.cos(b)
            shift = ((x+PAD+ix)+(y+PAD+iy)*W)*4
            color[shift]   = clamp(cr*amp*(1.-pat)+patina[0]*pat)
            color[shift+1] = clamp(cg*amp*(1.-pat)+patina[1]*pat)
            color[shift+2] = clamp(cb*amp*(1.-pat)+patina[2]*pat)
            orm[shift+1], orm[shift+2] = clamp(r,.16,.87), m
            normal[shift], normal[shift+1] = .5+.5*nx, .5+.5*ny
            normal[shift+2] = .5+.5*math.sqrt(max(0.,1.-nx*nx-ny*ny))

def packed_map(label, data, color_space):
    img = bpy.data.images.new("TEX_Tarin_HookedSword_"+label, width=W, height=H, alpha=False)
    img.colorspace_settings.name = color_space
    img.pixels.foreach_set(data)
    img.update()
    img.pack()
    return img

albedo = packed_map("BaseColor", color, "sRGB")
surface = packed_map("MetallicRoughness", orm, "Non-Color")
micro = packed_map("MicroNormal", normal, "Non-Color")
del color, orm, normal

def linear(s):
    return s/12.92 if s <= .04045 else ((s+.055)/1.055)**2.4

materials = {}
for family, title, swatch, rough, metal in [
    ("Iron","OxidizedIron","424950",.46,.87), ("Steel","GrazingBevel","A8B5BD",.27,.96),
    ("Copper","AntiquedCopper","9F7455",.41,.83), ("Leather","GraphiteLeather","39353A",.59,0.),
    ("Ceramic","BottleGreenCeramic","285848",.28,0.)]:
    mat = bpy.data.materials.new("MAT_TarinSword_"+title)
    mat.use_nodes = True
    rgba = tuple(linear(s) for s in rgb(swatch))+(1.,)
    mat.diffuse_color, mat.roughness, mat.metallic = rgba, rough, metal
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bs = next(n for n in nodes if n.type == 'BSDF_PRINCIPLED')
    bs.location = (265,120)
    bs.inputs["Base Color"].default_value = rgba
    bs.inputs["Roughness"].default_value = rough
    bs.inputs["Metallic"].default_value = metal
    uvn = nodes.new("ShaderNodeUVMap")
    uvn.uv_map, uvn.location = "UV_Atlas", (-830,80)
    maps = []
    for i,img in enumerate((albedo,surface,micro)):
        n = nodes.new("ShaderNodeTexImage")
        n.image, n.label, n.extension = img, img.name, 'EXTEND'
        n.location = (-585,300-i*275)
        links.new(uvn.outputs["UV"],n.inputs["Vector"])
        maps.append(n)
    links.new(maps[0].outputs["Color"],bs.inputs["Base Color"])
    split = nodes.new("ShaderNodeSeparateColor")
    split.mode, split.location = 'RGB', (-285,15)
    links.new(maps[1].outputs["Color"],split.inputs["Color"])
    links.new(split.outputs["Green"],bs.inputs["Roughness"])
    links.new(split.outputs["Blue"],bs.inputs["Metallic"])
    nm = nodes.new("ShaderNodeNormalMap")
    nm.uv_map, nm.location = "UV_Atlas", (-285,-230)
    nm.inputs["Strength"].default_value = .72
    links.new(maps[2].outputs["Color"],nm.inputs["Color"])
    links.new(nm.outputs["Normal"],bs.inputs["Normal"])
    next(n for n in nodes if n.type == 'OUTPUT_MATERIAL').location = (600,120)
    materials[family] = mat

triangles = 0
all_z = []
for name,(vertices,faces) in parts.items():
    mesh = bpy.data.meshes.new(name+"_Mesh")
    mesh.from_pydata(vertices, [], [f[0] for f in faces])
    mesh.update()
    assert not mesh.validate(), name
    obj = bpy.data.objects.new(name, mesh)
    asset.objects.link(obj)
    obj.parent = root
    families = list(dict.fromkeys(finishes[f[3]][0] for f in faces))
    for family in families:
        mesh.materials.append(materials[family])
    uv = mesh.uv_layers.new(name="UV_Atlas")
    edge_uv = {}
    seams = set()
    for p,(ids,coords,key,f,smooth) in zip(mesh.polygons,faces):
        p.use_smooth = smooth
        p.material_index = families.index(finishes[f][0])
        x,y,_,_ = layout[key]
        _,u0,v0,_,_ = charts[key]
        tex = [((x+PAD+.5+(u-u0)*D)/W,(y+PAD+.5+(v-v0)*D)/H) for u,v in coords]
        assert abs(sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(tex,tex[1:]+tex[:1]))) > 1e-12, (name,key)
        for j,li in enumerate(p.loop_indices):
            uv.data[li].uv = tex[j]
            k = (j+1) % len(ids)
            edge = tuple(sorted((ids[j],ids[k])))
            sig = (key,tex[j],tex[k]) if ids[j] < ids[k] else (key,tex[k],tex[j])
            if edge_uv.setdefault(edge,sig) != sig:
                seams.add(edge)
    for e in mesh.edges:
        e.use_seam = tuple(sorted(e.vertices)) in seams
    bm = bmesh.new()
    bm.from_mesh(mesh)
    assert all(e.is_manifold for e in bm.edges), name
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    assert bm.calc_volume(signed=True) > 0 and all(f.calc_area() > 1e-12 for f in bm.faces), name
    for e in bm.edges:
        if e.calc_face_angle(0.) > math.radians(56) or e.link_faces[0].smooth != e.link_faces[1].smooth:
            e.smooth = False
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    mesh.calc_loop_triangles()
    triangles += len(mesh.loop_triangles)
    all_z.extend(v.co.z for v in mesh.vertices)
    if name.endswith("_CrescentGuard"):
        weighted = obj.modifiers.new("Guard | broad-face normals", 'WEIGHTED_NORMAL')
        weighted.keep_sharp, weighted.weight = True, 24

LANDMARKS = {
    "grip_pivot_m": [0.,0.,0.],
    "guard_center_m": [0.,0.,.073],
    "blade_tip_m": [-.019,0.,round(max(all_z),5)],
    "pommel_bottom_z_m": round(min(all_z),5),
    "overall_length_z_m": round(max(all_z)-min(all_z),5),
    "mesh_count": len(parts),
    "triangles_source": triangles,
    "uv_atlas": {"size_px":[W,H], "islands":len(charts), "nominal_px_per_m":D},
    "review_directions": {"broad":[0,-1,0], "narrow":[1,0,0], "oblique":[.63,-1,.21]},
}
root["LANDMARKS"] = json.dumps(LANDMARKS)
print("Tarin HookedSword LANDMARKS", root["LANDMARKS"])