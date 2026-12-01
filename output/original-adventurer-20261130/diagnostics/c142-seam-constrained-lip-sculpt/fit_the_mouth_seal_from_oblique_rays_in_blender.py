from heapq import heappop, heappush
from math import exp
from pathlib import Path

assert len(p)==13102
original_face_sets=[set(q) for q in faces]
adj=defaultdict(dict)
for face in faces:
    if not any(1.552<p[i].z<1.607 and abs(p[i].x)<.041 for i in face):
        continue
    for i,j in zip(face,face[1:]+face[:1]):
        d=(p[i]-p[j]).length
        adj[i][j]=d
        adj[j][i]=d
def overlaps(row):
    v,t,i,f,T=row
    return {tuple(sorted((i[a],i[b]))) for a,b in T.overlap(T)
        if i[a]!=i[b] and original_face_sets[i[a]].isdisjoint(original_face_sets[i[b]])}
before_cross=overlaps((p,tri,tri_ids,faces,origin))
mouth=[]
for a in ((0,1,0),(0,.994,.109),(-.4,.902,.146),(.40,.902,.146),(-.48,.86,-.11),(.48,.86,-.11)):
    d=Vector(a).normalized()
    h=d.cross(Vector((0,0,1))).normalized();u=h.cross(d).normalized()
    camera=Vector((0,-.076,1.5821))-d*.14
    rays=[]
    for i in range(-173,174):
        for j in range(-30,31):
            q=camera+(h*i+u*j)*.00016
            hit,_,tri_id,y=origin.ray_cast(q,d,.24)
            if y is not None and y<.16:rays.append((q,y,tri_id))
    mouth.append((d,rays))
def test_lip(bvh):
    stats=[]
    bad=set()
    near=0.
    for d,rays in mouth:
        missed=0
        delta=0.
        for r,base,t in rays:
            hit,n,face,now=bvh.ray_cast(r,d,.24)
            if now is None or now>base+.017:
                missed+=1
                bad.update(tri[t])
            if now is not None:
                delta=max(delta,abs(base-now))
        stats.append({'rays':len(rays),'new_opening_rays':missed,'max_surface_depth_change_mm':delta*1000})
    return stats,bad

basis=body.data.shape_keys.reference_key
key=body.shape_key_add(name='TMP_SeamConstrainedLipVolume',from_mix=False)
key.relative_key=basis
key.value=1.
inv=body.matrix_world.to_3x3().inverted()
def smooth(a):
    a=max(0.,min(1.,a))
    return a*a*(3.-2.*a)
def normal(v,c,s):return exp(-.5*((v-c)/s)**2)
def field(lower,upper,corner):
    out={}
    for i,q in enumerate(p):
        x,y,z=q*1000
        u=abs(x)
        if not(-108<y<-31 and u<34 and 1564<z<1601):continue
        outer=(1-smooth((u-11)/15))*(1-smooth((y+60)/26))*smooth((y+106)/21)
        seam=1582.45+.52*normal(u,7.,3.5)-.71*smooth((u-15.)/9.)
        dist=z-seam
        strength=smooth((abs(dist)-.72)/3.2)
        roller=(lower*normal(dist,-5.6,2.54)*normal(u,6.5,13.0)
                +upper*normal(dist,5.63,3.58)*normal(u,4.5,11.9))
        corner_shape=corner*normal(u,19.7,4.4)*normal(dist,-1.29,3.08)
        y_delta=outer*strength*(roller+corner_shape)
        if y_delta>.0005:out[i]=y_delta
    return out

def attenuate(offsets,pinned,radius):
    if not pinned:return offsets.copy()
    distances={i:0. for i in pinned}
    queue=[(0.,i) for i in sorted(pinned)]
    while queue:
        dist,i=heappop(queue)
        if dist!=distances.get(i):continue
        for j,size in adj.get(i,{}).items():
            cost=dist+size
            if cost>=radius or cost>=distances.get(j,radius):continue
            distances[j]=cost
            heappush(queue,(cost,j))
    return {i:d*smooth((distances.get(i,radius)-.00055)/(radius-.00055)) for i,d in offsets.items()}

def settle(motion):
    for i,v in enumerate(basis.data):
        key.data[i].co=v.co+inv@Vector((0,round(motion.get(i,0.)*1000)*1e-6,0))
    body.update_tag(refresh={'DATA'})
    bpy.context.view_layer.update()
    return mesh_eval(body)
focus=bc.face_focus_boxes(scene)
frame={'min':[-.537,-.2685,0],'max':[.537,.2685,1.79],'center':[0,0,.895],'size':[1.074,.537,1.79]}
results=[]
try:
    for label,lo,hi,oi,radius in (('relieved_lip_ledge_with_retained_seam',2.60,1.32,1.26,.0042),
                                  ('defined_lip_corners_and_shallower_crest',3.15,1.84,1.75,.0056),
                                  ('shorter_gentle_lower_lip_turn',2.00,1.20,.99,.0035)):
        proposed=field(lo,hi,oi)
        fixed=set()
        history=[]
        for k in range(11):
            motion=attenuate(proposed,fixed,radius)
            q=settle(motion)
            stats,bad=test_lip(q[-1])
            pairs=overlaps(q)-before_cross
            history.append({'pass':k,'contact_vertices_pinned':len(fixed),'lip_rays_opened':sum(v['new_opening_rays'] for v in stats),'new_crossings':len(pairs)})
            if not bad and not pairs:break
            reserve=bad|{i for a,b in pairs for pid in (a,b) for i in faces[pid]}
            if reserve<=fixed:break
            fixed.update(reserve)
        stations={}
        for x,z in ((0,1576),(0,1578),(0,1582),(0,1587),(8,1577),(13,1579),(18,1582),(22,1584)):
            v=Vector((x*.001,-.23,z*.001));d=Vector((0,1,0))
            a=origin.ray_cast(v,d,.4)[0];b=q[-1].ray_cast(v,d,.4)[0]
            if a is not None and b is not None:stations[f'{x}/{z}']=1000*(b.y-a.y)
        row={'label':label,'anchors':sorted(fixed),'mouth':stats,'history':history,'new_intersections':sorted(pairs),'stations_mm':stations}
        if not bad and not pairs:
            row['offsets_world_um']={i:[0,round(v*1000),0] for i,v in motion.items() if round(v*1000)}
            row['fixed_renders']=[]
            for mode in ('clay','lookdev'):
                row['fixed_renders']+=bt.render_standard_views(scene,diagnostic_render_dir,label if mode=='clay' else label+'_material',
                    views=['face_front','face_side','face_three_quarter'],res=(480,600),samples=8,focus_boxes=focus,
                    use_gpu=True,mode=mode,verify_framing=True,comparison_bounds=frame)['renders']
        results.append(row)
    with open(report_path,'x') as f:json.dump({'variants':results},f,separators=(',',':'))
finally:
    body.shape_key_remove(key)
    bpy.context.view_layer.update()
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces)}))
