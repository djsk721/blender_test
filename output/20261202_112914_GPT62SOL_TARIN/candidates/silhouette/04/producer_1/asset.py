from mathutils.bvhtree import BVHTree
from math import sin, cos, tau

def smooth(t):
    t = max(0., min(1., t))
    return t*t*(3.-2.*t)

def surface(obj):
    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = ev.to_mesh()
    try:
        points = [ev.matrix_world @ v.co for v in mesh.vertices]
        faces = [tuple(p.vertices) for p in mesh.polygons]
    finally:
        ev.to_mesh_clear()
    return BVHTree.FromPolygons(points, faces)

def front(tree, x, z):
    p, _, _, _ = tree.ray_cast(Vector((x,-.55,z)), Vector((0,1,0)), 1.1)
    return None if p is None else p.y

def rebuild(name, fit, fair=0):
    old = bpy.data.objects[name]
    world = old.matrix_world.copy()
    inverse = world.inverted()
    points = [world @ v.co for v in old.data.vertices]
    moves = [fit(p)-p for p in points]
    links = [[] for _ in points]
    for edge in old.data.edges:
        a,b = edge.vertices
        links[a].append(b)
        links[b].append(a)
    for _ in range(fair):
        moves = [d.lerp(sum((moves[j] for j in links[i]),Vector())/len(links[i]),.27)
                 if links[i] and points[i].z < .996 and d.length > .00001 else d for i,d in enumerate(moves)]
    ob = old.copy()
    ob.data = old.data.copy()
    bt.remove_object_if_exists(name=name)
    ob.name = name
    bt.link_to_collection(obj=ob, col=col_export)
    for v,p,d in zip(ob.data.vertices,points,moves):
        v.co = inverse @ (p+d)
    ob.data.update()
    return ob,max((v.length for v in moves),default=0.)

body = surface(obj=bpy.data.objects["SM_BaseBody"])
pants_name = "SM_Bottom_Twill"
old_pants = surface(obj=bpy.data.objects[pants_name])

def trouser(p):
    x,y,z = p
    w = (1.-smooth((abs(x)-.017)/.048))*smooth((z-.865)/.031)*smooth((.993-z)/.030)*smooth((.012-y)/.065)
    if w < .0001:
        return p.copy()
    sides = [front(tree=old_pants,x=a,z=z) for a in (-.060,.060)]
    flat = sum(sides)*.5 if None not in sides else y+.017
    skin = front(tree=body,x=x,z=z)
    dy = min(.020*w,max(.015*w,(flat-.002-y)*w))
    return Vector((x,y+min(dy,max(0.,skin-y-.004)) if skin is not None else y+dy,z))

pants,pull = rebuild(name=pants_name,fit=trouser,fair=1)
bpy.context.view_layer.update()
twill = surface(obj=pants)

def rail(p):
    radial = Vector((p.x,p.y-.022,0))
    rear = smooth((p.y-.032)/.061)*(1.-smooth((abs(p.x)-.029)/.055))
    direction = radial.normalized().lerp(Vector((0,1,0)),rear).normalized()
    hit,_,_,distance = twill.ray_cast(p+.13*direction,-direction,.28)
    return direction, None if hit is None else .13-distance

def drape(p, side):
    w = smooth((1.0-p.z)/.061)
    if not w:
        return p.copy()
    q = p.copy()
    aft = smooth((q.y-.044)/.052)
    edge = 1.-smooth((abs(q.x)-.016)/.053)
    q.x += side*.0075*w*aft*edge*(.55+.45*smooth((q.z-.77)/.075))
    axis,gap = rail(p=q)
    if gap is not None:
        release = .010+.002*aft+.001*cos((q.z-.78)*tau/.46)
        q += axis*w*min(.028,max(0.,release-gap))
    return q

tails = [rebuild(name="SM_Bottom_CoatSkirt_"+s,fit=lambda p,k=k:drape(p=p,side=k),fair=2)
         for s,k in (("L",1),("R",-1))]
hairmat = bpy.data.objects["SM_Hair_Taper"].data.materials[0]
for i in range(1,4):
    bt.remove_object_if_exists(name=f"SM_Hair_FoldedSweep{i}")

def curl(label, sections, outward):
    vertices,faces = [],[]
    n = 16
    centers = [Vector(s["center"]) for s in sections]
    for i,s in enumerate(sections):
        axis = (centers[min(i+1,len(centers)-1)]-centers[max(i-1,0)]).normalized()
        normal = (Vector(outward)-axis*axis.dot(Vector(outward))).normalized()
        across = normal.cross(axis)
        for j in range(n):
            a = tau*j/n
            u,h = cos(a),sin(a)
            vertices.append(centers[i]+across*s["width"]*u+normal*s["rise"]*(h*(1.+.23*u) if h>0 else .64*h))
    for i in range(len(centers)-1):
        for j in range(n):
            a,b = i*n+j,i*n+(j+1)%n
            faces.append((a,b,b+n,a+n))
    faces.extend([tuple(reversed(range(n))),tuple(range(len(vertices)-n,len(vertices)))])
    name = "SM_Hair_"+label
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices,[],faces)
    mesh.update()
    ob = bpy.data.objects.new(name=name,object_data=mesh)
    bt.link_to_collection(obj=ob,col=col_export)
    for f in mesh.polygons:
        f.use_smooth = True
    bt.assign_material(obj=ob,mat=hairmat)
    ob.modifiers.new(name="Curl fairing",type="SUBSURF").levels = 2
    return ob

def section(x,y,z,width,rise):
    return {"center":(x,y,z),"width":width,"rise":rise}

hair = [
    curl(label="Forelock",outward=(0,-.38,1),sections=[
        section(x=.065,y=-.039,z=1.713,width=.007,rise=.006),section(x=.047,y=-.054,z=1.740,width=.024,rise=.015),
        section(x=.012,y=-.057,z=1.762,width=.029,rise=.020),section(x=-.023,y=-.053,z=1.768,width=.030,rise=.025),
        section(x=-.052,y=-.047,z=1.763,width=.026,rise=.022),section(x=-.076,y=-.032,z=1.745,width=.019,rise=.014),
        section(x=-.082,y=-.013,z=1.727,width=.011,rise=.008),section(x=-.071,y=.003,z=1.722,width=.004,rise=.003)]),
    curl(label="CrownRoll",outward=(0,.18,1),sections=[
        section(x=.067,y=.004,z=1.725,width=.008,rise=.005),section(x=.049,y=.009,z=1.751,width=.025,rise=.015),
        section(x=.012,y=.014,z=1.762,width=.031,rise=.016),section(x=-.025,y=.024,z=1.763,width=.032,rise=.018),
        section(x=-.058,y=.032,z=1.751,width=.029,rise=.021),section(x=-.080,y=.039,z=1.730,width=.019,rise=.015),
        section(x=-.078,y=.056,z=1.711,width=.012,rise=.009),section(x=-.063,y=.061,z=1.711,width=.004,rise=.004)]),
    curl(label="RearRoll",outward=(0,.78,.80),sections=[
        section(x=.063,y=.052,z=1.720,width=.008,rise=.006),section(x=.044,y=.069,z=1.743,width=.024,rise=.015),
        section(x=.012,y=.077,z=1.757,width=.031,rise=.022),section(x=-.024,y=.082,z=1.753,width=.032,rise=.025),
        section(x=-.051,y=.092,z=1.735,width=.028,rise=.024),section(x=-.066,y=.100,z=1.713,width=.019,rise=.018),
        section(x=-.058,y=.105,z=1.693,width=.011,rise=.009),section(x=-.042,y=.099,z=1.688,width=.004,rise=.004)])]
bpy.context.view_layer.update()
crests = [max(bt.evaluated_world_vertices(obj=o),key=lambda p:p.z) for o in hair]
boots = [o for o in col_export.all_objects if o.type=="MESH" and o.name.startswith("SM_Boot_")]
LANDMARKS = {"crown":tuple(max(crests,key=lambda p:p.z))}
if boots:
    LANDMARKS["ground"] = tuple(min((v for o in boots for v in bt.evaluated_world_vertices(obj=o)),key=lambda p:p.z))
print(json.dumps({"crest_xyz_m":[list(p) for p in crests],"trouser_max_retraction_m":pull,
                  "coat_max_refit_m":[d for _,d in tails],"landmarks":LANDMARKS}))