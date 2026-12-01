from collections import defaultdict
from math import exp
from mathutils import Vector
from mathutils.kdtree import KDTree
from mathutils.bvhtree import BVHTree

census=json.load(open(cavity_census))['ckpt_130']['form']
regressed=json.load(open(prior_profile_study))['ckpt_129']['form']['trials'][1]['body_world_offsets_um']
rollback={int(i):-Vector(d)*.000001 for i,d in regressed.items()}
seeds={}
for name,x in census.items():
    for i in x['seed_vertex_ids']:
        cls=name.rsplit('/',1)[1]
        if cls=='axis':continue
        seeds[i]=cls
assert len(seeds)>15

optics={side:mesh_eval(scene.objects[n]) for side,n in ((1,'SM_Eye_Seated_L'),(-1,'SM_Eye_Seated_R'))}
bodies={s:KDTree(sum(s*v.x>0 for v in p)) for s in (1,-1)}
for i,q in enumerate(p):
    if abs(q.x)>1e-7:bodies[1 if q.x>0 else -1].insert(q,i)
for t in bodies.values():t.balance()
for i,side in list(seeds.items()):
    x,y,z=p[i]
    nearest,idx,d=bodies[-1 if x>0 else 1].find(Vector((-x,y,z)))
    assert d<.0025,(i,idx,d)
    seeds.setdefault(idx,side)

adj=defaultdict(set)
for f in faces:
    for a,b in zip(f,f[1:]+f[:1]):
        adj[a].add(b)
        adj[b].add(a)

def clamp(v,lo,hi):return max(lo,min(hi,v))
def step(v,a,b):
    r=clamp((v-a)/(b-a),0,1)
    return r*r*(3-2*r)

def forward_y(x,z):
    hit=origin.ray_cast(Vector((x,-.21,z)),Vector((0,1,0)),.34)[0]
    return hit.y if hit is not None else None

def initial_field():
    observed=json.load(open(seam_evidence))['ckpt_130']['form']
    fields={}
    samples=[]
    aim_options=bc.face_focus_boxes(scene)
    for view, eyes in observed.items():
        if view=='face_side':continue
        fu=aim_options[view]
        cam=Vector(fu['target'])+Vector(fu['offset'])
        ahead=(-Vector(fu['offset'])).normalized()
        right=ahead.cross(Vector((0,0,1))).normalized()
        up=right.cross(ahead).normalized()
        for eye, report in eyes.items():
            lens=optics[1 if eye=='L' else -1][-1]
            for row in report['dark_seam_pixels']:
                if row['surface']!='skin' or row['lum']>=.22:continue
                original=Vector(row['hit_world_m'])
                dist=(original-cam).length
                coords=[]
                for s in range(-5,6):
                    for t in range(-5,6):
                        if not 0<s*s+t*t<=25:continue
                        move=(right*s+up*t)*.00060
                        ray=(original+move-cam).normalized()
                        hit,n,face,dep=origin.ray_cast(cam,ray,1.35)
                        if dep is None or dep>dist-.0028 or -n.dot(ray)<.27:continue
                        contact=lens.ray_cast(cam,ray,1.30)[3]
                        if contact is not None and contact+.000032<dep:continue
                        depth_back=forward_y(hit.x,hit.z)
                        if depth_back is None or hit.y-depth_back>.0033:continue
                        if abs(hit.x)>0.057 or not 1.645<hit.z<1.666:continue
                        score=(s*s+t*t)+max(0,dist-dep-.016)*48
                        delta=-move*.98
                        coords.append((score,face,hit,delta,dep))
                if not coords:continue
                _,idx,loc,delta,depth=min(coords,key=lambda m:m[0])
                candidates=sorted(tri[idx],key=lambda i:(p[i]-loc).length)
                samples.append({'view':view,'eye':eye,'original_skin':list(original),'anterior_skin':list(loc),'skin_native_ids':candidates,
                       'advance_mm':1000*(dist-depth),'movement_to_physical_seam_mm':list(delta*1000)})
                for i in candidates:
                    nearest=(p[i]-loc).length
                    blend=exp(-.5*(nearest/.003)**2)
                    if blend>.035:fields.setdefault(i,[]).append((delta,blend))
    original_fields={}
    for i,entries in fields.items():
        weighted=sum((v*w for v,w in entries),Vector())/sum(w for _,w in entries)
        original_fields[i]=weighted
    original_points=list(original_fields)
    for i,v in list(original_fields.items()):
        x,y,z=p[i]
        _,j,d=bodies[-1 if x>0 else 1].find(Vector((-x,y,z)))
        if d<.0010 and j not in original_fields:
            original_fields[j]=Vector((-v.x,v.y,v.z))*.92
    smooth={i:v.copy() for i,v in original_fields.items()}
    for i,v in original_fields.items():
        for j in adj[i]:
            if j in original_fields:continue
            depth=forward_y(p[j].x,p[j].z)
            if depth is None or p[j].y-depth>.0038:continue
            d=(p[i]-p[j]).length
            k=exp(-.5*(d/.0039)**2)*.52
            proposal=v*k
            previous=smooth.get(j,Vector())
            if proposal.length>previous.length:smooth[j]=proposal
    return smooth,samples

raw,ray_fit_records=initial_field()
assert len(raw)>20,(len(raw),len(ray_fit_records))
source_controls={k:[] for k in (-1,1)}
for i,v in raw.items():
    x,y,z=p[i]
    source_controls[1 if x>0 else -1].append((x,z,v))

warp_targets=set()
for i,v in enumerate(p):
    x,y,z=v
    if .004<abs(x)<.070 and 1.633<z<1.680 and -.10<y<.04:warp_targets.add(i)
assert len(warp_targets)>250,len(warp_targets)
domain=warp_targets|set(rollback)

def warp(gain,width):
    field={}
    for i in warp_targets:
        x,y,z=p[i]
        side=1 if x>0 else -1
        wy=step(y,-.100,-.080)*(1-step(y,.007,.040))
        if wy<1e-6:continue
        weighted=Vector()
        total=0.
        how_close=20.
        for px,pz,d in source_controls[side]:
            distance=((px-x)/width)**2+((pz-z)/(width*.85))**2
            if distance>=12:continue
            f=exp(-.5*distance)
            weighted+=f*Vector((d.x,0,d.z))
            total+=f
            how_close=min(how_close,distance)
        fade=1-step(how_close,4.,10.)
        if fade<=0 or total<1e-5:continue
        value=weighted*(wy*gain*fade/(total+.13))
        if value.length>.0000006:field[i]=value
    return field
base=body.data.shape_keys.reference_key
world_inverse=body.matrix_world.to_3x3().inverted()
key=body.shape_key_add(name='TMP_ReformedInnerCanthalSocketTissue',from_mix=False)
key.relative_key=base
for i,basis_vertex in enumerate(base.data):key.data[i].co=basis_vertex.co
key.value=1

face_sets=[set(f) for f in faces]

def pairs(verts):
    tree=BVHTree.FromPolygons(verts,faces)
    return {tuple(sorted((a,b))) for a,b in tree.overlap(tree) if a!=b and face_sets[a].isdisjoint(face_sets[b])}
initial_pairs=pairs(p)

source_position={1:Vector((.032,-.051,1.6555)),-1:Vector((-.032,-.051,1.6555))}
origins={}
focus=bc.face_focus_boxes(scene)
for s in (1,-1):
    for label,d in focus.items():
        cam=Vector(d['target'])+Vector(d['offset'])
        if s==-1:cam.x*=-1
        forward=(Vector(d['target'])-cam).normalized()
        axis=forward.cross(Vector((0,0,1))).normalized()
        up=axis.cross(forward).normalized()
        position=source_position[s]
        rays=[(position-cam+axis*i*.00035+up*j*.00035).normalized() for i in range(-61,62) for j in range(-34,35)]
        origins[s,label]=(cam,rays)

def count(tree):
    out={}
    for (s,label),(cam,rays) in origins.items():
        sample=0
        optic=optics[s][-1]
        for r in rays:
            lens=optic.ray_cast(cam,r,1.3)[3]
            if lens is None:continue
            skin=tree.ray_cast(cam,r,1.3)[3]
            if skin is None or lens+.000015<skin:sample+=1
        out[str(s)+'/'+label]=sample
    return out
old_visibility=count(origin)

def near_hits(tree):
    # Query the same view rays that hit the exposed deep skin earlier.
    score=[]
    for mode,both in old_seam.items():
        if mode=='face_side':continue
        for eye,detail in both.items():
            cf=focus[mode]
            cam=Vector(cf['target'])+Vector(cf['offset'])
            for ray in detail['dark_seam_pixels']:
                if ray['surface']!='skin' or ray['lum']>=.21:continue
                loc=Vector(ray['hit_world_m'])
                r=(loc-cam).normalized()
                hit=tree.ray_cast(cam,r,1.3)[0]
                if hit is not None:
                    advance=(loc-cam).length-(hit-cam).length
                    score.append({'view':mode,'eye':eye,'pixel':ray['xy_lower_left'],'initial_luminance':ray['lum'],
                                  'hit_advances_mm':advance*1000,'unchanged_location':list(loc),'new_location':list(hit)})
    return score
old_seam=json.load(open(seam_evidence))['ckpt_130']['form']

def shape(data):
    for i in domain:
        key.data[i].co=base.data[i].co+world_inverse@data.get(i,Vector())
    body.update_tag(refresh={'DATA'})
    bpy.context.view_layer.update()
    return mesh_eval(body)

variants=[(1.25,.0030),(1.55,.00305),(.95,.0033),(1.15,.0038),(.84,.0026),(.68,.0030),(.52,.0034)]
results=[]
accepted=[]
frame={'min':[-.537,-.2685,0],'max':[.537,.2685,1.79],'center':[0,0,.895],'size':[1.074,.537,1.79]}
try:
    baseline=shape(rollback)
    assert not pairs(baseline[0])-initial_pairs
    for gain,cap in variants:
        clipped=warp(gain,cap)
        deltas={}
        for i in domain:
            d=clipped.get(i,Vector())+rollback.get(i,Vector())
            delta=Vector([round(x*1e6)*.000001 for x in d])
            if delta.length>5e-7:deltas[i]=delta
        changed,tt,ti,ff,tree=shape(deltas)
        overlaps=sorted(pairs(changed)-initial_pairs)
        screen=near_hits(tree)
        screen_improved=[r['hit_advances_mm'] for r in screen if r['hit_advances_mm']>0.1]
        radius=sorted(screen_improved)[len(screen_improved)//2] if screen_improved else 0
        visible=count(tree)
        coverage={k:visible[k]/v for k,v in old_visibility.items() if v>100}
        rec={'gain':gain,'projected_smoothing_width_mm':cap*1000,'native_controls_moved_at_all_depths':len(clipped),'raw_candidates_added':overlaps,'seams_traced':len(screen),
            'significantly_advanced_seam_samples':len(screen_improved),'median_advance_at_improved_samples_mm':radius,
            'gaze_visibility_ratio':coverage,'maximum_inner_move_mm':max((v.length for v in clipped.values()),default=0.)*1000,
            'seam_ray_effects':screen}
        results.append(rec)
        if not overlaps and min(coverage.values())>.85 and radius>.55:
            rank=sum(screen_improved)+10*min(coverage.values())
            accepted.append((rank,rec,deltas))
    renders=[]
    for number,(_,row,delta) in enumerate(sorted(accepted,key=lambda r:r[0],reverse=True)[:2],1):
        shape(delta)
        tag='coherent_orbital_turn_'+str(number)
        row['clay']=bt.render_standard_views(scene,diagnostic_render_dir,tag,views=['face_front','face_side','face_three_quarter'],
                    res=(480,600),samples=8,focus_boxes=bc.face_focus_boxes(scene),use_gpu=True,mode='clay',
                    verify_framing=True,comparison_bounds=frame)['renders']
        row['material']=bt.render_standard_views(scene,diagnostic_render_dir,tag+'_material',views=['face_front','face_three_quarter'],
                    res=(480,600),samples=8,focus_boxes=bc.face_focus_boxes(scene),use_gpu=True,mode='lookdev',
                    verify_framing=True,comparison_bounds=frame)['renders']
        row['body_world_offsets_um']={i:[round(a*1e6) for a in d] for i,d in delta.items()}
        renders.append(tag)
finally:
    body.shape_key_remove(key)
    bpy.context.view_layer.update()
with open(report_path,'x') as f:json.dump({'dark_corner_seed_ids':seeds,'measured_source_rim_vertex_count':len(raw),'eligible_layered_native_vertices':len(warp_targets),'actual_seam_to_outer_skin_targets':ray_fit_records,
    'reverted_regressed_dorsal_and_labiomental_controls':len(rollback),'source_body_pair_count':len(initial_pairs),
    'baseline_visible_optical_rays':old_visibility,'trials':results,'rendered':renders},f,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'rendered':len(renders)}))
