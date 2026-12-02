from math import sin, cos, pi, sqrt
from mathutils.bvhtree import BVHTree
from mathutils.geometry import convex_hull_2d
V = Vector
body = bpy.data.objects["SM_BaseBody"]
def sample(*, obj):
    e = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()); m = e.to_mesh()
    p = [e.matrix_world @ v.co for v in m.vertices]; f = [list(face.vertices) for face in m.polygons]; e.to_mesh_clear()
    return p, BVHTree.FromPolygons(p, f)
skinpts, skin = sample(obj=body)
_, twill = sample(obj=bpy.data.objects["SM_Bottom_Twill"])
_, wool = sample(obj=bpy.data.objects["SM_Top_Wool"])
sides = {"L":1, "R":-1}
feet = {k:sample(obj=bpy.data.objects["SM_Boot_Climber_"+k])[0] for k in sides}
for o in list(col_export.all_objects):
    if o.name.startswith(("SM_Hair_", "SM_Glove_", "SM_Hand_", "SM_Boot_", "SM_Bottom_CoatSkirt_")):
        bt.remove_object_if_exists(name=o.name)
canvas, binding, hide, edge, rubber = [bpy.data.materials["Tarin | "+n] for n in ("Oxide canvas","Dyed binding","Umber leather","Burnished hide","Soot rubber")]
hair = bpy.data.materials["MAT_Tarin_Aubergine"]; sweep = bpy.data.materials["Tarin | Swept aubergine"]
def mesh(*, name, points, faces, mats, ids=None, coords=None, closed=False, sub=0, thick=0):
    m = bpy.data.meshes.new(name=name); m.from_pydata(points, [], faces); m.update()
    for mat in mats: m.materials.append(mat)
    for f in m.polygons: f.use_smooth = True; f.material_index = ids[f.index] if ids else 0
    if closed:
        b = bmesh.new(); b.from_mesh(m); bmesh.ops.recalc_face_normals(b, faces=list(b.faces)); b.to_mesh(m); b.free()
    o = bpy.data.objects.new(name=name, object_data=m); col_export.objects.link(o)
    if coords:
        uv = m.uv_layers.new(name="Pattern")
        for f in m.polygons:
            seam = max(coords[i][0] for i in f.vertices)-min(coords[i][0] for i in f.vertices) > .75 and len(f.vertices)==4
            for l in f.loop_indices:
                u,v = coords[m.loops[l].vertex_index]; uv.data[l].uv = (1 if seam and u==0 else u,v)
    else: bt.smart_uv_unwrap(obj=o)
    if sub:
        mod = o.modifiers.new(name="Cage smoothing", type="SUBSURF"); mod.levels = sub; mod.render_levels = sub
    if thick:
        mod = o.modifiers.new(name="Turned edge", type="SOLIDIFY"); mod.thickness = thick; mod.offset = -1; mod.material_offset_rim = len(mats)-1
    return o
def grid(*, name, rows, mats, wrap=False, base=False, cap=False, flip=False, band=None, **options):
    n = len(rows[0]); r = len(rows); w = n if wrap else n-1
    f = [(i*n+j,i*n+(j+1)%n,(i+1)*n+(j+1)%n,(i+1)*n+j) for i in range(r-1) for j in range(w)]
    ids = [band(i,j) if band else 0 for i in range(r-1) for j in range(w)]
    if base: f.append(tuple(reversed(range(n)))); ids.append(0)
    if cap: f.append(tuple(range((r-1)*n,r*n))); ids.append(0)
    uv = [(j/w,i/(r-1)) for i in range(r) for j in range(n)]
    return mesh(name=name,points=[p for row in rows for p in row],faces=[p[::-1] for p in f] if flip else f,mats=mats,ids=ids,coords=uv,**options)
def radial(*, center, d, tree, reach):
    p,*_ = tree.ray_cast(center+reach*d,-d,reach-.001)
    return (p-center).dot(d) if p is not None else 0
A = [2*pi*j/40 for j in range(40)]
c = V((0,.020,1.666))
def scalp(*, a,t):
    rim = 1.14+1.02*((1-cos(a))/2)**1.8-.19*sin(a)**10+.047*sin(a)
    l = .016+t*rim; d = V((sin(a)*sin(l),-cos(a)*sin(l),cos(l)))
    return c+d*(max(.062,radial(center=c,d=d,tree=skin,reach=.16))+.0034)
grid(name="SM_Hair_Taper",rows=[[scalp(a=a,t=i/14) for a in A] for i in range(15)],mats=[hair],wrap=True,base=True,flip=True,thick=.0025)
def key(*, x,y,z,w,roll): return {"p":V((x,y,z)),"w":w,"roll":roll}
for j in range(3):
    d = j*.042
    guides = [key(x=.061,y=-.029+d,z=1.736-j*.009,w=.013,roll=.20),key(x=.036,y=-.045+d,z=1.763-j*.005,w=.024,roll=.25),key(x=-.004-j*.008,y=-.050+d,z=1.785-j*.004,w=.030,roll=.12),key(x=-.037-j*.005,y=-.043+d,z=1.795-j*.004,w=.029,roll=-.19),key(x=-.072-j*.004,y=-.027+d,z=1.772-j*.007,w=.023,roll=-.48),key(x=-.091+j*.001,y=-.007+d,z=1.736-j*.014,w=.013,roll=-.65),key(x=-.080,y=.011+d,z=1.713-j*.012,w=.003,roll=-.69)]
    rows = [[g["p"]+V((.23*u*g["w"],u*g["w"],g["w"]*(u*g["roll"]-.49*u*u))) for u in (-1,-.91,-.58,0,.53,.88,1)] for g in guides]
    grid(name="SM_Hair_FoldedSweep"+str(j+1),rows=rows,mats=[sweep if j!=1 else hair],sub=2,thick=.007)
land = {"ground":(0,0,0),"hip_target":(0,.022,.94),"chin_target":(0,-.05,1.54)}
frames = {}
for k,s in sides.items():
    el,wr = V((s*.4317,.0751,1.3107)),V((s*.6531,.0137,1.1031)); f = (wr-el).normalized()
    u = V((s*.61,.49,.66)); u = (u-f*u.dot(f)).normalized(); n = u.cross(f)*s; frames[k] = (wr,f)
    land.update({"elbow_"+k:tuple(el),"wrist_"+k:tuple(wr),"ankle_target_"+k:(s*.12,.024,.13),"knee_target_"+k:(s*.104,.015,.49)})
    xs = [-.038,-.022,-.018,-.002,.002,.018,.022,.038]
    p = [wr+f*(t+(.006*(1-(x/.039)**2) if i==5 else 0))+u*x*w+n*h*sg*(1-.28*(x/.039)**2) for i,(t,w,h) in enumerate([(-.035,.88,.025),(-.023,.98,.028),(-.008,.94,.027),(.022,1,.026),(.047,1.02,.022),(.063,1,.018)]) for sg in (-1,1) for x in xs]
    faces=[]; ids=[]
    def face(*, loop, mat=0): faces.append(loop); ids.append(mat)
    def ix(*, r,b,j): return 16*r+8*b+j
    for j in range(7):
        face(loop=(j,j+1,j+9,j+8),mat=1)
    for i in range(5):
        for b in range(2):
            for j in range(7):
                a=ix(r=i,b=b,j=j); face(loop=(a,a+1,a+17,a+16),mat=int(i==0))
        for j in (0,7):
            if (i,j)!=(2,0):
                a=ix(r=i,b=0,j=j); face(loop=(a,a+8,a+24,a+16),mat=int(i==0))
    def digit(*, loop, direction, length, curl):
        pts=[p[i] for i in loop]; c0=sum(pts,V((0,0,0)))/4
        for t,w in ((.20,1.02),(.48,.96),(.75,.86),(.91,.74),(1,.36)):
            a=len(p); p.extend(c0+direction*(t*length)-n*(curl*t*t)+(v-c0)*w for v in pts)
            for j in range(4): face(loop=(loop[j],loop[(j+1)%4],a+(j+1)%4,a+j))
            loop=list(range(a,a+4))
        face(loop=loop)
    for j in range(7):
        a=80+j; loop=(a,a+1,a+9,a+8)
        if j%2: face(loop=loop)
        else: digit(loop=loop,direction=(f+u*((j-3)*.045)).normalized(),length=[.050,.059,.054,.042][j//2],curl=.013)
    digit(loop=(32,40,56,48),direction=(.46*f-.80*u-.28*n).normalized(),length=.046,curl=.008)
    mesh(name="SM_Glove_Articulated_"+k,points=p,faces=faces,mats=[hide,edge],ids=ids,closed=True,sub=2)
    old=[V((v.x,v.y)) for v in feet[k] if v.z<.052]; hull=[old[i] for i in convex_hull_2d(old)]
    center=sum(hull,V((0,0)))/len(hull)
    def cross(*, a,b): return a.x*b.y-a.y*b.x
    def outline(*, a):
        d=V((sin(a),-cos(a))); hits=[]
        for i,v in enumerate(hull):
            e=hull[(i+1)%len(hull)]-v; den=cross(a=d,b=e)
            if abs(den)>1e-9:
                t=cross(a=v-center,b=e)/den; u0=cross(a=v-center,b=d)/den
                if t>0 and -.00001<=u0<=1.00001: hits.append(t)
        return center+min(hits,default=.06)*d
    plan=[outline(a=a) for a in A]; ankle=V((s*.12,.024,0))
    grid(name="SM_Boot_StackedSole_"+k,rows=[[V((v.x,v.y,z)) if z==0 else V((*(center+(v-center)*w),z)) for v in plan] for z,w in [(0,1),(.005,1),(.011,.985),(.016,1.013),(.023,1.009),(.028,.98)]],mats=[rubber,edge,hide],wrap=True,base=True,cap=True,band=lambda i,j:[0,0,1,2,1][i])
    rows=[]
    for z,t in [(.023,1),(.032,.99),(.047,.93),(.061,.80),(.081,.57),(.105,.27),(.132,0),(.159,0),(.192,0),(.233,0),(.277,0),(.317,0),(.349,0),(.372,0),(.380,0),(.384,0)]:
        row=[]
        for a,v in zip(A,plan):
            d=V((sin(a),-cos(a),0)); c=ankle+V((0,.012*sin(pi*min(1,z/.52))**2,z))
            size=max(radial(center=c,d=d,tree=skin,reach=.125),radial(center=c,d=d,tree=twill,reach=.125),1/sqrt((d.x/.041)**2+(d.y/.047)**2))
            row.append((c+d*(size+.005+(.004 if z>=.372 else 0))).lerp(V((v.x,v.y,z)),t))
        rows.append(row)
    grid(name="SM_Boot_FittedUpper_"+k,rows=rows,mats=[hide,edge],wrap=True,sub=1,thick=.003,band=lambda i,j:int(i>=13))
    heel=[V((v.x, v.y if v.y>=center.y else center.y+(v.y-center.y)*.16)) for v in plan]; hc=sum(heel,V((0,0)))/len(heel)
    grid(name="SM_Boot_HeelCap_"+k,rows=[[V((*(hc+(v-hc)*w),z)) for v in heel] for z,w in [(.009,1.005),(.019,1.025),(.032,1.018),(.046,.973),(.053,.884)]],mats=[edge],wrap=True,base=True,cap=True)
g=body.vertex_groups.new(name="FIT_UnderGlovesBoots")
g.add(index=[v.index for v,p0 in zip(body.data.vertices,skinpts if len(skinpts)==len(body.data.vertices) else [body.matrix_world@v.co for v in body.data.vertices]) if p0.z<.123 or any(abs(p0.x)>.55 and (p0-wr).dot(f)>-.023 for wr,f in frames.values())],weight=1,type="REPLACE")
mod=body.modifiers.new(name="Covered extremities preview",type="MASK"); mod.vertex_group=g.name; mod.invert_vertex_group=True
for k,s in sides.items():
    rows=[]; ts=[0,.022,.075,.17,.29,.42,.56,.69,.81,.90,.96,1]; us=[0,.016]+[i/22 for i in range(1,22)]+[.984,1]
    for t in ts:
        row=[]
        for u in us:
            a=s*((.49-.33*t)*(1-u)+(pi-.39+.30*t)*u)
            z=(.766+.037*abs(2*u-1)**3+.012*(1-u)**3)*(1-t)+1.044*t
            c=V((0,.022,z)); d=V((sin(a),-cos(a),0))
            rx=.152+.022*sin(pi*(.15+.85*t)); ry=.106+.010*sin(pi*t)
            r=1/sqrt((d.x/rx)**2+(d.y/ry)**2)
            r=max(r,radial(center=c,d=d,tree=twill,reach=.255)+.007+.011*(1-t)**1.5,radial(center=c,d=d,tree=wool,reach=.245)+.006)
            row.append(c+d*(r+.0035*sin(3*pi*u)**2*sin(pi*t)))
        rows.append(row)
    o=grid(name="SM_Bottom_CoatSkirt_"+k,rows=rows,mats=[canvas,binding],flip=s<0,sub=1,thick=.004,band=lambda i,j:int(i==0 or j in (0,len(us)-2)))
    pin=o.vertex_groups.new(name="PIN_Cloth")
    for i,t in enumerate(ts):
        if t>.69: pin.add(index=list(range(i*len(us),(i+1)*len(us))),weight=((t-.69)/.31)**2,type="REPLACE")
bpy.context.view_layer.update()
hp=[p for o in col_export.all_objects if o.name.startswith("SM_Hair_") for p in bt.evaluated_world_vertices(obj=o)]
land["crown"]=tuple(max(hp,key=lambda p:p.z))
LANDMARKS=land