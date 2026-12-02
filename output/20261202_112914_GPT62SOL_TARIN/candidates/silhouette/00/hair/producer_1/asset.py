from mathutils.bvhtree import BVHTree
from math import sin, cos, pi, atan2, hypot, exp

names = ["SM_Hair_Tarin_Scalp", "SM_Hair_Tarin_CrownSweep", "SM_Hair_Tarin_TempleNape"]
body = bpy.data.objects["SM_BaseBody"]
group = body.vertex_groups["ANAT_Head"]
for name in names:
    bt.remove_object_if_exists(name)
bpy.context.view_layer.update()
ev = body.evaluated_get(bpy.context.evaluated_depsgraph_get())
tmp = ev.to_mesh()
world = [ev.matrix_world @ v.co for v in tmp.vertices]
head = [world[v.index] for v in tmp.vertices if any(g.group == group.index and g.weight > .001 for g in v.groups)]
top = max(p.z for p in head)
chin = min(p.z for p in head)
upper = [p for p in head if p.z > top-.028]
center = Vector((0, (min(p.y for p in upper)+max(p.y for p in upper))*.32, top-.102))
skull = BVHTree.FromPolygons(world, [tuple(p.vertices) for p in tmp.polygons if max(world[i].z for i in p.vertices) > top-.215])
ev.to_mesh_clear()
tau = 2*pi

def hit(origin, direction):
    p, _, _, _ = skull.ray_cast(origin + .42*direction, -direction, .47)
    if p is None:
        raise RuntimeError("Scalp guide missed evaluated skull")
    return p

def keys(values, t):
    i = min(len(values)-2, int(t))
    u = t-i
    a,b,c,d = values[max(0,i-1)],values[i],values[i+1],values[min(i+2,len(values)-1)]
    return b+.5*u*(c-a+u*(2*a-5*b+4*c-d+u*(3*b-3*c+d-a)))

hairline = [.069,.059,.039,.021,.036,.032,.009,-.027,-.039]
def fit(a, r):
    aa = abs((a+pi)%tau-pi)
    z = top-.135+keys(hairline, aa/pi*8)+.005*sin(a)*max(0,cos(a))
    flat = Vector((sin(a),-cos(a),0))
    edge = hit(Vector((center.x,center.y,z)),flat)-center
    t = atan2(hypot(edge.x,edge.y),edge.z)*r
    ray = flat*sin(t)+Vector((0,0,cos(t)))
    p = hit(center,ray)
    loft = .0047+.0017*r*sin(a)**2+.0014*r*max(0,-cos(a))
    loft = loft*(1-.68*r**13)+.00028*r**3*sin(25*a+8*r)
    return p,ray,loft

def build(name, verts, faces, uv, tint):
    mesh = bpy.data.meshes.new(name=name)
    mesh.from_pydata(verts, [], faces)
    if mesh.validate(verbose=False):
        raise RuntimeError(name+" required mesh repair")
    mesh.update()
    obj = bpy.data.objects.new(name=name, object_data=mesh)
    col_export.objects.link(obj)
    mesh.materials.append(mat)
    layer = mesh.uv_layers.new(name="UVMap")
    color = mesh.color_attributes.new(name="CurlTint", type="FLOAT_COLOR", domain="POINT")
    for i,c in enumerate(tint):
        color.data[i].color = (base[0]*c,base[1]*c,base[2]*c,1)
    for poly in mesh.polygons:
        poly.use_smooth = True
        for k in poly.loop_indices:
            layer.data[k].uv = uv[mesh.loops[k].vertex_index]
    bm = bmesh.new()
    bm.from_mesh(mesh)
    valid = all(e.is_manifold and e.is_contiguous for e in bm.edges) and all(f.calc_area()>1e-10 for f in bm.faces)
    bm.free()
    if not valid:
        raise RuntimeError(name+" has invalid shell topology")
    obj.vertex_groups.new(name="ANAT_Head").add(list(range(len(verts))),1.0,'REPLACE')
    mesh.calc_loop_triangles()
    print(name, "source/evaluated triangles", len(mesh.loop_triangles), len(mesh.loop_triangles))
    return obj

base = tuple(((int("392C42"[i:i+2],16)/255+.055)/1.055)**2.4 for i in (0,2,4))
mat = bpy.data.materials.get("MAT_Tarin_Aubergine") or bpy.data.materials.new(name="MAT_Tarin_Aubergine")
mat.diffuse_color = (*base,1)
mat.use_nodes = True
nodes = mat.node_tree.nodes
nodes.clear()
out,bs,col = [nodes.new(type=t) for t in ("ShaderNodeOutputMaterial","ShaderNodeBsdfPrincipled","ShaderNodeVertexColor")]
col.layer_name = "CurlTint"
bs.inputs["Roughness"].default_value = .46
bs.inputs["Specular IOR Level"].default_value = .32
mat.node_tree.links.new(col.outputs["Color"],bs.inputs["Base Color"])
mat.node_tree.links.new(bs.outputs["BSDF"],out.inputs["Surface"])

def band(faces, a, b, n, invert=False):
    faces.extend(tuple(reversed(q)) if invert else q for i in range(n) for j in [(i+1)%n] for q in [(a+i,b+i,b+j,a+j)])

p,d,h = fit(0,0)
v,f,uv,c = [p+d*h],[],[(.33,.5)],[.88]
n = 80
for k in range(1,23):
    r = min(k/21,1)
    for i in range(n):
        a = tau*i/n
        p,d,h = fit(a,r)
        v.append(p+d*(h if k<=21 else -.004))
        uv.append((.33+.31*r*sin(a),.5-.46*r*cos(a)) if k<=21 else (.82+.15*sin(a),.5-.4*cos(a)))
        c.append(.87+.045*cos(a-1)*r+.024*cos(25*a+8*r)*r**3)
    if k==1:
        f.extend((0,1+i,1+(i+1)%n) for i in range(n))
    else:
        band(f,1+(k-2)*n,1+(k-1)*n,n)
f.extend((1+21*n+i,len(v),1+21*n+(i+1)%n) for i in range(n))
cap = build(names[0],v+[center],f,uv+[(.82,.5)],c+[.8])

guides = [
    dict(path=[(.57,-.45),(.42,-.65),(.10,-.78),(-.31,-.80),(-.64,-.65),(-.72,-.51),(-.60,-.49)], width=[0,.17,.235,.25,.19,.10,0], rise=[0,.009,.019,.020,.013,.005,0]),
    dict(path=[(.59,-.22),(.43,-.36),(.10,-.49),(-.26,-.49),(-.58,-.43),(-.80,-.28),(-.84,-.13)], width=[0,.16,.24,.27,.21,.10,0], rise=[0,.009,.019,.024,.017,.008,0]),
    dict(path=[(.63,.04),(.46,-.05),(.14,-.15),(-.22,-.19),(-.56,-.14),(-.79,.00),(-.84,.17)], width=[0,.19,.26,.27,.22,.12,0], rise=[0,.009,.018,.022,.015,.007,0]),
    dict(path=[(.61,.27),(.44,.26),(.16,.21),(-.17,.19),(-.48,.26),(-.69,.41),(-.70,.54)], width=[0,.18,.25,.27,.21,.12,0], rise=[0,.008,.016,.017,.013,.006,0]),
    dict(path=[(.48,.48),(.33,.54),(.06,.54),(-.20,.57),(-.43,.65),(-.53,.73),(-.45,.81)], width=[0,.15,.22,.24,.19,.11,0], rise=[0,.007,.012,.014,.011,.005,0])]
trim = [
    dict(path=[(.55,-.45),(.72,-.39),(.83,-.29),(.91,-.22),(.94,-.17)], width=[0,.125,.12,.077,0], rise=[0,.006,.007,.003,0]),
    dict(path=[(-.64,-.48),(-.79,-.40),(-.91,-.33),(-.95,-.25),(-.96,-.17)], width=[0,.12,.11,.065,0], rise=[0,.007,.006,.003,0]),
    dict(path=[(-.60,.47),(-.57,.61),(-.48,.75),(-.39,.85),(-.28,.89)], width=[0,.13,.133,.08,0], rise=[0,.006,.006,.003,0]),
    dict(path=[(.57,.46),(.53,.62),(.42,.76),(.27,.86),(.15,.91)], width=[0,.13,.13,.08,0], rise=[0,.005,.006,.003,0])]

def groom(name, guides, crest=False):
    foot, lift, faces, uv, tint = [],[],[],[],[]
    n,m = 16,28
    def path(g,t):
        return Vector(tuple(keys([p[k] for p in g["path"]],t) for k in (0,1)))
    for j,g in enumerate(guides):
        start,end = len(foot),len(g["path"])-1
        for k in range(m+1):
            t = end*k/m
            pos = path(g,t)
            d = (path(g,min(end,t+.01))-path(g,max(0,t-.01))).normalized()
            side = Vector((-d.y,d.x))
            for i in range(n if 0<k<m else 1):
                a = tau*i/n
                x,y = pos+side*(max(0,keys(g["width"],t))*cos(a))
                r = hypot(x,y)
                p,ray,h = fit(atan2(x,-y),r if r<.89 else .89+.105*(1-exp(-9*(r-.89))))
                s = max(0,sin(a))
                foot.append(p+ray*(h-.0032-.002*max(0,-sin(a))))
                lift.append(ray*(max(0,keys(g["rise"],t))*s**.76*(1-.085*sin(2*a+.65*t)**4)))
                uv.append(((j+.08+.84*i/n)/len(guides),.02+.96*k/m))
                tint.append(.91+.17*s+.038*cos(2*a+.55*t)+.025*sin(j*2.1))
            if 1<k<m:
                band(faces,start+1+(k-2)*n,start+1+(k-1)*n,n,True)
        faces.extend((start,start+1+(i+1)%n,start+1+i) for i in range(n))
        last = len(foot)-1-n
        faces.extend((last+i,last+(i+1)%n,last+n) for i in range(n))
    scale = min((1.790-p.z)/d.z for p,d in zip(foot,lift) if d.z>1e-6) if crest else 1
    return build(name,[p+d*scale for p,d in zip(foot,lift)],faces,uv,tint)

sweep = groom(names[1],guides,True)
groom(names[2],trim)
LANDMARKS = {"hair_crown": tuple(max((v.co for v in sweep.data.vertices),key=lambda p:p.z)), "scalp_origin": tuple(center)}
print("Evaluated skull top / hair crown / chin-group minimum / heads tall:", top, LANDMARKS["hair_crown"][2], chin, 1.790/(1.790-chin))