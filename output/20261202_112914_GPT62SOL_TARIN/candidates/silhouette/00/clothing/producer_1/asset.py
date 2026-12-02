from mathutils.bvhtree import BVHTree
from mathutils.geometry import convex_hull_2d
from math import sin, cos, pi, sqrt
V = Vector
body = bpy.data.objects["SM_BaseBody"]
dg = bpy.context.evaluated_depsgraph_get()
src = body.evaluated_get(dg); data = src.to_mesh(); mw = src.matrix_world.copy()
P = [mw @ v.co for v in data.vertices]; N = [(mw.to_3x3().inverted().transposed() @ v.normal).normalized() for v in data.vertices]
F = [tuple(p.vertices) for p in data.polygons]; src.to_mesh_clear()
skin = BVHTree.FromPolygons(P, F)
LANDMARKS = {"ground": (0,0,0)}
for side, s in {"L":1,"R":-1}.items():
    for key, xyz in {"shoulder":(.1896,.0512,1.4614),"elbow":(.4317,.0751,1.3107),"wrist":(.6531,.0137,1.1031),"knee":(.0985,.0243,.4794),"ankle":(.1249,.0271,.0996)}.items():
        LANDMARKS[key+"_"+side] = (s*xyz[0],xyz[1],xyz[2])
def point(key, side="L"): return V(LANDMARKS[key+"_"+side])
def clamp(x): return max(0.,min(1.,x))
def mat(name, hx, rough, metal=0):
    c = [int(hx[i:i+2],16)/255 for i in (0,2,4)]; rgba = tuple(v/12.92 if v<.04045 else ((v+.055)/1.055)**2.4 for v in c)+(1,)
    m = bpy.data.materials.get("Tarin | "+name) or bpy.data.materials.new(name="Tarin | "+name)
    m.diffuse_color=rgba; m.use_nodes=True; p=m.node_tree.nodes.get("Principled BSDF"); p.inputs["Base Color"].default_value=rgba; p.inputs["Roughness"].default_value=rough; p.inputs["Metallic"].default_value=metal
    return m
wool=mat("Coal wool","29262B",.87); plum=mat("Plum twill","392C42",.82); coat=mat("Oxide canvas","A4503C",.81); bind=mat("Dyed binding","733B31",.72)
hide=mat("Umber leather","49352F",.58); edge=mat("Burnished hide","694D3F",.42); sole=mat("Soot rubber","252124",.84)
iron=mat("Oxidized iron","424950",.38,.68); copper=mat("Patinated copper","6B8677",.43,.64); stitch=mat("Flax thread","AC8063",.76)
made=[]
def mesh(name, verts, faces, mats, *, marks=None, thick=0):
    bt.remove_object_if_exists(name); m=bpy.data.meshes.new(name=name); m.from_pydata(verts,[],faces); m.validate(); m.update()
    o=bpy.data.objects.new(name=name,object_data=m); col_export.objects.link(o); made.append(o)
    for a in mats: m.materials.append(a)
    for p in m.polygons:
        p.use_smooth=len(p.vertices)==4
        if marks: p.material_index=marks[p.index]
    if thick:
        q=o.modifiers.new(name="Turned edge",type="SOLIDIFY"); q.thickness=thick; q.offset=0; q.material_offset_rim=len(mats)-1
    return o
def grid(name, fn, rows, cols, mats, *, wrap=False, thick=0, marks=None, bottom=False):
    n=cols if wrap else cols+1
    verts=[fn(j/cols,i/rows) for i in range(rows+1) for j in range(n)]
    faces=[(i*n+j,i*n+(j+1)%n,(i+1)*n+(j+1)%n,(i+1)*n+j) for i in range(rows) for j in range(cols)]
    ids=[marks(i,j) if marks else 0 for i in range(rows) for j in range(cols)]
    if bottom: faces.append(tuple(reversed(range(n)))); ids.append(ids[0])
    o=mesh(name,verts,faces,mats,marks=ids,thick=thick); uv=o.data.uv_layers.new(name="GarmentUV")
    for p in o.data.polygons:
        for k,l in enumerate(p.loop_indices):
            i,j=divmod(o.data.loops[l].vertex_index,n)
            uv.data[l].uv=((j if j or p.index%cols!=cols-1 or k not in (1,2) else cols)/cols,i/rows) if len(p.vertices)==4 else (.5+.48*sin(2*pi*j/cols),.5+.48*cos(2*pi*j/cols))
    return o
def cut(name, field, gap, mats, thick):
    d=[field(v) for v in P]; pts=[]; faces=[]; lookup={}
    def idx(p):
        k=tuple(round(v,7) for v in p)
        if k not in lookup: lookup[k]=len(pts); pts.append(p)
        return lookup[k]
    for f in F:
        poly=[]
        for a,b in zip(f[-1:]+f[:-1],f):
            if (d[a]>=0)!=(d[b]>=0):
                t=d[a]/(d[a]-d[b]); poly.append(idx(P[a].lerp(P[b],t)+gap*N[a].lerp(N[b],t).normalized()))
            if d[b]>=0: poly.append(idx(P[b]+gap*N[b]))
        poly=list(dict.fromkeys(poly))
        if len(poly)>=3: faces.append(poly)
    o=mesh(name,pts,faces,mats,thick=thick); bpy.context.view_layer.objects.active=o; o.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT"); bpy.ops.uv.smart_project(island_margin=.025); bpy.ops.object.mode_set(mode="OBJECT"); o.select_set(False)
    return o
for o in list(bpy.context.selected_objects): o.select_set(False)
sh,el,wr=[point(k) for k in ("shoulder","elbow","wrist")]
def mirror(p): return V((abs(p.x),p.y,p.z))
def wrist(p): return (mirror(p)-wr).dot((wr-el).normalized())
def arm(p): return (mirror(p)-sh).dot((el-sh).normalized())
def opening(z): return .011+.061*clamp((z-1.30)/.205)**1.65
cut("SM_Top_Wool",lambda p:min(p.z-.986,1.514-p.z,.002-wrist(p)),.0045,[wool],.003)
cut("SM_Bottom_Twill",lambda p:min(p.z-.346,1.041-p.z,.24-abs(p.x)),.006,[plum],.003)
cut("SM_Glove_Climbing",lambda p:min(wrist(p)+.015,abs(p.x)-.55),.0012,[hide,edge],.0013)
upper=cut("SM_Top_WeatherCoat",lambda p:min(p.z-1.005,1.518-p.z,max(abs(p.x)-opening(p.z),p.y+.012),max(.143-abs(p.x),1.279-p.z,.044-arm(p))),.015,[coat,bind],.004)
def radial(a): return V((sin(a),-cos(a),0))
def cast(c,d,tree=skin,reach=.42):
    h,_,_,_=tree.ray_cast(c+d*reach,-d,reach)
    return (h-c).dot(d) if h is not None else 0.
def torso(a,z,g): 
    c=V((0,.016,z)); d=radial(a)
    return c+d*(cast(c,d,reach=.24)+g)
grid("SM_Collar_Standing",lambda u,v:torso(2*pi*u,1.494+.04*v-.004*max(0,cos(2*pi*u))*v,.008+.003*v),8,48,[wool,bind],wrap=True,thick=.004)
def skirt(u,v,s):
    a=s*(.21-.13*v+(pi-.26+.235*v-(.21-.13*v))*u); z=.762+.019*abs(cos(a))*(1-v)+.259*v
    c=V((0,.016,z)); d=radial(a); r0=(torso(a,1.023,.018)-V((0,.016,1.023))).length
    r=max(cast(c,d,reach=.28)+.018+.006*(1-v),r0+(.015+.032*abs(sin(a)))*(1-v))
    return c+d*(r+.004*sin(7*a+.4)*sin(pi*v))
for side,s in {"L":1,"R":-1}.items(): grid("SM_Bottom_CoatSkirt_"+side,lambda u,v:skirt(u,v,s),18,36,[coat,bind],thick=.0045)
def fitted_tree(objects):
    bpy.context.view_layer.update(); graph=bpy.context.evaluated_depsgraph_get(); vs=[]; fs=[]
    for o in objects:
        q=o.evaluated_get(graph); m=q.to_mesh(); start=len(vs); vs.extend(q.matrix_world @ v.co for v in m.vertices); fs.extend(tuple(start+i for i in p.vertices) for p in m.polygons); q.to_mesh_clear()
    return BVHTree.FromPolygons(vs,fs)
layers=fitted_tree([o for o in made if o.name.startswith(("SM_Top_","SM_Bottom_"))]+[body])
def belt(u,v):
    a=2*pi*u; d=radial(a); c=V((0,.016,.996+.052*v+.009*sin(a)))
    return c+d*(cast(c,d,layers,.27)+.005)
waist=grid("SM_Belt_Waist",belt,8,64,[hide,edge],wrap=True,thick=.006,marks=lambda i,j:int(i in (0,7)))
support=fitted_tree([body,upper,waist]+[o for o in made if o.name.startswith("SM_Bottom_CoatSkirt")])
def sling(u,v):
    a=2*pi*u; c=V((0,.016,1.247))+(v-.5)*.055*V((1.52,0,1)).normalized(); d=cos(a)*V((1,0,-1.52)).normalized()+V((0,sin(a),0))
    return c+d*(cast(c,d,support,.38)+.006)
grid("SM_Belt_CrossHarness",sling,8,96,[hide,edge],wrap=True,thick=.006,marks=lambda i,j:int(i in (0,7)))
def tube(name, pts, r, m):
    bt.remove_object_if_exists(name); return bt.create_tube_along_curve(name,points=pts,radii=[r]*len(pts),segments=8,cap_ends=True,subsurf=0,collection=col_export)
def trim(name, pts, r, m):
    o=tube(name,pts,r,m); o.data.materials.clear(); o.data.materials.append(m)
for i,v in enumerate((.16,.84)):
    trim("SM_Belt_HarnessWelt"+str(i),[sling(j/96,v)+.003*(sling(j/96,v)-V((0,.016,1.247))).normalized() for j in range(97)],.0009,stitch)
def armfit(side,t,a,g):
    c=point("shoulder",side).lerp(point("elbow",side),t); axis=(point("elbow",side)-point("shoulder",side)).normalized(); f=V((0,-1,0)); f=(f-axis*f.dot(axis)).normalized(); up=V((0,0,1)); up=(up-axis*up.dot(axis)-f*up.dot(f)).normalized(); d=cos(a)*up+sin(a)*f
    return c+d*(max(.038,cast(c,d,reach=.115))+g)
for i in range(3):
    grid("SM_Sleeve_GuardLame"+str(i+1),lambda u,v:armfit("L",.015+.207*i+.262*v+.068*abs(2*u-1),(2*u-1)*(1.94-.14*i),.026-.004*i+.005*sin(pi*v)),8,24,[iron,copper],thick=.0045)
grid("SM_Sleeve_Wrap_R",lambda u,v:armfit("R",.19+.55*v+.045*sin(2*pi*u),2*pi*u,.013+.004*cos(6*pi*v+2*pi*u)),22,32,[coat,bind],wrap=True,thick=.004)
rings=[0,.007,.016,.025,.036,.054,.079,.104,.132,.162,.202,.253,.305,.349,.369,.377,.381]
for side,s in {"L":1,"R":-1}.items():
    ankle,knee=point("ankle",side),point("knee",side); foot=V((s*.141,-.039,0)); cloud=[V((p.x-foot.x,p.y-foot.y)) for p in P if s*p.x>0 and p.z<.074]; hull=[cloud[j] for j in convex_hull_2d(cloud)]
    planes=[(a,V((b.y-a.y,a.x-b.x)).normalized()) for a,b in zip(hull,hull[1:]+hull[:1])]
    def boot(u,v):
        i=round(v*(len(rings)-1)); z=rings[i]; d=radial(2*pi*u); e=V((d.x,d.y)); r=min(a.dot(n)/n.dot(e) for a,n in planes if a.dot(n)>0 and n.dot(e)>.0001)+.009
        c=foot.lerp(ankle,clamp((z-.03)/.105)); c=c.lerp(knee,clamp((z-ankle.z)/(knee.z-ankle.z))*.78); c.z=z
        fallback=.036+.011*clamp((z-.13)/.19); g=.011+.004*clamp((z-.30)/.065)+(.004 if i in (14,15) else 0)
        fit=max(fallback,cast(c,d,reach=.108)+g)
        blend=clamp((z-.035)/.078); r=max(fit,r*(1-blend)+fit*blend) if i>3 else r+(.002 if i==2 else 0)
        return c+d*r
    grid("SM_Boot_Climber_"+side,boot,len(rings)-1,48,[hide,edge,sole],wrap=True,bottom=True,marks=lambda i,j:2 if i<2 else int(i in (2,14,15) or (3<=i<=6 and 17<=j<=30)))
def panel(name, profile, depth, loc, rot, m):
    bt.remove_object_if_exists(name); o=bt.create_beveled_panel(name,profile_2d=profile,depth=depth,location=loc,rotation=rot,bevel_width=.003,bevel_segments=2,collection=col_export); o.data.materials.append(m)
rear=belt(.54,.38); panel("SM_Acc_RearSatchel",[(-.055,-.035),(.046,-.035),(.056,-.023),(.055,.037),(-.055,.037)],.026,(rear.x,rear.y+.017,rear.z-.032),(pi/2,0,0),hide)
panel("SM_Acc_SatchelFlap",[(-.055,.021),(.055,.021),(.046,-.009),(0,-.019),(-.048,-.009)],.008,(rear.x,rear.y+.032,rear.z-.010),(pi/2,0,0),edge)
reel=belt(.22,.35); panel("SM_Acc_LineReel",[(.027*cos(j*pi/12),.027*sin(j*pi/12)) for j in range(24)],.024,tuple(reel+V((.014,-.004,-.008))),(pi/2,0,1.38),copper)
for i,(x,z) in enumerate(((.064,1.297),(.063,1.247),(.059,1.196))):
    h,_,_,_=layers.ray_cast(V((x,-.40,z)),V((0,1,0)),.38)
    if h is not None: panel("SM_Top_Closure"+str(i+1),[(-.012,-.004),(.008,-.004),(.012,0),(.008,.004),(-.012,.004)],.004,tuple(h+V((0,-.003,0))),(pi/2,0,0),copper)
scene["Tarin_ClothingRestFit"]=json.dumps({"anchors_world_m":LANDMARKS,"boot_datum_z_m":min(v.co.z for o in made if o.name.startswith("SM_Boot_") for v in o.data.vertices),"source_triangles":sum(sum(len(p.vertices)-2 for p in o.data.polygons) for o in made),"motion_clearance":"not evaluated in clothing silhouette stage"})