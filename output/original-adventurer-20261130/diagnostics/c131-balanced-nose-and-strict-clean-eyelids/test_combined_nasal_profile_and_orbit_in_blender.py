from itertools import product
from math import exp
from mathutils import Vector
from mathutils.bvhtree import BVHTree

def smooth(x,a,b):
    t=max(0.,min(1.,(x-a)/(b-a)))
    return t*t*(3-2*t)
def bell(x,a,s):return exp(-.5*((x-a)/s)**2)

prior=json.load(open(strict_clean_report))['ckpt_131']['form']['results'][0]
assert prior['strict_narrow_test_pass']
base_release={int(i):Vector(d)*.000001 for i,d in prior['body_world_offsets_um'].items()}

def field(gain):
    offsets=dict(base_release)
    for i,(x,y,z) in enumerate(p):
        if not (-.104<y<-.015 and 1.603<z<1.659 and abs(x)<.064):continue
        u=abs(x)
        broad=smooth(y,-.104,-.083)*(1-smooth(y,-.044,-.015))
        tight_end=smooth(z,1.603,1.611)*(1-smooth(z,1.650,1.659))
        peak=2.85*bell(z,1.621,.00465)*(1-smooth(u,.0058,.0159))
        bridge=-1.63*bell(z,1.646,.0058)*(1-smooth(u,.0040,.0138))
        cheek=-1.44*bell(z,1.624,.0084)*bell(u,.037,.011)*smooth(u,.016,.026)*(1-smooth(u,.053,.064))
        alar_hold=1-bell(z,1.618,.0055)*bell(u,.0151,.0037)
        dy=round(gain*broad*tight_end*(peak+bridge+cheek*alar_hold)*1000)
        if abs(dy)>1:offsets[i]=offsets.get(i,Vector())+Vector((0,dy,0))*1e-6
    return offsets

def pairs(points):
    tree=BVHTree.FromPolygons(points,faces)
    return {tuple(sorted((a,b))) for a,b in tree.overlap(tree) if a!=b and sets[a].isdisjoint(sets[b])}

def check_mouth(tree):
    counts={}
    for j,v in enumerate(((0,1,0),(0,.994,.109),(-.4,.902,.146),(.40,.902,.146),(-.48,.86,-.11),(.48,.86,-.11))):
        direction=Vector(v).normalized()
        h=direction.cross(Vector((0,0,1))).normalized()
        u=h.cross(direction).normalized()
        camera=Vector((0,-.076,1.5821))-direction*.14
        lost=[]
        greatest=0.
        for x,z in product(range(-175,176),range(-32,33)):
            q=camera+h*(x*.000155)+u*(z*.000150)
            a=origin.ray_cast(q,direction,.240)[3]
            b=tree.ray_cast(q,direction,.240)[3]
            if a is None or a>.160:continue
            if b is None or b>a+.017:lost.append([x,z])
            if b is not None:greatest=max(greatest,b-a)
        counts[str(j)]={'new_deep_rays':lost,'max_recession_mm':1000*greatest}
    return counts

def profile(tree):
    out={}
    for x in (0.,.004,.014,.023,.037):
        for z in (1.564,1.575,1.582,1.587,1.596,1.608,1.615,1.621,1.627,1.638,1.646):
            q=tree.ray_cast(Vector((x,-.216,z)),Vector((0,1,0)),.255)[0]
            if q is not None:out[str(x)+'/'+str(z)]=q.y*1000
    return out

basis=body.data.shape_keys.reference_key
inv=body.matrix_world.to_3x3().inverted()
key=body.shape_key_add(name='TMP_Tarin_NasalAndMuzzlePlanesV2',from_mix=False)
for i,q in enumerate(basis.data):key.data[i].co=q.co
key.relative_key=basis
key.value=1
sets=[set(p) for p in faces]
facesets=sets
patch=lambda q:8<abs(q.x)<67 and q.y<-19 and 1626<q.z<1705
def strict_orbit(positions,triangles,ids):
    active={i for i,t in enumerate(triangles) if any(patch(positions[j]) for j in t)}
    tree=BVHTree.FromPolygons(positions,triangles,all_triangles=True)
    memo={}
    def facet(idx):
        if idx not in memo:
            a,b,c=(positions[i] for i in triangles[idx])
            n=(b-a).cross(c-a)
            memo[idx]=([a,b,c],n.normalized())
        return memo[idx]
    def interval(points,origin,n,d):
        x=[(p-origin).dot(n) for p in points]
        if min(x)>=-.004 or max(x)<=.004:return None
        y=[points[i].lerp(points[j],x[i]/(x[i]-x[j])) for i,j in ((0,1),(1,2),(2,0))
           if x[i]*x[j]<=0 and abs(x[i]-x[j])>1e-10]
        return (min(y,key=d.dot),max(y,key=d.dot)) if len(y)>1 else None
    checked=set()
    observed=set()
    for a,b in tree.overlap(tree):
        ia,ib=ids[a],ids[b]
        if a==b or ia==ib or (a not in active and b not in active) or not facesets[ia].isdisjoint(facesets[ib]):continue
        k=tuple(sorted((a,b)))
        if k in checked:continue
        checked.add(k)
        qa,na=facet(a)
        qb,nb=facet(b)
        d=na.cross(nb)
        if d.length<.015:continue
        d.normalize()
        sa,sb=interval(qa,qb[0],nb,d),interval(qb,qa[0],na,d)
        if not sa or not sb:continue
        lo,hi=max(sa[0],sb[0],key=d.dot),min(sa[1],sb[1],key=d.dot)
        if (hi-lo).dot(d)>=.014 and patch((lo+hi)*.5):observed.add(tuple(sorted((ia,ib))))
    return observed

old_pairs=pairs(p)
source_profile=profile(origin)
last=set()
rows=[]
rendered=False
frame={'min':[-.537,-.2685,0],'max':[.537,.2685,1.79],'center':[0,0,.895],'size':[1.074,.537,1.79]}
try:
    for gain in (1.14,1.,.82,.65):
        values=field(gain)
        for i in last|values.keys():key.data[i].co=basis.data[i].co+inv@values.get(i,Vector())
        last=set(values)
        body.update_tag(refresh={'DATA'})
        bpy.context.view_layer.update()
        vertices,evaluated_triangles,triangle_polygons,_,T=mesh_eval(body)
        strict=sorted(strict_orbit([x*1000 for x in vertices],evaluated_triangles,triangle_polygons))
        new_pairs=sorted(pairs(vertices)-old_pairs)
        mouth=check_mouth(T)
        prof=profile(T)
        row={'gain':gain,'native_scope':len(values),'new_polygon_overlap_candidates':new_pairs,'all_strict_orbital_transverse_pairs':strict,'mouth_rays':mouth,
             'fixed_profile_y_changes_mm':{k:v-source_profile[k] for k,v in prof.items() if k in source_profile}}
        if not new_pairs and not strict and all(not d['new_deep_rays'] for d in mouth.values()) and not rendered:
            row['body_world_offsets_um']={i:[round(a*1e6) for a in v] for i,v in values.items()}
            row['clay']=bt.render_standard_views(scene,diagnostic_render_dir,'balanced_nose_and_strict_clean_eyelids',views=['face_front','face_side','face_three_quarter'],
                       res=(480,600),samples=8,focus_boxes=bc.face_focus_boxes(scene),use_gpu=True,mode='clay',verify_framing=True,comparison_bounds=frame)['renders']
            rendered=True
        rows.append(row)
finally:
    body.shape_key_remove(key)
    bpy.context.view_layer.update()
with open(report_path,'x') as f:json.dump({'source_fixed_profile_mm':source_profile,'trials':rows},f,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'rendered':rendered}))
