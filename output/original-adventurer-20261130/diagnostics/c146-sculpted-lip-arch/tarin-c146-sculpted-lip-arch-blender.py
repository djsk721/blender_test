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
def field(arch,lower,corner):
    out={}
    for i,v in enumerate(p):
        x,y,z=v*1000
        u=abs(x)
        if not(-111<y<-29 and u<34 and 1568<z<1602):continue
        surface=(1-smooth((u-15)/16))*(1-smooth((y+63)/28))*smooth((y+105)/22)
        center=1582.35
        # Use a smooth warp on both sides of the lip, rotating the visible
        # seam along with the surrounding tissue.
        medial=arch*(.99*normal(u,4.35,2.80)-.43*normal(u,0.,2.3))
        height=medial*normal(z,center,4.95)
        corner_shape=corner*normal(u,20.9,4.8)*normal(z,1582,3.60)
        lower_face=-lower*normal(z,1577.7,2.1)*normal(u,5.0,10.4)
        upper_face=.58*normal(z,1589.1,3.1)*normal(u,5.5,10.2)
        offset=Vector((0,(corner_shape+lower_face+upper_face)*surface,height*surface))
        if offset.length>.0005:out[i]=offset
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
        key.data[i].co=v.co+inv@Vector([round(a*1000)*1e-6 for a in motion.get(i,Vector())])
    body.update_tag(refresh={'DATA'})
    bpy.context.view_layer.update()
    return mesh_eval(body)
focus=bc.face_focus_boxes(scene)
frame={'min':[-.537,-.2685,0],'max':[.537,.2685,1.79],'center':[0,0,.895],'size':[1.074,.537,1.79]}
results=[]
try:
    for label,lo,hi,oi,radius in (('rounded_cupid_bow_and_soft_corners',1.36,.58,1.26,.0042),
                                  ('defined_lip_arch_and_retained_contact',1.89,.85,1.72,.0056),
                                  ('restrained_arch_keeps_neutral_gaze',1.04,.47,.96,.0035)):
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
        row={'label':label,'peak_z_movement_mm':max(abs(v.z) for v in motion.values()),'anchors':sorted(fixed),'mouth':stats,'history':history,'new_intersections':sorted(pairs),'stations_mm':stations}
        if not bad and not pairs:
            row['offsets_world_um']={i:[round(c*1000) for c in v] for i,v in motion.items() if any(round(c*1000) for c in v)}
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
