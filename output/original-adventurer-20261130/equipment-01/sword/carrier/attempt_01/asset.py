# Tarin Vey / ckpt_128. Metres, +Z up, -Y front.
# The reference informs layer readability and finish only; the fit is Tarin's.
sword = Matrix((
    (-0.8571673035621643, 0.03084680810570717, 0.5141134858131409, -0.17499999701976776),
    (1.524361192828394e-09, 0.9982048273086548, -0.05989228934049606, 0.17856308817863464),
    (-0.515038013458252, -0.05133771151304245, -0.8556286096572876, 1.472000002861023),
    (0.0, 0.0, 0.0, 1.0),
))
inverse = sword.inverted()
rests = [
    ("Upper", .240, (-.044495537877082825, .03269554302096367, -.004886582028120756, .004886551760137081),
     (-.01525641605257988, .1302153766155243, 1.2546967267990112),
     (-.04210363328456879, .9740736484527588, -.22227855026721954),
     (.43905821442604065, 0, .8984586596488953),
     [(-.0152564,.1318154,1.2546967), (-.0178862,.1346378,1.2559819),
      (-.020516,.1364824,1.257267), (-.0231459,.1394443,1.2585521),
      (-.0257757,.1422135,1.2598373), (-.0284055,.1447466,1.2611225),
      (-.0310353,.1470164,1.2624075), (-.0336651,.1490136,1.2636926),
      (-.0362949,.1507475,1.2649778), (-.0389247,.1522453,1.266263),
      (-.0415546,.1535504,1.2675481), (-.0441844,.1547192,1.2688332),
      (-.04681418091058731,.1558174192905426,1.2701183557510376)]),
    ("Lower", .387, (-.044416189193725586, .02824326418340206, -.004233800806105137, .00423378124833107),
     (-.012392707169055939, .1264973282814026, 1.1745020151138306),
     (-.15503467619419098, .9875235557556152, .027597466483712196),
     (-.559623658657074, 0, -.8287469148635864),
     [(-.0123927,.1280973,1.174502), (-.0088054,.1292966,1.1720797),
      (-.0052181,.1320253,1.1696572), (-.0016308,.1346176,1.1672349),
      (.0019565,.1370173,1.1648126), (.0055438,.1391808,1.1623902),
      (.009131,.1410811,1.1599678), (.0127183,.1427088,1.1575454),
      (.0163056,.1440731,1.155123), (.0198929,.1452014,1.1527007),
      (.0234802,.1461369,1.1502783), (.0270675,.1469362,1.1478559),
      (.030654804781079292,.1476648598909378,1.1454335451126099)]),
]

carrier = bpy.data.collections.new("COL_Tarin_SwordCarrier")
col_export.children.link(carrier)
root = bpy.data.objects.new("EMPTY_Tarin_SwordCarrier", None)
carrier.objects.link(root)
root.location = (Vector(rests[0][3]) + Vector(rests[1][3])) * .5
root.empty_display_type = 'PLAIN_AXES'
root.empty_display_size = .022
root["Fit checkpoint"] = "ckpt_128"
root["UV layout"] = "Metric UV0; copper stud instances intentionally share a chart"
root["SurfaceMask"] = "R: burnish; G: oxidation or sheltered wear"

pi = math.pi
density = 3.5
assignments = []

def rounded(x0, x1, y0, y1, radius, steps=4, split=False):
    outline = [((x0+x1)*.5, y0)] if split else []
    centers = ((x1-radius,y0+radius), (x1-radius,y1-radius),
               (x0+radius,y1-radius), (x0+radius,y0+radius))
    for k, (x, y) in enumerate(centers):
        for j in range(steps+1):
            a = (k-1+j/steps)*pi/2
            outline.append((x+radius*math.cos(a), y+radius*math.sin(a)))
    return outline

def loft(buf, rings, origin, masks, closed=False, caps=None, reference=None):
    # Metric strip chart. Seam starts under the mount or at an inner leather return.
    verts, faces, charts, colors = buf
    start, rows, count = len(verts), len(rings), len(rings[0])
    ref = rings[0] if reference is None else reference
    u, v = [0.0], [0.0]
    for j in range(count):
        u.append(u[-1] + (ref[(j+1)%count]-ref[j]).length)
    for i in range(rows if closed else rows-1):
        v.append(v[-1] + sum((a-b).length for a,b in zip(rings[i],rings[(i+1)%rows]))/count)
    for ring, (r, g) in zip(rings, masks):
        verts.extend(ring)
        colors.extend([(r,g,0.0,1.0)]*count)

    def face(ids, points, offset):
        faces.append([start+i for i in ids])
        charts.append([(offset[0]+x*density, offset[1]+y*density) for x,y in points])

    for i in range(len(v)-1):
        ni = (i+1)%rows
        for j in range(count):
            nj = (j+1)%count
            face((i*count+j, i*count+nj, ni*count+nj, ni*count+j),
                 ((u[j],v[i]),(u[j+1],v[i]),(u[j+1],v[i+1]),(u[j],v[i+1])), origin)
    if not closed:
        for row, (outline, offset) in zip((0,rows-1),caps):
            face(range(row*count,(row+1)*count), outline, offset)

def blank():
    return [], [], [], []

def mesh(name, buf, pivot, finish):
    verts, faces, charts, colors = buf
    me = bpy.data.meshes.new(name)
    me.from_pydata([v-pivot for v in verts], [], faces)
    me.update()
    uv = me.uv_layers.new(name="UV0")
    for p, chart in zip(me.polygons, charts):
        p.use_smooth = len(p.vertices) == 4
        for j, xy in zip(p.loop_indices, chart):
            uv.data[j].uv = xy
    mask = me.color_attributes.new(name="SurfaceMask", type='FLOAT_COLOR', domain='POINT')
    for slot, rgba in zip(mask.data, colors):
        slot.color = rgba
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    assert all(e.is_manifold for e in bm.edges) and bm.calc_volume(signed=True) > 0
    assert all(f.calc_area() > 1e-13 for f in bm.faces)
    for e in bm.edges:
        if e.calc_face_angle() > 1.02:
            e.smooth = False
    bm.to_mesh(me)
    bm.free()
    uv = me.uv_layers["UV0"].data
    edge_charts = {}
    for p in me.polygons:
        ids = list(p.loop_indices)
        xy = [tuple(uv[j].uv) for j in ids]
        pairs = list(zip(xy, xy[1:]+xy[:1]))
        assert abs(sum(a[0]*b[1]-a[1]*b[0] for a,b in pairs)) > 1e-10
        for j, (a,b) in zip(ids, pairs):
            eid = me.loops[j].edge_index
            key = tuple(sorted((a,b)))
            if eid in edge_charts and edge_charts[eid] != key:
                me.edges[eid].use_seam = True
            edge_charts[eid] = key
    me.update()
    assignments.append((me, finish))
    return me

def place(name, me, pivot, normals=True):
    ob = bpy.data.objects.new(name, me)
    carrier.objects.link(ob)
    ob.parent = root
    ob.location = pivot-root.location
    if normals:
        wn = ob.modifiers.new("Rolled edges / stable flats", 'WEIGHTED_NORMAL')
        wn.keep_sharp = True
        wn.weight = 28
    return ob

def make(prefix, suffix, buf, pivot, finish, normals=True):
    name = prefix + "_" + suffix
    return place(name, mesh(name, buf, pivot, finish), pivot, normals)

def stitch(buf, center, along, normal, chart):
    along = along.normalized()
    side = normal.cross(along).normalized()
    pts, rings = [], []
    for t in (0, .24, .5, .76, 1):
        pts.append(center+along*((t-.5)*.00117)+normal*(.000265*math.sin(pi*t)-.000135))
    polygon = [(.00012*math.cos(j*2*pi/5), .00012*math.sin(j*2*pi/5)) for j in range(5)]
    for i, p in enumerate(pts):
        tangent = (pts[min(4,i+1)]-pts[max(0,i-1)]).normalized()
        rise = tangent.cross(side).normalized()
        rings.append([p+side*x+rise*y for x,y in polygon])
    u,v = chart
    loft(buf, rings, chart, [(.25,.0)]*5,
         caps=((polygon,(u+.008,v+.003)), (polygon,(u+.012,v+.003))))

# One copper master: recessed upset shank, narrow collar, and a low hammered dome.
zero = Vector((0,0,0))
unit = [(math.cos(j*pi/6), math.sin(j*pi/6)) for j in range(12)]
stud_profile = [
    (.00056,-.00242,.08,.86), (.00068,-.00230,.10,.82), (.00068,-.00027,.12,.83),
    (.00118,-.00022,.15,.88), (.00132,-.00008,.35,.69), (.00132,.00008,.43,.70),
    (.00122,.00019,.48,.78), (.00107,.00021,.24,.94), (.00101,.00038,.50,.40),
    (.00080,.00055,.75,.23), (.00050,.00061,.84,.19),
]
stud_rings = [[Vector((r*x,r*y,z)) for x,y in unit] for r,z,_,_ in stud_profile]
stud_caps = [([(r*x,r*y) for x,y in unit], offset)
             for r,offset in ((stud_profile[0][0],(.090,.622)),(stud_profile[-1][0],(.104,.622)))]
buf = blank()
loft(buf, stud_rings, (.035,.616), [(r,g) for _,_,r,g in stud_profile],
     caps=stud_caps, reference=stud_rings[5])
stud_mesh = mesh("SM_Tarin_SwordCarrier_StudMaster", buf, zero, "copper")

for k, (label, station, bounds, seat, face_normal, width_guide, points) in enumerate(rests):
    prefix = "SM_Tarin_SwordCarrier_" + label
    seat, n, guide = Vector(seat), Vector(face_normal).normalized(), Vector(width_guide).normalized()
    path = [Vector(p) for p in points]
    tip = inverse @ path[-1]
    xmin, xmax, ymin, ymax = bounds
    air, wall, radius, half = .00185, .00265, .00268, .00660

    def aperture(offset):
        d = air+offset
        return rounded(xmin-d,xmax+d,ymin-d,ymax+d,radius+offset,split=True)

    inner = aperture(0)
    for x in (xmin,xmax):
        for y in (ymin,ymax):
            assert all((b[0]-a[0])*(y-a[1])-(b[1]-a[1])*(x-a[0]) > 0
                       for a,b in zip(inner,inner[1:]+inner[:1]))
    profile = rounded(0,wall,-half,half,.00053,steps=2)
    profile = profile[8:]+profile[:8]
    rings = [[sword @ Vector((x,y,station+z)) for x,y in aperture(d)] for d,z in profile]
    buf = blank()
    loft(buf, rings, (.022,.025+.130*k),
         [(.18+.63*(abs(z)/half)**5, .23 if d<.0006 else .06) for d,z in profile],
         closed=True, reference=[Vector((x,y,0)) for x,y in aperture(wall*.5)])
    make(prefix, "Cuff", buf, path[-1], "leather")

    # Use the measured centerline intact. Start square to the harness; blend into the guide.
    tangents = [(path[min(i+1,12)]-path[max(i-1,0)]).normalized() for i in range(13)]
    w = n.cross(tangents[0]).normalized()
    if w.dot(guide) < 0:
        w.negate()
    length_axis = (tangents[0]-n*tangents[0].dot(n)).normalized()
    rings, web_caps = [], []
    ux = .025+.160*k
    for i, (p,t) in enumerate(zip(path,tangents)):
        f = min(1.0, i/5)
        width = w.lerp(guide,f*f*(3-2*f))
        width = (width-t*width.dot(t)).normalized()
        depth = t.cross(width).normalized()
        if depth.dot(n) < 0:
            depth.negate()
        s = i/12
        hw = .00525 + .00031*s - .00038*math.sin(pi*s)**2
        outline = rounded(-hw,hw,-.00120,.00120,.00052,steps=2)
        outline = outline[9:]+outline[:9]
        rings.append([p+width*x+depth*y for x,y in outline])
        if i in (0,12):
            web_caps.append((outline,(ux+.022+.066*s,.540)))
    assert ymin-air-wall < tip.y < ymin-air
    assert max((inverse @ p).y for ring in rings for p in ring) < ymin-air
    assert min((p-seat).dot(n) for p in rings[0]) > .00025
    assert -.00017 < (path[0]-seat).dot(n) < .00223
    buf = blank()
    loft(buf, rings, (ux,.290), [(.29+.15*abs(i-6)/6,.07) for i in range(13)], caps=web_caps)
    make(prefix, "Web", buf, path[0], "leather")

    # The slight cloth seat is confined to the foot lining and its stud shanks.
    def mount(x, y, z):
        return seat + w*x + length_axis*y + n*z

    ychart = .294+.171*k
    for layer, (hw, lo_y, hi_y, lo, hi, roll) in enumerate((
        (.00710,-.00835,.00590,-.00017,.00078,.00028),
        (.00658,-.00768,.00535,.00066,.00223,.00043),
    )):
        outlines, rings = [], []
        for upper in (False,True):
            for j in (range(2,-1,-1) if upper else range(3)):
                a = j*pi/4
                inset = roll*(1-math.sin(a))
                z = hi-roll*(1-math.cos(a)) if upper else lo+roll*(1-math.cos(a))
                outline = rounded(-hw+inset,hw-inset,lo_y+inset,hi_y-inset,.00305-inset)
                outlines.append(outline)
                rings.append([mount(x,y,z) for x,y in outline])
        base_x = .379+.126*layer
        buf = blank()
        loft(buf, rings, (.338,ychart+.027*layer),
             [(.20+.38*(i not in (2,3)),.18 if not layer else .07) for i in range(6)],
             caps=((outlines[0],(base_x,ychart+.074)),(outlines[-1],(base_x+.061,ychart+.074))))
        make(prefix, "Foot" if layer else "Foot_Lining", buf, seat, "leather")

    binding = blank()
    cuff_normal = (sword.to_3x3() @ Vector((0,-1,0))).normalized()
    cuff_axis = (sword.to_3x3() @ Vector((.15,0,1))).normalized()
    for i, side in enumerate((-1,1)):
        stud = place(prefix+"_Copper_Stud_"+str(i+1), stud_mesh,
                     mount(side*.00315,-.00495,.00223))
        stud.rotation_euler = Matrix((w,n.cross(w).normalized(),n)).transposed().to_euler()
        for j in range(3):
            stitch(binding, mount(side*.00519,-.00425+j*.00249,.00223),
                   length_axis+w*(side*.22), n, (.641+.043*j,ychart+.041*i))
        for j in range(2):
            p = sword @ Vector((tip.x+side*.00629,ymin-air-wall,station+(.00212 if j else -.00212)))
            stitch(binding,p,cuff_axis,cuff_normal,(.641+.043*(j+3),ychart+.041*i))
    make(prefix, "Binding", binding, seat, "thread", normals=False)

# In-memory periodic pebble height: softened cellular clefts, irregular raised crowns.
size, cells = 160, 16
sites = {}
for y in range(-1,cells+1):
    for x in range(-1,cells+1):
        a = (x%cells)+cells*(y%cells)+1
        a = ((a ^ 0x45D9F3B)*0x45D9F3B) & 0xffffffff
        sites[x,y] = (x+.25+.50*((a>>4)&255)/255, y+.25+.50*((a>>17)&255)/255)
pixels = []
for j in range(size):
    for i in range(size):
        x,y = (i+.5)*cells/size,(j+.5)*cells/size
        a,b = 99.0,99.0
        for dy in (-1,0,1):
            for dx in (-1,0,1):
                sx,sy = sites[int(x)+dx,int(y)+dy]
                d = (x-sx)**2+1.14*(y-sy)**2
                if d<a:
                    a,b = d,a
                elif d<b:
                    b = d
        rim = min(1.0, (math.sqrt(b)-math.sqrt(a))/.20)
        value = .14+.47*rim*rim*(3-2*rim)+.14*math.exp(-4*a)
        pixels.extend((value,value,value,1.0))
grain = bpy.data.images.new("IMG_Tarin_Umber_Pebble_Height", width=size, height=size, alpha=False)
grain.colorspace_settings.name = 'Non-Color'
grain.pixels.foreach_set(pixels)
grain.update()
grain.pack()

def surface(name, base, rough, metall=0):
    mat = bpy.data.materials.new("MAT_" + name)
    mat.diffuse_color = (*base,1)
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bs = nodes.get("Principled BSDF")
    bs.inputs["Base Color"].default_value = (*base,1)
    bs.inputs["Roughness"].default_value = rough
    bs.inputs["Metallic"].default_value = metall
    tex = nodes.new("ShaderNodeTexCoord")
    tex.object = root
    return mat, bs, tex.outputs["Object"], nodes.new, links.new

def variation(new, link, source, scale):
    node = new("ShaderNodeTexNoise")
    node.inputs["Scale"].default_value = scale
    node.inputs["Detail"].default_value = 2.2
    link(source,node.inputs["Vector"])
    return node.outputs["Fac"]

def mix(new, link, fac, lo, hi):
    node = new("ShaderNodeMixRGB")
    link(fac,node.inputs[0])
    for i, value in enumerate((lo,hi),1):
        if isinstance(value,tuple):
            node.inputs[i].default_value = (*value,1)
        else:
            link(value,node.inputs[i])
    return node.outputs[0]

def mask_channel(new, link, channel):
    source = new("ShaderNodeVertexColor")
    source.layer_name = "SurfaceMask"
    split = new("ShaderNodeSeparateColor")
    link(source.outputs["Color"],split.inputs["Color"])
    return split.outputs[channel]

def remap(new, link, source, lo, hi):
    node = new("ShaderNodeMapRange")
    link(source,node.inputs["Value"])
    node.inputs["To Min"].default_value = lo
    node.inputs["To Max"].default_value = hi
    return node.outputs["Result"]

leather,bs,coord,new,link = surface("Leather_Tarin_DarkUmber",(.062,.028,.013),.52)
noise = variation(new,link,coord,108)
burnish = mask_channel(new,link,"Red")
hide = mix(new,link,noise,(.033,.014,.007),(.086,.039,.017))
link(mix(new,link,burnish,hide,(.108,.052,.025)),bs.inputs["Base Color"])
scale = new("ShaderNodeVectorMath")
scale.operation = 'SCALE'
scale.inputs["Scale"].default_value = 1/.0104
link(coord,scale.inputs[0])
tile = new("ShaderNodeTexImage")
tile.image, tile.projection, tile.projection_blend = grain, 'BOX', .22
link(scale.outputs["Vector"],tile.inputs["Vector"])
bump = new("ShaderNodeBump")
bump.inputs["Strength"].default_value, bump.inputs["Distance"].default_value = .36,.000105
link(tile.outputs["Color"],bump.inputs["Height"])
link(bump.outputs["Normal"],bs.inputs["Normal"])
link(mix(new,link,burnish,remap(new,link,tile.outputs["Color"],.61,.49),(.39,.39,.39)),
     bs.inputs["Roughness"])

copper,bs,coord,new,link = surface("Copper_Tarin_Oxidized",(.42,.187,.080),.42,.92)
patina = new("ShaderNodeMath")
patina.operation = 'MULTIPLY'
link(variation(new,link,coord,1740),patina.inputs[0])
link(mask_channel(new,link,"Green"),patina.inputs[1])
p = patina.outputs[0]
link(mix(new,link,p,(.51,.223,.093),(.029,.090,.074)),bs.inputs["Base Color"])
link(remap(new,link,p,.32,.82),bs.inputs["Roughness"])
link(remap(new,link,p,.96,.18),bs.inputs["Metallic"])

thread,bs,coord,new,link = surface("Fiber_Tarin_WaxedFlax",(.165,.088,.041),.74)
bs.inputs["Sheen Weight"].default_value = .22
link(mix(new,link,variation(new,link,coord,3700),(.099,.048,.020),(.228,.136,.068)),
     bs.inputs["Base Color"])
finishes = {"leather":leather, "copper":copper, "thread":thread}
for me, finish in assignments:
    me.materials.append(finishes[finish])
    me.calc_loop_triangles()
root["Triangles including instances"] = sum(len(o.data.loop_triangles) for o in carrier.objects if o.type == 'MESH')