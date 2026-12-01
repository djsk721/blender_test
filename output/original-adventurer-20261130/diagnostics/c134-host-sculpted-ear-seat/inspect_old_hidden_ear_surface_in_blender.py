from statistics import median
from itertools import product
from pathlib import Path
from collections import Counter

def smooth(a,lo,hi):
    t=max(0.,min(1.,(a-lo)/(hi-lo)))
    return t*t*(3-2*t)
def fade(t,a,b,c,d):return smooth(t,a,b)*(1-smooth(t,c,d))

from math import exp

ears={s:scene.objects['SM_Ear_ConchaHelix_'+side] for s,side in ((1,'L'),(-1,'R'))}
ear_original={s:mesh_eval(o) for s,o in ears.items()}
assert all(len(v[0])==770 for v in ear_original.values())
zero=Vector((0,0,0))
base_contact=json.load(open(attribution))['ckpt_134']['form']

hair={o.name:mesh_eval(o)[-1] for o in scene.objects if o.type=='MESH' and o.name.startswith('SM_Hair_')}

def side_ray(s,t,y,z):
    return t.ray_cast(Vector((.15*s,y,z)),Vector((-s,0,0)),.14)[0]

from math import cos,sin,pi
from statistics import median

connect={i:set() for i,q in enumerate(p)}
for f in faces:
    for i,j in zip(f,f[1:]+f[:1]):
        connect[i].add(j)
        connect[j].add(i)

supports={}
for i,q in enumerate(p):
    x,y,z=q
    side=1 if x>=0 else -1
    if not (.060<abs(x)<.097 and .008<y<.054 and 1.611<z<1.659):continue
    toward=Vector((-side,0,0))
    first,normal,idx,_=origin.ray_cast(Vector((side*.15,y,z)),toward,.134)
    if first is None:continue
    edge=fade(y,.008,.018,.043,.054)*fade(z,1.611,1.619,1.641,1.659)
    # Exclude the inner backface but allow the sculpt to follow the supporting
    # half of a visible fold as well as its projecting cap.
    measured=1-smooth(abs(x-first.x),.0017,.0093)
    if edge*measured>.012:supports[i]=(side,edge*measured,0.)
area=set(supports)

def robust_target(side,y,z,radius):
    ring=[]
    for r in (.65,1,1.36):
        for j in range(12):
            theta=j*pi/6
            a=side_ray(side,origin,y+radius*r*cos(theta),z+radius*r*sin(theta))
            if a is not None:ring.append(abs(a.x))
    return median(ring) if ring else None

shape_cache={i:robust_target(side,p[i].y,p[i].z,.0080) for i,(side,_,_) in supports.items()}
edges=sorted({tuple(sorted((i,j))) for i in supports for j in connect[i]})

def level(depth,strength):
    out={}
    for i,(side,w,_) in supports.items():
        anchor=shape_cache[i]
        if anchor is None:continue
        move=min(depth,max(-depth*.18,abs(p[i].x)-anchor))*w*strength
        # A spatial smoothing of the exposed heel evens the base of the lobe.
        out[i]=Vector((-side*move,0,0))
    for step in range(52):
        for a,b in edges if step%2==0 else reversed(edges):
            u=out.get(a,zero);v=out.get(b,zero);q=(v-u)
            limit=(p[a]-p[b]).length*.27
            if q.length<=limit+2e-8:continue
            adjust=q*(1-limit/q.length)
            if a in out and b in out:out[a]+=.5*adjust;out[b]-=.5*adjust
            elif a in out:out[a]+=adjust
            elif b in out:out[b]-=adjust
    return out

active={i for i,t in enumerate(tri) if set(t)&supports.keys()}
faces_scope={tri_ids[i] for i in active}
fs=[set(f) for f in faces]
def nonadj(tree,ids):
    return {tuple(sorted((ids[a],ids[b]))) for a,b in tree.overlap(tree)
           if ids[a]!=ids[b] and (ids[a] in faces_scope or ids[b] in faces_scope) and fs[ids[a]].isdisjoint(fs[ids[b]])}
source_pairs=nonadj(origin,tri_ids)
def face_normal(points,i):
    a,b,c=(points[j] for j in tri[i])
    return (b-a).cross(c-a)
prior_norm={i:face_normal(p,i) for i in active}
prior_norm={i:n for i,n in prior_norm.items() if n.length>1e-11}
keys={}
for o in [body,*ears.values()]:
    basis=o.data.shape_keys.reference_key
    key=o.shape_key_add(name='TMP_IntegratedEarSeat',from_mix=False)
    key.relative_key=basis
    for i,v in enumerate(basis.data):key.data[i].co=v.co
    key.value=1
    keys[o.name]=(basis,key,o.matrix_world.to_3x3().inverted())

camera_bank={}
for s in ears:
    anchor=Vector((s*.069,.0297,1.650))
    for title,offset in (('profile',(s*.906681132317,0,.004317529202)),
                        ('quarter',(s*.598409547329,-.670944037914,.008635058403))):
        camera=Vector((.00001372396946,.008266426623,1.640435379744))+Vector(offset)
        q=anchor-camera
        direction=q.normalized()
        h=direction.cross(Vector((0,0,1))).normalized()
        v=h.cross(direction).normalized()
        samples=[]
        for i,j in product(range(-64,65),range(-100,101)):
            ray=(q+h*i*.00031+v*j*.00031).normalized()
            hair_info=[(a,ob) for ob,tree in hair.items() if (a:=tree.ray_cast(camera,ray,1.2)[3]) is not None]
            samples.append((ray,min(hair_info) if hair_info else None))
        camera_bank[s,title]=(camera,samples)

def show(body_tree,ey,all_banks=camera_bank):
    data={}
    for (s,view),(cam,samples) in all_banks.items():
        count=Counter()
        for ray,block in samples:
            q,n,f,rel=ey[s].ray_cast(cam,ray,1.2)
            if q is None:continue
            count['ear_total']+=1
            head=body_tree.ray_cast(cam,ray,1.2)[3]
            if head is not None and head<rel-.00004 and (block is None or head<=block[0]):
                count['body_front']+=1
            elif block is not None and block[0]<rel-.00004:
                count[block[1]]+=1
            else:
                count['exposed_lower' if q.z<1.648 else 'exposed_upper']+=1
        data[str(s)+'/'+view]={name:.31**2*x for name,x in count.items()}
    return data

def arc_field(sign,depth,rounding,gain):
    points=ear_original[sign][0]
    shape=[.07,.16,.29,.48,.73,.96,1.0,.84,.50,.20,.03,0.]
    rows=[]
    need=[]
    for k in range(64):
        q=points[6*64+k]
        yy=q.y
        zz=q.z+depth*.001
        cover=side_ray(sign,origin,yy,zz)
        weight=1-smooth(q.z,1.637,1.649)
        # The measured head surface determines seat depth along the lower rim.
        cover_x=abs(cover.x) if cover is not None else .072
        n=min(.0102,max(.0,cover_x-abs(q.x)+.00135))
        need.append(n*weight)
    def smoothed(column):
        weights=(1,2,3,4,5,4,3,2,1)
        return sum(w*need[(column+j-4)%64] for j,w in enumerate(weights))/sum(weights)
    for i,q in enumerate(points):
        if i>=768:
            rows.append(zero);continue
        r,j=divmod(i,64)
        ring=points[r*64:(r+1)*64]
        middle=sum((ring[(j+k)%64]*w for k,w in ((-4,1),(-2,2),(0,4),(2,2),(4,1))),Vector())*.10
        lower=1-smooth(q.z,1.634,1.649)
        form=shape[r]
        soften=(middle-q)*(rounding*lower*form)
        move=soften+Vector((sign*smoothed(j)*gain*form,0,.001*depth*lower*form))
        rows.append(move)
    return rows

def apply(body_field,depth,rounding,gain):
    b,k,m=keys[body.name]
    for i in supports:k.data[i].co=b.data[i].co+m@body_field.get(i,zero)
    body.update_tag(refresh={'DATA'})
    permitted={}
    for sign,ob in ears.items():
        ref,key,inv=keys[ob.name]
        recipe={}
        for i,move in enumerate(arc_field(sign,depth,rounding,gain)):
            move=Vector(tuple(round(x*1e6)*.000001 for x in move))
            if move.length>1e-6:recipe[i]=move
            key.data[i].co=ref.data[i].co+inv@move
        ob.update_tag(refresh={'DATA'})
        permitted[sign]=recipe
    bpy.context.view_layer.update()
    return mesh_eval(body),{s:mesh_eval(ob) for s,ob in ears.items()},permitted

starting=show(origin,{s:r[-1] for s,r in ear_original.items()})
rows=[]
staged=[]
ranked=[]
root0={s:len(origin.overlap(r[-1])) for s,r in ear_original.items()}
def ear_self(data):
    q,t,ids,g,tree=data
    sets=[set(v) for v in g]
    return {tuple(sorted((ids[a],ids[b]))) for a,b in tree.overlap(tree)
            if ids[a]!=ids[b] and sets[ids[a]].isdisjoint(sets[ids[b]])}
base_ear_pairs={s:ear_self(data) for s,data in ear_original.items()}

frame={'min':[-.537,-.2685,0],'max':[.537,.2685,1.79],'center':[0,0,.895],'size':[1.074,.537,1.79]}
try:
    visibility={s:o.hide_render for s,o in ears.items()}
    for ear in ears.values():ear.hide_render=True
    source_host=bt.render_standard_views(scene,diagnostic_render_dir,'source_host_surface_without_ear_mesh',
        views=['face_side','face_three_quarter'],res=(480,600),samples=8,focus_boxes=bc.face_focus_boxes(scene),
        use_gpu=True,mode='clay',verify_framing=True,comparison_bounds=frame)['renders']
    for s,ear in ears.items():ear.hide_render=visibility[s]
    for label,tuck,rise,fair,gain in (('lobe_at_smoothed_head_attachment',.0048,2.7,.61,1.10),
                                         ('short_integrated_lobe',.0065,2.5,.63,1.04),
                                         ('broader_lower_lobe',.0071,2.6,.70,1.21),
                                         ('native_ear_host_relief',.0039,2.2,.48,1.04)):
        field=level(tuck,1.)
        (q,t,ids,ff,new),actual,replay=apply(field,rise,fair,gain)
        assert ff==faces
        nr={i:face_normal(q,i) for i in prior_norm}
        dot=min(n.normalized().dot(prior_norm[i].normalized()) for i,n in nr.items())
        minimum=min(n.length/prior_norm[i].length for i,n in nr.items())
        pairs=sorted(nonadj(new,ids)-source_pairs)
        vis=show(new,{s:r[-1] for s,r in actual.items()})
        root={s:len(new.overlap(r[-1])) for s,r in actual.items()}
        ear_added={s:sorted(ear_self(r)-base_ear_pairs[s]) for s,r in actual.items()}
        shift=sum(sum(v for key,v in hits.items() if key.startswith('exposed_')) for hits in vis.values())-sum(sum(v for key,v in hits.items() if key.startswith('exposed_')) for hits in starting.values())
        row={'label':label,'body_tuck_mm':tuck*1000,'lower_ear_rise_mm':rise,'lower_ear_fairing':fair,'lobe_advance_gain':gain,'minimum_skin_normal_dot':dot,'minimum_skin_area_ratio':minimum,'new_skin_self_overlaps':pairs,
            'root_contact_pairs':{s:[root0[s],n] for s,n in root.items()},'new_ear_mesh_self_overlaps':ear_added,'combined_visible_ear_area_gain_mm2':shift,
            'visible_ear_and_primary_occluder_mm2':vis,'body_controls':len(field),'peak_skin_tuck_mm':max(v.length for v in field.values())*1000}
        rows.append(row)
        if not pairs and all(not x for x in ear_added.values()) and dot>=.45 and minimum>=.49 and all(.65*root0[s]<root[s]<2.05*root0[s] for s in root) and shift>0:
            ranked.append((shift,row,field,(rise,fair,gain),replay))
    for _,row,field,move,replay in sorted(ranked,key=lambda x:x[0],reverse=True)[:2]:
        apply(field,*move)
        label=row['label']
        files=[]
        for mode in ('clay','lookdev'):
            tag=label if mode=='clay' else label+'_material'
            files+=bt.render_standard_views(scene,diagnostic_render_dir,tag,views=['face_front','face_side','face_three_quarter'],
                res=(480,600),samples=8,focus_boxes=bc.face_focus_boxes(scene),use_gpu=True,mode=mode,verify_framing=True,
                comparison_bounds=frame)['renders']
        staged.append({**row,'fixed_renders':files,'native_body_motion_mm':{j:[round(v*1000,4) for v in dv] for j,dv in field.items() if dv.length>1e-6},
                       'native_ears_motion_mm':{s:{j:[round(v*1000,4) for v in dv] for j,dv in rr.items()} for s,rr in replay.items()}})
    with open(report_path,'x') as f:
        json.dump({'source_visible_ear_and_primary_occluder_mm2':starting,'host_only_diagnostic_renders':source_host,'trial_count':len(rows),'eligible_count':len(ranked),
                   'body_candidate_control_count':len(supports),'source_lower_ear_occlusion_pixels':{s:base_contact[s]['profile']['object_counts'].get('lower/SM_BaseBody',0) for s in ('L','R')},'trials':rows,'matched_staged_results':staged},f,separators=(',',':'))
finally:
    for ob in [body,*ears.values()]:ob.shape_key_remove(keys[ob.name][1])
    bpy.context.view_layer.update()
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'rendered_ear_attachment_sculpts':len(staged)}))
