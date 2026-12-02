from math import sin, cos, pi, sqrt
from mathutils.bvhtree import BVHTree
V = Vector
body = bpy.data.objects["SM_BaseBody"]
def snapshot(*, obj):
    e = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()); m = e.to_mesh()
    p = [e.matrix_world @ v.co for v in m.vertices]; f = [list(q.vertices) for q in m.polygons]; e.to_mesh_clear()
    return dict(points=p, faces=f, tree=BVHTree.FromPolygons(p,f))
base = snapshot(obj=body)
old = bpy.data.objects.get("SM_Bottom_Twill")
twill = snapshot(obj=old)["tree"] if old else base["tree"]
objects = list(col_export.all_objects)
tails = [snapshot(obj=o) for o in objects if o.name.startswith("SM_Bottom_CoatSkirt")]
hem = min((p.z for m in tails for p in m["points"]), default=.754)
prefix = ("SM_Hair_", "SM_Bottom_CoatSkirt", "SM_Bottom_Twill", "SM_Boot_", "SM_Glove_", "SM_Hand_", "SM_Sleeve_", "SM_Top_Wool")
for o in objects:
    if o != body and o.name.startswith(prefix): bt.remove_object_if_exists(name=o.name)
def material(*, name, color, rough, kind, metal=0):
    return bpy.data.materials.get(name) or bt.make_pbr_material(name=name,base_color=color,roughness=rough,metallic=metal,surface_type=kind)
spec = {"Coal wool":"#29262B","Plum twill":"#392C42","Oxide canvas":"#A4503C","Dyed binding":"#713C35","Umber leather":"#49352F","Burnished hide":"#65483C","Soot rubber":"#292426","Oxidized iron":"#424950","Patinated copper":"#6B8677"}
M = {n:material(name="Tarin | "+n,color=c,rough=.38 if i>=5 else .69,kind="metal" if i>=7 else "leather" if i>=4 else "fabric",metal=.65 if i>=7 else 0) for i,(n,c) in enumerate(spec.items())}
M["Hair"] = material(name="MAT_Tarin_Aubergine",color="#392C42",rough=.43,kind="hair")
M["Sweep"] = material(name="Tarin | Swept aubergine",color="#42324B",rough=.41,kind="hair")
if not body.data.materials: body.data.materials.append(material(name="Tarin | Warm umber",color="#935C42",rough=.54,kind="skin"))
def mesh(*, name, points, faces, mat, sub=0, thick=0, rim=None):
    m = bpy.data.meshes.new(name=name); m.from_pydata(points,[],faces); m.update()
    o = bpy.data.objects.new(name=name,object_data=m); col_export.objects.link(o); m.materials.append(M[mat])
    if rim: m.materials.append(M[rim])
    for f in m.polygons: f.use_smooth = True
    bt.smart_uv_unwrap(obj=o)
    if sub:
        d = o.modifiers.new(name="Form support",type="SUBSURF"); d.levels=sub; d.render_levels=sub
    if thick:
        d = o.modifiers.new(name="Turned lining",type="SOLIDIFY"); d.thickness=thick; d.offset=-1; d.material_offset_rim=int(bool(rim))
    return o
def surface(*, name, rows, mat, wrap=True, seal=False, flip=False, **kw):
    n=len(rows[0]); last=(len(rows)-1)*n
    f=[(i+j,i+(j+1)%n,i+n+(j+1)%n,i+n+j) for i in range(0,last,n) for j in range(n if wrap else n-1)]
    if seal: f += [tuple(reversed(range(n))),tuple(range(last,last+n))]
    return mesh(name=name,points=[p for row in rows for p in row],faces=[q[::-1] for q in f] if flip else f,mat=mat,**kw)
def smooth(*, t):
    t=max(0,min(1,t)); return t*t*(3-2*t)
frames={}; LANDMARKS={"hip":(0,.022,.94),"chin_target":(0,-.05,1.54),"shoulder_target":(0,.03,1.47)}
for k,s in {"L":1,"R":-1}.items():
    sh=V((s*.211,.030,1.468)); e=V((s*.4317,.0751,1.3107)); w=V((s*.6531,.0137,1.1031))
    dz=e.z-.050-sh.z; E=V((sh.x+s*sqrt((e-sh).length_squared-dz*dz-(e.y-sh.y)**2),e.y,sh.z+dz))
    X=w.x-s*.040; Y=w.y-.018; W=V((X,Y,E.z-sqrt((w-e).length_squared-(X-E.x)**2-(Y-E.y)**2)))
    a=(e-sh).normalized(); b=(w-e).normalized(); A=(E-sh).normalized(); B=(W-E).normalized()
    frames[k]=dict(s=s,sh=sh,e=e,w=w,E=E,W=W,b=b,B=B,q=a.rotation_difference(A),r=b.rotation_difference(B))
    LANDMARKS.update({"elbow_"+k:tuple(E),"wrist_"+k:tuple(W),"knee_target_"+k:(s*.104,.015,.49),"ankle_target_"+k:(s*.12,.024,.13)})
def pose(*, p):
    k="L" if p.x>=0 else "R"; h=frames[k]; x=abs(p.x)
    if x>.147 and p.z>min(.94,1.27-.78*(x-.18)):
        e=h["e"]; u=h["E"]+h["q"]@(p-e); v=h["E"]+h["r"]@(p-e)
        return p.lerp(u.lerp(v,smooth(t=(x-.402)/.060)),smooth(t=(x-.147)/.127))
    if abs(p.x)<.068 and .845<p.z<1.014 and p.y<.005:
        origin=V((p.x,-.4,p.z)); d=V((0,1,0)); a=base["tree"].ray_cast(origin,d,.42)[0]; b=twill.ray_cast(origin,d,.42)[0]
        if a is not None and b is not None:
            g=smooth(t=(.068-x)/.042)*smooth(t=(p.z-.845)/.04)*smooth(t=(1.014-p.z)/.041)*smooth(t=(.005-p.y)/.047)
            return p+V((0,g*max(0,min(.028,b.y+.025-a.y)),0))
    return p
world=body.matrix_world.copy(); inv=world.inverted()
for data in ([k.data for k in body.data.shape_keys.key_blocks] if body.data.shape_keys else [body.data.vertices]):
    for v in data: v.co=inv@pose(p=world@v.co)
body.data.update()
up=(0,0,1)
def cut(*, point, normal): return dict(point=point,normal=normal)
def patch(*, name, cuts, mat, ease, sub=0):
    b=bmesh.new(); v=[b.verts.new(p) for p in base["points"]]
    for f in base["faces"]: b.faces.new([v[i] for i in f])
    for c in cuts:
        bmesh.ops.bisect_plane(b,geom=list(b.verts)+list(b.edges)+list(b.faces),dist=.00001,plane_co=c["point"],plane_no=c["normal"],clear_inner=True)
    b.normal_update(); b.verts.index_update()
    pts=[pose(p=p.co+p.normal*ease) for p in b.verts]; fs=[[p.index for p in q.verts] for q in b.faces]; b.free()
    return mesh(name=name,points=pts,faces=fs,mat=mat,sub=sub)
low=lambda z: cut(point=(0,0,z),normal=up)
high=lambda z: cut(point=(0,0,z),normal=(0,0,-1))
pants=patch(name="SM_Bottom_Twill",cuts=[low(.316),high(1.041)],mat="Plum twill",ease=.0055)
patch(name="SM_Top_Wool",cuts=[low(1.001),high(1.510)]+[cut(point=h["w"]+.011*h["b"],normal=-h["b"]) for h in frames.values()],mat="Coal wool",ease=.006)
P=snapshot(obj=pants)["tree"]; N=32; angles=[2*pi*j/N for j in range(N)]
def ring(*, c,u,v,rx,ry): return [V(c)+u*(rx*cos(a))+v*(ry*sin(a)) for a in angles]
hx=V((1,0,0)); hy=V((0,1,0))
for k,h in frames.items():
    s=h["s"]; W=h["W"]; B=h["B"]
    patch(name="SM_Glove_Drape_"+k,cuts=[cut(point=h["w"]-.029*h["b"],normal=h["b"])],mat="Umber leather",ease=.003)
    u=hy.cross(B).normalized(); v=B.cross(u)
    surface(name="SM_Glove_Cuff_"+k,rows=[ring(c=W+B*t,u=u,v=v,rx=r,ry=r*.84) for t,r in [(-.043,.033),(-.038,.035),(-.030,.035),(-.012,.030),(-.006,.029)]],mat="Burnished hide",sub=1,thick=.003)
    rows=[]
    for i in range(11):
        t=i/10; row=[]
        for j in range(25):
            u0=j/24; a=(.103+.16*t)*(1-u0)+(pi-.073-.12*t)*u0
            z=1.041*(1-t)+(hem+.025*cos(a)**2+.009*(1-u0))*t; c=V((0,.022,z)); d=V((s*sin(a),-cos(a),0))
            hit=P.ray_cast(c+.36*d,-d,.356)[0]; env=1/sqrt((sin(a)/(.150+.043*sin(pi*t*.69)))**2+(cos(a)/(.097+.019*t))**2)
            r=max(env,(hit-c).dot(d)+.013 if hit is not None else 0)
            row.append(c+d*(r+.0015*sin(3*a)*t))
        rows.append(row)
    skirt=surface(name="SM_Bottom_CoatTail_"+k,rows=rows,mat="Oxide canvas",rim="Dyed binding",wrap=False,flip=s<0,sub=1,thick=.004)
    pin=skirt.vertex_groups.new(name="PIN_Cloth")
    for i,g in enumerate((1,.8,.38,.10)): pin.add(list(range(i*25,(i+1)*25)),g,'REPLACE')
    axis=(h["E"]-h["sh"]).normalized(); U=hy.cross(axis).normalized(); D=axis.cross(U); D=D if D.z>0 else -D
    for j in range(3 if s>0 else 5):
        hard=s>0; c=h["sh"]+axis*((.019+.041*j) if hard else (.041+.027*j)); r=(.085-.009*j) if hard else (.068-.0035*j)
        arc=[-1.92+3.84*i/24 for i in range(25)] if hard else angles
        rows=[[c+axis*(t+.010*cos(a))+D*(r*m*cos(a))+hy*(r*.93*m*sin(a)) for a in arc] for t,m in [(-.027,.91),(-.022,1),(.011,1.01),(.022,.97),(.025,.94)]]
        surface(name=("SM_Sleeve_ArticulatedLame" if hard else "SM_Sleeve_SpiralWrap")+str(j+1),rows=rows,mat="Oxidized iron" if hard else "Oxide canvas",rim="Patinated copper" if hard else "Dyed binding",wrap=not hard,flip=s<0,sub=1,thick=.004)
    def foot(*, x,y,z): return V((s*(.12+x-.087*(y-.024)),y+.087*x,z))
    def boot(*, name, profile, mat, arc=angles, seal=True, thick=0):
        rows=[[foot(x=q["w"]*cos(a),y=q["y"]+q["d"]*sin(a),z=q["z"]) for a in arc] for q in profile]
        return surface(name="SM_Boot_"+name+"_"+k,rows=rows,mat=mat,wrap=seal or arc is angles,seal=seal,flip=s<0,sub=1,thick=thick)
    def q(z,w,d,y=.026): return dict(z=z,w=w,d=d,y=y)
    for name,z,hg,margin,m in [("Outsole",0,.014,.003,"Soot rubber"),("Welt",.014,.011,.001,"Burnished hide")]:
        boot(name=name,profile=[q(t,.060+margin,.127+margin,-.033) for t in [z,z+.002,z+hg-.002,z+hg]],mat=m)
    boot(name="SculptedUpper",profile=[q(.021,.060,.126,-.033),q(.032,.060,.125,-.033),q(.053,.055,.118,-.032),q(.073,.048,.099,-.018),q(.103,.044,.062,.016),q(.137,.042,.045),q(.173,.042,.047),q(.222,.048,.053,.030),q(.280,.058,.064,.036),q(.326,.064,.065,.034),q(.359,.061,.060,.031),q(.370,.060,.059,.030)],mat="Umber leather",seal=False,thick=.003)
    boot(name="RolledCuff",profile=[q(.344,.061,.063,.033),q(.349,.065,.064,.033),q(.365,.064,.062,.031),q(.373,.062,.060,.030)],mat="Burnished hide",seal=False,thick=.004)
    boot(name="Counter",profile=[q(.029,.051,.079,.022),q(.037,.052,.080,.022),q(.071,.051,.075,.022),q(.100,.046,.064,.024),q(.113,.043,.053,.025)],mat="Burnished hide",arc=[.10+(pi-.20)*i/20 for i in range(21)],seal=False,thick=.004)
c=V((0,.020,1.665)); scalp=[]
for i in range(17):
    row=[]
    for a in angles:
        t=i/16; l=.025+t*(1.17+.97*((1-sin(a))/2)**1.8-.33*cos(a)**10)
        d=V((cos(a)*sin(l),-sin(a)*sin(l),cos(l))); hit=base["tree"].ray_cast(c+.20*d,-d,.199)[0]
        row.append(c+d*((hit-c).dot(d)+.003 if hit is not None else .074))
    scalp.append(row)
surface(name="SM_Hair_TempleNape",rows=list(reversed(scalp)),mat="Hair",thick=.0025)
def g(x,y,z,w,d): return dict(p=V((x,y,z)),w=w,d=d)
for j in range(5):
    y=-.050+j*.034; dz=[0,.003,.008,.020,.038][j]
    guides=[g(.065,y+.007,1.727-dz*.64,.009,.009),g(.031,y-.005,1.749-dz*.57,.024,.016),g(-.017,y-.012,1.763-dz*.71,.032,.019),g(-.056,y-.007,1.776-dz*.80,.029,.017),g(-.082,y+.004,1.756-dz,.023,.014),g(-.090,y+.018,1.729-dz*.87,.013,.010),g(-.077,y+.025,1.712-dz*.75,.003,.003)]
    rows=[]
    for i,q0 in enumerate(guides):
        a=(guides[min(i+1,6)]["p"]-guides[max(i-1,0)]["p"]).normalized(); u=V((0,0,1)).cross(a).normalized(); v=a.cross(u)
        rows.append([q0["p"]+q0["w"]*(cos(t)+.14*sin(2*t))*u+q0["d"]*(sin(t)-.22*cos(t)**2)*v for t in angles])
    surface(name="SM_Hair_RolledCurl"+str(j+1),rows=rows,mat="Sweep" if j in (0,2,4) else "Hair",seal=True,sub=2)
cloud=[p for o in col_export.all_objects if o.type=="MESH" and not o.hide_render for p in bt.evaluated_world_vertices(obj=o)]
LANDMARKS["ground_measured"]=tuple(min(cloud,key=lambda p:p.z)); LANDMARKS["crown_measured"]=tuple(max(cloud,key=lambda p:p.z))
scene["Tarin_Phase1_measurements"]=json.dumps(dict(landmarks=LANDMARKS,height_m=LANDMARKS["crown_measured"][2]-LANDMARKS["ground_measured"][2]))