from math import sin, cos, pi, sqrt, exp
from mathutils.bvhtree import BVHTree
V = Vector
body = bpy.data.objects["SM_BaseBody"]
def sample(*, obj):
    q=bpy.context.evaluated_depsgraph_get(); e=obj.evaluated_get(q); m=e.to_mesh()
    p=[e.matrix_world @ v.co for v in m.vertices]; f=[tuple(x.vertices) for x in m.polygons]; e.to_mesh_clear()
    return p,BVHTree.FromPolygons(p,f)
P,skin=sample(obj=body)
_,wooltree=sample(obj=bpy.data.objects["SM_Top_Wool"])
_,trousers=sample(obj=bpy.data.objects["SM_Bottom_Twill"])
_,oldcoat=sample(obj=bpy.data.objects["SM_Top_WeatherCoat"])
boots={k:sample(obj=bpy.data.objects["SM_Boot_Climber_"+k])[0] for k in ("L","R")}
for o in list(col_export.all_objects):
    if o.name.startswith(("SM_Hair_","SM_Glove_","SM_Boot_","SM_Bottom_CoatSkirt_")) or o.name in {"SM_Top_WeatherCoat","SM_Belt_Waist"}:
        bt.remove_object_if_exists(name=o.name)
def material(*, name, color, rough, kind):
    return bpy.data.materials.get(name) or bt.make_pbr_material(name=name,base_color=color,roughness=rough,surface_type=kind)
hair=material(name="MAT_Tarin_Aubergine",color="#392C42",rough=.51,kind="hair")
hi=material(name="Tarin | Swept aubergine",color="#45344D",rough=.48,kind="hair")
canvas,bind,hide,edge,rubber=[bpy.data.materials["Tarin | "+k] for k in ("Oxide canvas","Dyed binding","Umber leather","Burnished hide","Soot rubber")]
def surface(*, name, rows, mats, wrap=False, closed=False, lid=False, flip=False, thick=0, bands=None, sub=0):
    n=len(rows[0]); w=n if wrap else n-1; nr=len(rows)
    faces=[(i*n+j,i*n+(j+1)%n,(i+1)*n+(j+1)%n,(i+1)*n+j) for i in range(nr-1) for j in range(w)]
    if closed or lid: faces.append(tuple(reversed(range(n))))
    if closed: faces.append(tuple((nr-1)*n+j for j in range(n)))
    m=bpy.data.meshes.new(name=name); m.from_pydata([p for row in rows for p in row],[],[f[::-1] for f in faces] if flip else faces); m.update()
    if closed:
        bm=bmesh.new(); bm.from_mesh(m); bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces)); bm.to_mesh(m); bm.free()
    o=bpy.data.objects.new(name=name,object_data=m); col_export.objects.link(o)
    for mat in mats: m.materials.append(mat)
    uv=m.uv_layers.new(name="Pattern")
    for p in m.polygons:
        i=p.index//w; p.use_smooth=i<nr-1
        if bands: p.material_index=bands[min(i,len(bands)-1)] if i<nr-1 else bands[0 if i==nr-1 else -1]
        for l in p.loop_indices:
            r,j=divmod(m.loops[l].vertex_index,n)
            uv.data[l].uv=((j if j or not wrap or p.index%w!=w-1 else w)/w,r/(nr-1)) if i<nr-1 else (.5+.46*sin(2*pi*j/n),.5+.46*cos(2*pi*j/n))
    if sub:
        q=o.modifiers.new(name="Form smoothing",type="SUBSURF"); q.levels=sub; q.render_levels=sub
    if thick:
        q=o.modifiers.new(name="Bound thickness",type="SOLIDIFY"); q.thickness=thick; q.offset=-.5; q.material_offset_rim=len(mats)-1
    return o
def interp(*, x, keys, vals):
    for i in range(len(keys)-1):
        if x<=keys[i+1]: return vals[i]+(vals[i+1]-vals[i])*max(0,(x-keys[i])/(keys[i+1]-keys[i]))
    return vals[-1]
def outfit(*, z,a):
    k=[.76,.83,.94,1.02,1.10,1.20,1.33,1.40,1.46,1.514]
    rx=interp(x=z,keys=k,vals=[.175,.177,.174,.155,.151,.168,.191,.192,.154,.061])
    ry=interp(x=z,keys=k,vals=[.115,.119,.125,.112,.102,.108,.123,.123,.101,.061])
    c=V((0,.022,z)); d=V((rx*sin(a),-ry*cos(a),0)); u=d.normalized()
    tree=trousers if z<1.01 else wooltree
    h,_,_,_=tree.ray_cast(c+u*.26,-u,.259) if z<1.01 else tree.ray_cast(c,u,d.length+.026)
    r=max(d.length,(h-c).length+.009) if h is not None else d.length
    return c+u*(r+.0019*sin(5*a+.4)*sin(12*z))
panels=[]
for name,s in {"L":1,"R":-1}.items():
    for lower in (False,True):
        rows=[]
        for i in range(23):
            t=i/22; row=[]
            for j in range(45):
                u=j/44; lo=.24-.165*t if lower else .082+.52*t**5
                hi_a=pi-(.105-.081*t if lower else .012)
                a=lo+(hi_a-lo)*u
                z=.766+.017*cos(a)**2*(1-t)+.267*t if lower else 1.012+t*(.502-.137*sin(a)**10)
                row.append(outfit(z=z,a=s*a))
            rows.append(row)
        o=surface(name=("SM_Bottom_CoatSkirt_" if lower else "SM_Top_WeatherCoat_")+name,rows=rows,mats=[canvas,bind],flip=s<0,thick=.004,bands=[1]+[0]*21)
        panels.append(o)
        if lower:
            g=o.vertex_groups.new(name="PIN_Cloth")
            for i in range(17,23): g.add(index=list(range(i*45,(i+1)*45)),weight=((i-16)/6)**2,type="REPLACE")
def beltrow(*, t):
    return [outfit(z=.996+.058*t+.007*sin(a),a=a)+.006*V((sin(a),-cos(a),0)) for a in [2*pi*j/80 for j in range(80)]]
surface(name="SM_Belt_Waist",rows=[beltrow(t=i/8) for i in range(9)],mats=[hide,edge],wrap=True,thick=.005,bands=[1,0,0,0,0,0,0,1])
vs=[]; fs=[]
for o in panels:
    start=len(vs); vs.extend(v.co.copy() for v in o.data.vertices); fs.extend(tuple(start+i for i in p.vertices) for p in o.data.polygons)
newcoat=BVHTree.FromPolygons(vs,fs)
for o in list(col_export.all_objects):
    if not o.name.startswith(("SM_Belt_CrossHarness","SM_Belt_HarnessWelt","SM_Top_Closure")): continue
    mw=o.matrix_world; inv=mw.inverted()
    for v in o.data.vertices:
        p=mw @ v.co; s=-1 if p.y<.022 else 1; c=V((p.x,s*.35,p.z)); d=V((0,-s,0))
        a,*_=oldcoat.ray_cast(c,d,.35); b,*_=newcoat.ray_cast(c,d,.35)
        if a is not None and b is not None: p.y+=max(-.020,min(.020,b.y-a.y)); v.co=inv @ p
c=V((0,.020,1.666))
def scalp(*, a,t):
    limit=1.18+.99*((1-cos(a))/2)**1.65+.055*sin(a)**2
    l=t*limit; d=V((sin(a)*sin(l),-cos(a)*sin(l),cos(l)))
    h,*_=skin.ray_cast(c+.18*d,-d,.175)
    return (h if h is not None else c+.082*d)+d*(.003+.003*t)
cap=surface(name="SM_Hair_TempleNape",rows=[[scalp(a=2*pi*j/72,t=.005+.995*i/22) for j in range(72)] for i in range(23)],mats=[hair],wrap=True,lid=True,flip=True,thick=.003)
for j,cy,width,peak in [(0,-.041,.028,1.789),(1,.005,.033,1.790),(2,.046,.032,1.783)]:
    rows=[]
    for i in range(33):
        t=i/32; x=.061-.142*t; dy=cy-.018*sin(pi*t)+.026*t*t
        w=width*max(.022,sin(pi*t)**.66); hump=exp(-((x+.025)/.041)**2)
        top=1.726+(peak-1.726)*hump+.008*sin(pi*t)*(1-hump)
        rows.append([V((x,dy+w*cos(a),top-(.009+.030*sin(pi*t))*(.5-.5*sin(a)))) for a in [2*pi*k/24 for k in range(24)]])
    surface(name="SM_Hair_SweptCurl"+str(j+1),rows=rows,mats=[hi if j==0 else hair],wrap=True,closed=True)
LANDMARKS={"ground":(0,0,0),"chin":(0,-.05,1.54),"hip":(0,.022,.94)}
for side,s in {"L":1,"R":-1}.items():
    sh,el,wr=[V((s*x,y,z)) for x,y,z in [(.1896,.0512,1.4614),(.4317,.0751,1.3107),(.6531,.0137,1.1031)]]
    f=(wr-el).normalized(); u=V((.72*s,.32,.65)); u=(u-f*u.dot(f)).normalized(); n=u.cross(f)*s
    def palm(*, t,x,y): return wr+f*t+u*x+n*y
    surface(name="SM_Glove_Palm_"+side,rows=[[palm(t=t,x=rx*sin(a),y=ry*cos(a)) for a in [2*pi*j/24 for j in range(24)]] for t,rx,ry in [(-.020,.032,.027),(-.016,.034,.028),(.002,.031,.026),(.029,.037,.025),(.056,.042,.022),(.072,.038,.016),(.077,.030,.011)]],mats=[hide,edge],wrap=True,closed=True,bands=[1,1,0,0,0,0],sub=1)
    for j in range(5):
        x=[-.027,-.008,.011,.029,-.032][j]; t=[.064,.071,.071,.064,.023][j]; ln=[.067,.073,.067,.053,.052][j]; spread=[-.008,-.001,.004,.013,-.040][j]
        pts=[palm(t=t+ln*a,x=x+spread*b,y=y) for a,b,y in [(0,0,0),(.33,.42,.002),(.61,.72,.010),(.87,.93,.022),(1,1,.027)]]
        r=.0125 if j==4 else .0097 if j<3 else .0085
        o=bt.create_tube_along_curve(name="SM_Glove_Digit"+str(j+1)+"_"+side,points=pts,radii=[r,r,r*.88,r*.79,r*.62],segments=12,cap_ends=True,smooth=True,subsurf=1,collection=col_export); o.data.materials.append(hide)
    floor=[p for p in boots[side] if p.z<.034]; front=min(p.y for p in floor)-.006; rear=max(p.y for p in floor)+.005; fy=(front+rear)/2; length=(rear-front)/2
    keys=[0,.003,.012,.016,.022,.038,.057,.079,.108,.13,.168,.22,.28,.33,.352,.356,.375,.381]
    widths=[.058,.061,.061,.061,.058,.057,.053,.045,.040,.039,.042,.052,.064,.062,.057,.062,.063,.059]
    depths=[length-.002,length,length,length,length-.003,length-.009,length-.027,length-.053,.047,.042,.044,.052,.064,.063,.056,.060,.060,.056]
    def boot(*, z,a,gap=0):
        y=interp(x=z,keys=[0,.045,.105,.13,.28,.381],vals=[fy,fy,.011,.027,.037,.025])
        w=interp(x=z,keys=keys,vals=widths)+gap; d=interp(x=z,keys=keys,vals=depths)+gap
        return V((s*(.12+.087*(.025-y+d*cos(a))*max(0,1-z/.15))+w*sin(a)*(1+.09*cos(a)),y-d*cos(a),z))
    surface(name="SM_Boot_Climber_"+side,rows=[[boot(z=z,a=2*pi*j/64) for j in range(64)] for z in keys],mats=[hide,edge,rubber],wrap=True,closed=True,sub=1,bands=[2,2,2,1]+[0]*10+[1]*3)
    surface(name="SM_Boot_HeelCounter_"+side,rows=[[boot(z=.021+t*(.069-.037*((j-16)/16)**2),a=pi+1.01*(j-16)/16,gap=.0032) for j in range(33)] for t in [0,.15,.4,.65,.87,1]],mats=[edge],thick=.002)
    mw=body.matrix_world; iv=mw.inverted()
    for v in body.data.vertices:
        p=mw @ v.co
        if p.x*s<=0: continue
        d=p-wr; a=d.dot(f)
        if a>.012 and abs(p.x)>.59 and .81<p.z<1.18:
            b=1-exp(-(a-.012)/.022); p=p-f*((a-.012)*b*.88)-(u*d.dot(u)+n*d.dot(n))*(.70*b)
        elif p.z<.05: p.z+=.019*(1-p.z/.05)**2
        elif abs(p.x)<.17 and 1.04<p.z<1.23: p.x+=s*.006*sin(pi*(p.z-1.04)/.19)**2
        v.co=iv @ p
    for k,q in {"shoulder":sh,"elbow":el,"wrist":wr,"knee":(s*.0985,.0243,.49),"ankle":(s*.12,.027,.13)}.items(): LANDMARKS[k+"_"+side]=tuple(q)
bpy.context.view_layer.update()
H=[p for o in col_export.all_objects if o.name.startswith("SM_Hair_") for p in bt.evaluated_world_vertices(obj=o)]
LANDMARKS["crown"]=tuple(max(H,key=lambda p:p.z))
print(json.dumps({"landmarks":LANDMARKS,"sole_z":{k:min(p.z for p in bt.evaluated_world_vertices(obj=bpy.data.objects["SM_Boot_Climber_"+k])) for k in ("L","R")},"heads_tall":LANDMARKS["crown"][2]/(LANDMARKS["crown"][2]-LANDMARKS["chin"][2])}))