# Tarin Vey / ckpt_128. Metres, +Z up, -Y front.
sword = Matrix((
    (-0.8571673035621643, 0.03084680810570717, 0.5141134858131409, -0.17499999701976776),
    (1.524361192828394e-09, 0.9982048273086548, -0.05989228934049606, 0.17856308817863464),
    (-0.515038013458252, -0.05133771151304245, -0.8556286096572876, 1.472000002861023),
    (0.0, 0.0, 0.0, 1.0),
))
inverse = sword.inverted()
blade_axis = sword.to_3x3().col[2].normalized()
rests = [
    ("Upper", .240, (-.044495537877082825, .03269554302096367, -.004886582028120756, .004886551760137081),
     (0.020443584769964218, 0.14634597301483154, 1.305696725845337),
     (-0.1490066945552826, 0.9476584196090698, -0.2823837101459503),
     (-0.4181496798992157, 0.0, 0.9083781242370605),
     [(0.020443584769964218, 0.14849597215652466, 1.305696725845337),
      (0.017596909776329994, 0.14905792474746704, 1.3043863773345947),
      (0.014750231057405472, 0.14912940561771393, 1.303075909614563),
      (0.011903554201126099, 0.15042461454868317, 1.3017655611038208),
      (0.00905687641352415, 0.15161138772964478, 1.300455093383789),
      (0.006210202816873789, 0.152665376663208, 1.2991447448730469),
      (0.0033635245636105537, 0.1535712629556656, 1.2978343963623047),
      (0.0005168477073311806, 0.15432381629943848, 1.296523928642273),
      (-0.00232982961460948, 0.15492825210094452, 1.2952134609222412),
      (-0.005176506005227566, 0.15539990365505219, 1.293903112411499),
      (-0.008023181930184364, 0.15576311945915222, 1.2925927639007568),
      (-0.010869858786463737, 0.1560496836900711, 1.291282296180725),
      (-0.01371653564274311, 0.15629655122756958, 1.289971947669983)]),
    ("Lower", .387, (-.044416189193725586, .02824326418340206, -.004233800806105137, .00423378124833107),
     (-0.049792706966400146, 0.11955267190933228, 1.1167019605636597),
     (-0.3563876450061798, 0.9331642389297485, 0.04682306572794914),
     (0.198627769947052, 0.0, -0.9800750017166138),
     [(-0.049792706966400146, 0.12170267105102539, 1.1167019605636597),
      (-0.04568256810307503, 0.12442917376756668, 1.1175349950790405),
      (-0.04157242923974991, 0.12544289231300354, 1.1183679103851318),
      (-0.03746229037642479, 0.12829148769378662, 1.1192009449005127),
      (-0.03335214778780937, 0.13103166222572327, 1.120033860206604),
      (-0.02924201637506485, 0.13363905251026154, 1.1208668947219849),
      (-0.02513187564909458, 0.13609832525253296, 1.1216998100280762),
      (-0.021021738648414612, 0.13840427994728088, 1.122532844543457),
      (-0.016911596059799194, 0.14056210219860077, 1.123365879058838),
      (-0.012801459059119225, 0.14258715510368347, 1.1241987943649292),
      (-0.00869132112711668, 0.14450377225875854, 1.12503182888031),
      (-0.004581180866807699, 0.14634372293949127, 1.1258647441864014),
      (-0.00047104322584345937, 0.14814399182796478, 1.1266977787017822)]),
]
carrier = bpy.data.collections.new("COL_Tarin_SwordCarrier")
col_export.children.link(carrier)
root = bpy.data.objects.new("EMPTY_Tarin_SwordCarrier", None)
carrier.objects.link(root)
root.location = (Vector(rests[0][3]) + Vector(rests[1][3])) * .5
root.empty_display_type = 'PLAIN_AXES'
root.empty_display_size = .022
root["Fit checkpoint"] = "ckpt_128"
root["UV layout"] = "Metric UV0, shared atlas; stud instances intentionally share a chart"
root["SurfaceMask"] = "R: burnish; G: oxidation or sheltered wear"
pi, density, assignments = math.pi, 3.5, []

def rounded(x0, x1, y0, y1, radius, steps=4, split=False):
    outline = [((x0+x1)*.5, y0)] if split else []
    centers = ((x1-radius,y0+radius), (x1-radius,y1-radius),
               (x0+radius,y1-radius), (x0+radius,y0+radius))
    for k, (x, y) in enumerate(centers):
        for j in range(steps+1):
            a = (k-1+j/steps)*pi/2
            outline.append((x+radius*math.cos(a), y+radius*math.sin(a)))
    return outline

def margin(outline, x, y):
    return min(((b[0]-a[0])*(y-a[1])-(b[1]-a[1])*(x-a[0])) /
               math.hypot(b[0]-a[0], b[1]-a[1])
               for a,b in zip(outline, outline[1:]+outline[:1]))

def loft(buf, rings, origin, masks, closed=False, caps=None, reference=None):
    verts, faces, charts, colors = buf
    start, rows, count = len(verts), len(rings), len(rings[0])
    ref = rings[0] if reference is None else reference
    u, v = [0.0], [0.0]
    for j in range(count):
        u.append(u[-1] + (ref[(j+1)%count]-ref[j]).length)
    for i in range(rows if closed else rows-1):
        v.append(v[-1] + sum((a-b).length for a,b in zip(rings[i],rings[(i+1)%rows]))/count)
    for ring, (r,g) in zip(rings, masks):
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
        assert all(0 <= c <= 1 for pt in xy for c in pt)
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
        wn.keep_sharp, wn.weight = True, 28
    return ob

def make(prefix, suffix, buf, pivot, finish, normals=True):
    name = prefix + "_" + suffix
    return place(name, mesh(name, buf, pivot, finish), pivot, normals)

def stitch(buf, center, along, normal, chart):
    along = along.normalized()
    side = normal.cross(along).normalized()
    pts = [center+along*((t-.5)*.00117)+normal*(.000265*math.sin(pi*t)-.000135)
           for t in (0,.24,.5,.76,1)]
    polygon = [(.00012*math.cos(j*2*pi/5), .00012*math.sin(j*2*pi/5)) for j in range(5)]
    rings = []
    for i, p in enumerate(pts):
        tangent = (pts[min(4,i+1)]-pts[max(0,i-1)]).normalized()
        rise = tangent.cross(side).normalized()
        rings.append([p+side*x+rise*y for x,y in polygon])
    u,v = chart
    loft(buf, rings, chart, [(.25,.0)]*5,
         caps=((polygon,(u+.008,v+.003)), (polygon,(u+.012,v+.003))))

# Shared copper master: buried shank, oxidized shoulder, low 3.12 mm dome.
unit = [(math.cos(j*pi/6), math.sin(j*pi/6)) for j in range(12)]
stud_profile = [
    (.00056,-.00242,.08,.86), (.00068,-.00230,.10,.82), (.00068,-.00027,.12,.83),
    (.00128,-.00022,.15,.88), (.00156,-.00008,.35,.69), (.00156,.00008,.43,.70),
    (.00146,.00024,.48,.78), (.00129,.00027,.24,.94), (.00122,.00046,.50,.40),
    (.00096,.00067,.75,.23), (.00056,.00075,.84,.19),
]
stud_rings = [[Vector((r*x,r*y,z)) for x,y in unit] for r,z,_,_ in stud_profile]
stud_caps = [([(r*x,r*y) for x,y in unit], offset)
             for r,offset in ((stud_profile[0][0],(.090,.622)),(stud_profile[-1][0],(.104,.622)))]
buf = blank()
loft(buf, stud_rings, (.035,.616), [(r,g) for _,_,r,g in stud_profile],
     caps=stud_caps, reference=stud_rings[5])
stud_mesh = mesh("SM_Tarin_SwordCarrier_StudMaster", buf, Vector((0,0,0)), "copper")

def ease(f):
    f = max(0.0, min(1.0, f))
    return f*f*(3-2*f)

for k, (label, station, bounds, seat, face_normal, width_guide, points) in enumerate(rests):
    prefix = "SM_Tarin_SwordCarrier_" + label
    seat, n, guide = Vector(seat), Vector(face_normal).normalized(), Vector(width_guide).normalized()
    path = [Vector(p) for p in points]
    xmin,xmax,ymin,ymax = bounds
    air, wall, radius, half, roll = .00185, .00265, .00268, .00660, .00053

    def aperture(offset):
        d = air+offset
        return rounded(xmin-d,xmax+d,ymin-d,ymax+d,radius+offset,split=True)

    inner, outer = aperture(0), aperture(wall)
    assert min(margin(inner,x,y) for x in (xmin,xmax) for y in (ymin,ymax)) > .0014
    profile = rounded(0,wall,-half,half,roll,steps=2)
    profile = profile[8:]+profile[:8]
    rings = [[sword @ Vector((x,y,station+z)) for x,y in aperture(d)] for d,z in profile]
    buf = blank()
    loft(buf, rings, (.022,.025+.130*k),
         [(.14 if d >= wall-1e-8 else .18+.63*(abs(z)/half)**5,
           .23 if d<.0006 else .06) for d,z in profile],
         closed=True, reference=[Vector((x,y,0)) for x,y in aperture(wall*.5)])
    make(prefix, "Cuff", buf, path[-1], "leather")

    # Continuous rolled border on the exposed +Y flat, with its base sunk into the face.
    lip, broad = half-.00130, ymax+air+wall
    trim_rings, trim_masks = [], []
    for j in range(8):
        a = -pi/2+j*pi/4
        d, h = .00043*math.cos(a), math.sin(a)
        outline = rounded(xmin+.00185-d,xmax-.00185+d,-lip-d,lip+d,.0020+d)
        trim_rings.append([sword @ Vector((x,broad-.000036+.000416*h,station+z)) for x,z in outline])
        trim_masks.append((.48+.26*max(0,h),.09))
    buf = blank()
    loft(buf, trim_rings, (.025,.657+.044*k), trim_masks, closed=True)
    make(prefix, "Face_Border", buf, path[-1], "leather", normals=False)

    # Keep every survey point; turn the final four frames onto the cuff's blade axis.
    tangents = [(path[min(i+1,12)]-path[max(i-1,0)]).normalized() for i in range(13)]
    w = n.cross(tangents[0]).normalized()
    if w.dot(guide) < 0:
        w.negate()
    hand = 1 if tangents[0].cross(w).dot(n) > 0 else -1
    length_axis = (tangents[0]-n*tangents[0].dot(n)).normalized()
    end_width = blade_axis if blade_axis.dot(guide)>0 else -blade_axis
    rings, web_caps = [], []
    ux = .025+.160*k
    for i, (p,t) in enumerate(zip(path,tangents)):
        width = w.lerp(guide,ease(i/5))
        width = (width-t*width.dot(t)).normalized()
        f, s = ease((i-8)/4), i/12
        width = width.lerp(end_width,f).normalized()
        depth = t.cross(width).normalized()*hand
        hw = .00525+.00031*s-.00038*math.sin(pi*s)**2
        hd = .00120-.00008*f
        outline = rounded(-hw,hw,-hd,hd,.00052,steps=2)
        outline = outline[9:]+outline[:9]
        rings.append([p+width*x+depth*y for x,y in outline])
        if i in (0,12):
            web_caps.append((outline,(ux+.022+.066*s,.540)))
    local_rings = [[inverse @ p for p in ring] for ring in rings]
    assert max(p.y for ring in local_rings for p in ring) < ymin-air-.000020
    assert all(margin(outer,p.x,p.y) > 0 and abs(p.z-station) < half-roll
               for p in local_rings[-1])
    assert min((p-seat).dot(n) for ring in rings for p in ring) > .00025
    assert 0 < (path[0]-seat).dot(n) < .00223
    buf = blank()
    loft(buf, rings, (ux,.290), [(.24+.16*abs(i-6)/6,.07) for i in range(13)], caps=web_caps)
    make(prefix, "Web", buf, path[0], "leather")

    def mount(x, y, z):
        return seat + w*x + length_axis*y + n*z

    # The underside is tangent to the measured harness, with a 0.17 mm cloth seat.
    ychart = .294+.171*k
    for layer, (hw, lo_y, hi_y, lo, hi, fillet) in enumerate((
        (.00710,-.00835,.00590,-.00017,.00078,.00028),
        (.00658,-.00768,.00535,.00066,.00223,.00043),
    )):
        outlines, rings = [], []
        for upper in (False,True):
            for j in (range(2,-1,-1) if upper else range(3)):
                a = j*pi/4
                inset = fillet*(1-math.sin(a))
                z = hi-fillet*(1-math.cos(a)) if upper else lo+fillet*(1-math.cos(a))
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
    rotation = Matrix((w,n.cross(w).normalized(),n)).transposed().to_euler()
    for i, side in enumerate((-1,1)):
        stud = place(prefix+"_Copper_Stud_"+str(i+1), stud_mesh,
                     mount(side*.00325,-.00495,.00223))
        stud.rotation_euler = rotation
        for j in range(3):
            stitch(binding, mount(side*.00532,-.00440+j*.00240,.00223),
                   length_axis+w*(side*.22), n, (.641+.043*j,ychart+.041*i))
    make(prefix, "Foot_Binding", binding, seat, "thread", normals=False)

# In-memory periodic pebble height, packed without external dependencies.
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

leather,bs,coord,new,link = surface("Leather_Tarin_DarkUmber",(.058,.025,.013),.59)
burnish = mask_channel(new,link,"Red")
hide = mix(new,link,variation(new,link,coord,108),(.031,.014,.008),(.078,.035,.017))
link(mix(new,link,burnish,hide,(.114,.053,.026)),bs.inputs["Base Color"])
scale = new("ShaderNodeVectorMath")
scale.operation = 'SCALE'
scale.inputs["Scale"].default_value = 1/.0104
link(coord,scale.inputs[0])
tile = new("ShaderNodeTexImage")
tile.image, tile.projection, tile.projection_blend = grain, 'BOX', .22
link(scale.outputs["Vector"],tile.inputs["Vector"])
bump = new("ShaderNodeBump")
bump.inputs["Strength"].default_value, bump.inputs["Distance"].default_value = .31,.000090
link(tile.outputs["Color"],bump.inputs["Height"])
link(bump.outputs["Normal"],bs.inputs["Normal"])
link(mix(new,link,burnish,remap(new,link,tile.outputs["Color"],.67,.54),(.45,.45,.45)),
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