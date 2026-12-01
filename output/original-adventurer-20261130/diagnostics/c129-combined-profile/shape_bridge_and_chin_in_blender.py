from math import exp
from mathutils import Vector
from mathutils.bvhtree import BVHTree

def mix01(x,a,b):
    t=max(0.,min(1.,(x-a)/(b-a)))
    return t*t*(3-2*t)
def bell(x,c,r):return exp(-.5*((x-c)/r)**2)
def hit(T,x,z):return T.ray_cast(Vector((x,-.212,z)),Vector((0,1,0)),.335)[0]

def displacement(conf):
    nasal,labiomental,lip_round=conf
    form={}
    for i,q in enumerate(p):
        x,y,z=q
        mx=abs(x)
        nasal_mask=(1-mix01(mx,.0037,.0114))*mix01(z,1.632,1.637)*(1-mix01(z,1.648,1.658))
        lip_mask=(1-mix01(mx,.008,.028))*mix01(z,1.556,1.562)*(1-mix01(z,1.575,1.579))
        if nasal_mask<.001 and lip_mask<.001:continue
        s=hit(origin,x,z)
        if s is None:continue
        front=1-mix01(abs(y-s.y),.00028,.0021)
        if front<.02:continue
        d=-nasal*.001*bell(z,1.645,.0054)*nasal_mask
        d+=lip_mask*.001*(labiomental*bell(z,1.5658,.0044)+lip_round*bell(z,1.5736,.0029))
        change=int(round(d*front*1000000))
        if change:form[i]=change
    return form

base_keys=body.data.shape_keys.reference_key
basis_inverse=body.matrix_world.to_3x3().inverted()
key=body.shape_key_add(name='TMP_OriginalNasalAndLabiomentalPlane')
key.relative_key=base_keys
for i,q in enumerate(base_keys.data):key.data[i].co=q.co
key.value=1

def pairs(data):
    theta=BVHTree.FromPolygons(data,faces)
    rings=[set(f) for f in faces]
    return {tuple(sorted((i,j))) for i,j in theta.overlap(theta) if i!=j and rings[i].isdisjoint(rings[j])}

orig=pairs(p)
angles=((0,1,0),(-.4,.902,.146),(-.48,.86,.12),(.48,.86,.12))
center=Vector((0,-.076,1.5821))
def sections(T):
    cuts={}
    for x in (-.012,0.,.012):
        cuts[str(x)]=[round(hit(T,x,z).y*1000,5) for z in (1.557,1.565,1.567,1.570,1.574,1.576,1.580,1.5825,1.585,1.640,1.645,1.651)]
    return cuts

def mouth_witness(T):
    raised=0
    deepest=0.
    for a in angles:
        d=Vector(a).normalized()
        f=d.cross(Vector((0,0,1))).normalized()
        v=f.cross(d).normalized()
        for i in range(-165,166):
            for j in range(-27,28):
                start=center-d*.140+f*(i*.00016)+v*(j*.00015)
                a=origin.ray_cast(start,d,.245)[3]
                b=T.ray_cast(start,d,.245)[3]
                if a is None or a>.160:continue
                if b is None or b-a>.006:raised+=1
                if b is not None:deepest=max(deepest,b-a)
    return {'new_deep_rays':raised,'max_positive_change_mm':deepest*1000}

def face_area(T,i):
    a,b,c=[T[j] for j in tri[i]]
    return (b-a).cross(c-a)

frame={'min':[-.537,-.2685,0],'max':[.537,.2685,1.79],'center':[0,0,.895],'size':[1.074,.537,1.79]}
variants={'defined_upper_bridge_and_soft_lower_lip':(1.63,1.30,.55),'defined_nose_and_chin_planes':(2.08,1.64,.64)}
out=[]
previous=set()
try:
    for name,conf in variants.items():
        offsets=displacement(conf)
        for i in previous|offsets.keys():key.data[i].co=base_keys.data[i].co+basis_inverse@Vector((0,offsets.get(i,0)*.000001,0))
        previous=set(offsets)
        body.update_tag(refresh={'DATA'})
        bpy.context.view_layer.update()
        q,_,_,_,T=mesh_eval(body)
        overlaps=sorted(pairs(q)-orig)
        rail=mouth_witness(T)
        scope={i for i,t in enumerate(tri) if offsets.keys()&set(t)}
        normal_pairs=[(face_area(p,i),face_area(q,i)) for i in scope]
        dot=min(a.normalized().dot(b.normalized()) for a,b in normal_pairs)
        row={'profile':name,'fixed_profile_y_mm':sections(T),'max_delta_mm':max(abs(d) for d in offsets.values())*.001,
             'new_native_polygon_candidates':overlaps,'min_dot':dot,'mouth_closure':rail}
        if not overlaps and rail['new_deep_rays']==0 and dot>.65:
            row['body_world_offsets_um']={i:[0,off,0] for i,off in offsets.items()}
            row['clay']=bt.render_standard_views(scene,diagnostic_render_dir,name,views=['face_front','face_side','face_three_quarter'],
                res=(480,600),samples=8,focus_boxes=bc.face_focus_boxes(scene),use_gpu=True,mode='clay',
                verify_framing=True,comparison_bounds=frame)['renders']
        out.append(row)
finally:
    body.shape_key_remove(key)
    bpy.context.view_layer.update()
with open(report_path,'x') as f:json.dump({'source_fixed_stations':sections(origin),'trials':out},f,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'rendered':sum('clay' in r for r in out)}))
