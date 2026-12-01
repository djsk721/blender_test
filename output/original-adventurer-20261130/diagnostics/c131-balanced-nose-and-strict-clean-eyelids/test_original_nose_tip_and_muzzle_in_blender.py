from itertools import product
from math import exp
from mathutils import Vector
from mathutils.bvhtree import BVHTree

def smooth(x,a,b):
    t=max(0.,min(1.,(x-a)/(b-a)))
    return t*t*(3-2*t)
def bell(x,a,s):return exp(-.5*((x-a)/s)**2)

def field(gain):
    offsets={}
    for i,(x,y,z) in enumerate(p):
        if not (-.104<y<-.015 and 1.551<z<1.658 and abs(x)<.066):continue
        u=abs(x)
        broad=smooth(y,-.104,-.083)*(1-smooth(y,-.044,-.015))
        peak=2.85*bell(z,1.621,.00465)*(1-smooth(u,.0058,.0159))
        bridge=-1.63*bell(z,1.646,.0058)*(1-smooth(u,.0040,.0138))
        cheek=-1.64*bell(z,1.624,.0084)*bell(u,.037,.011)*smooth(u,.016,.026)*(1-smooth(u,.054,.066))
        alar_hold=1-bell(z,1.618,.0055)*bell(u,.0151,.0037)
        upper_lip=.95*bell(z,1.586,.0030)*(1-smooth(u,.013,.027))
        lower_lip=.77*bell(z,1.575,.0034)*(1-smooth(u,.016,.030))
        philtrum=-.39*bell(z,1.593,.0034)*bell(u,.0041,.0038)
        fold=-.82*bell(z,1.565,.0057)*(1-smooth(u,.012,.03))
        corner=.71*bell(u,.022,.0052)*bell(z,1.5827,.0051)
        dy=round(gain*broad*(peak+bridge+cheek*alar_hold+upper_lip+lower_lip+philtrum+fold)*1000)
        dz=round(gain*broad*corner*1000)
        if max(abs(dy),abs(dz))>1:offsets[i]=Vector((0,dy,dz))*1e-6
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
        vertices,_,_,_,T=mesh_eval(body)
        new_pairs=sorted(pairs(vertices)-old_pairs)
        mouth=check_mouth(T)
        prof=profile(T)
        row={'gain':gain,'native_scope':len(values),'new_polygon_overlap_candidates':new_pairs,'mouth_rays':mouth,
             'fixed_profile_y_changes_mm':{k:v-source_profile[k] for k,v in prof.items() if k in source_profile}}
        if not new_pairs and all(not d['new_deep_rays'] for d in mouth.values()) and not rendered:
            row['body_world_offsets_um']={i:[round(a*1e6) for a in v] for i,v in values.items()}
            row['clay']=bt.render_standard_views(scene,diagnostic_render_dir,'balanced_nose_and_muzzle',views=['face_front','face_side','face_three_quarter'],
                       res=(480,600),samples=8,focus_boxes=bc.face_focus_boxes(scene),use_gpu=True,mode='clay',verify_framing=True,comparison_bounds=frame)['renders']
            rendered=True
        rows.append(row)
finally:
    body.shape_key_remove(key)
    bpy.context.view_layer.update()
with open(report_path,'x') as f:json.dump({'source_fixed_profile_mm':source_profile,'trials':rows},f,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'rendered':rendered}))
