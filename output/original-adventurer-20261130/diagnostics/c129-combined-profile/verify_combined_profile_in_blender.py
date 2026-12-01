from math import exp
from mathutils import Vector
from mathutils.bvhtree import BVHTree

def mix01(x,a,b):
    t=max(0.,min(1.,(x-a)/(b-a)))
    return t*t*(3-2*t)
def bell(x,c,r):return exp(-.5*((x-c)/r)**2)
def hit(T,x,z):return T.ray_cast(Vector((x,-.212,z)),Vector((0,1,0)),.335)[0]

combined=json.load(open(combined_candidate))
written={int(i):Vector(d) for i,d in combined['SM_BaseBody']['Tarin_SeatedCanthiDorsalBridgeAndChin'].items()}
assert len(written)>260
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
variants={'seated_canthi_bridge_and_chin':None}
out=[]
previous=set()
try:
    for name,conf in variants.items():
        offsets=written
        for i in previous|offsets.keys():key.data[i].co=base_keys.data[i].co+basis_inverse@offsets.get(i,Vector())*.000001
        previous=set(offsets)
        body.update_tag(refresh={'DATA'})
        bpy.context.view_layer.update()
        q,_,_,_,T=mesh_eval(body)
        overlaps=sorted(pairs(q)-orig)
        rail=mouth_witness(T)
        scope={i for i,t in enumerate(tri) if offsets.keys()&set(t)}
        normal_pairs=[(face_area(p,i),face_area(q,i)) for i in scope]
        dot=min(a.normalized().dot(b.normalized()) for a,b in normal_pairs)
        row={'profile':name,'fixed_profile_y_mm':sections(T),'max_delta_mm':max(d.length for d in offsets.values())*.001,
             'new_native_polygon_candidates':overlaps,'removed_native_polygon_candidates':sorted(orig-pairs(q)),'min_dot':dot,'mouth_closure':rail}
        if not overlaps and rail['new_deep_rays']==0 and dot>.52:
            row['body_world_offsets_um']={i:[round(a) for a in off] for i,off in offsets.items()}
            row['clay']=bt.render_standard_views(scene,diagnostic_render_dir,name,views=['face_front','face_side','face_three_quarter'],
                res=(480,600),samples=8,focus_boxes=bc.face_focus_boxes(scene),use_gpu=True,mode='clay',
                verify_framing=True,comparison_bounds=frame)['renders']
            row['material']=bt.render_standard_views(scene,diagnostic_render_dir,name+'_material',views=['face_front','face_side','face_three_quarter'],
                res=(480,600),samples=8,focus_boxes=bc.face_focus_boxes(scene),use_gpu=True,mode='lookdev',
                verify_framing=True,comparison_bounds=frame)['renders']
        out.append(row)
finally:
    body.shape_key_remove(key)
    bpy.context.view_layer.update()
with open(report_path,'x') as f:json.dump({'source_fixed_stations':sections(origin),'trials':out},f,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'rendered':sum('clay' in r for r in out)}))
