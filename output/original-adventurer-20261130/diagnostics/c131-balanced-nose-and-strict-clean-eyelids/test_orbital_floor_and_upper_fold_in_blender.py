from collections import defaultdict
from mathutils import Vector
from mathutils.bvhtree import BVHTree

previous=json.load(open(controls_file))['SM_BaseBody']['Tarin_ContinuousCanthalCornerWarps']
previous={int(i):Vector(d)*.000001 for i,d in previous.items()}
facesets=[set(f) for f in faces]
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


raw_before=BVHTree.FromPolygons(p,faces)
raw_before={tuple(sorted((a,b))) for a,b in raw_before.overlap(raw_before) if a!=b and facesets[a].isdisjoint(facesets[b])}
strict_before=strict_orbit([v*1000 for v in p],tri,tri_ids)
assert strict_before=={(586,921),(605,921)},strict_before
seeds=set().union(*(facesets[i] for pair in strict_before for i in pair))
assert seeds.issubset(previous)
from math import atan2,cos,sin,hypot,pi,exp
from statistics import median
correction=json.load(open(clean_layered_study))['ckpt_131']['form']['results'][0]
assert correction['strict_narrow_test_pass'] and len(correction['clay_renders'])==3
base_release={int(i):Vector(v)*.000001 for i,v in correction['body_world_offsets_um'].items()}
xmid,zmid,xr,zr=.0324,1.6549,.0154,.0055
optics={s:mesh_eval(scene.objects[n])[-1] for s,n in ((1,'SM_Eye_Seated_L'),(-1,'SM_Eye_Seated_R'))}

def smooth(x,a,b):
    t=max(0.,min(1.,(x-a)/(b-a)))
    return t*t*(3-2*t)
def bell(x,a,b):return exp(-.5*((x-a)/b)**2)
def ray(T,x,z):return T.ray_cast(Vector((x,-.215,z)),Vector((0,1,0)),.36)[0]

closed_surface=BVHTree.FromPolygons([v+base_release.get(i,Vector()) for i,v in enumerate(p)],tri,all_triangles=True)
limits={}
for s,G in optics.items():
    rows=[]
    for j in range(144):
        t=j*pi/72
        dx,dz=xr*cos(t),zr*sin(t)
        lo,hi=0.,1.65
        for i in range(20):
            pos=.5*(lo+hi)
            x,z=s*(xmid+dx*pos),zmid+dz*pos
            skin,lens=ray(closed_surface,x,z),ray(G,x,z)
            if lens is not None and (skin is None or lens.y+.000012<skin.y):lo=pos
            else:hi=pos
        rows.append(.5*(lo+hi))
    limits[s]=[median(rows[(j+h)%144] for h in (-2,-1,0,1,2)) for j in range(144)]

def find_limit(s,t):
    u=(t%(2*pi))*72/pi
    j=int(u);r=u-j
    return limits[s][j]*(1-r)+limits[s][(j+1)%144]*r

def distance(q):
    x,y,z=q
    side=1 if x>0 else -1
    t=atan2((z-zmid)/zr,(abs(x)-xmid)/xr)
    depth=(hypot((z-zmid)/zr,(abs(x)-xmid)/xr)-find_limit(side,t))*hypot(xr*cos(t),zr*sin(t))
    return t,depth

def build(gain):
    out=dict(base_release)
    counts={'lower_roll':0,'upper_shelf':0,'far_transition':0}
    for i,q0 in enumerate(p):
        q=q0+base_release.get(i,Vector())
        if not (.006<abs(q.x)<.067 and -.095<q.y<.032 and 1.628<q.z<1.678):continue
        t,d=distance(q)
        v=sin(t)
        if not -.004<d<.013:continue
        lower=smooth(-v,.10,.79)
        upper=smooth(v,.15,.83)
        perimeter=smooth(d,-.0039,-.00072)*(1-smooth(d,.010,.013))
        y_depth=smooth(q.y,-.095,-.077)*(1-smooth(q.y,.001,.032))
        # The lift is a rounded lower margin, with a shallower turn returning into
        # the malar surface. The upper concavity is shallow and broader.
        ridge=-1.43*bell(d,.00184,.00152)*smooth(d,-.0015,.00063)*lower
        return_plane=.77*bell(d,.00439,.00158)*lower
        cheek=-.48*bell(d,.00745,.00202)*lower
        upper_fold=(1.22*bell(d,.00349,.00184)-.31*bell(d,.00074,.00115))*upper
        total=round(gain*.001*(ridge+return_plane+cheek+upper_fold)*perimeter*y_depth*1e6)
        if total:
            out[i]=out.get(i,Vector())+Vector((0,total*.000001,0))
            counts['lower_roll' if lower>.6 and d<.0034 else 'upper_shelf' if upper>.6 else 'far_transition']+=1
    return out,counts

stations=[]
for side,G in optics.items():
    for j in range(-165,166,5):
        t=j*pi/180
        if abs(sin(t))<.65:continue
        dx,dz=xr*cos(t),zr*sin(t)
        radius=hypot(dx,dz)
        for off in (.00115,.00175,.00235,.00375,.0049):
            k=find_limit(side,t)+off/radius
            x,z=side*(xmid+dx*k),zmid+dz*k
            h=ray(closed_surface,x,z)
            if h is not None:stations.append((side,'upper' if sin(t)>0 else 'lower',int(j),off,x,z,h.y))

def station_map(T):
    return [(s,k,a,d,round(1000*(old-ray(T,x,z).y),5)) for s,k,a,d,x,z,old in stations if ray(T,x,z) is not None]

basis=body.data.shape_keys.reference_key
inv=body.matrix_world.to_3x3().inverted()
key=body.shape_key_add(name='TMP_RepairOnlyStrictCanthalTriangles',from_mix=False)
key.relative_key=basis
for i,b in enumerate(basis.data):key.data[i].co=b.co
key.value=1.
old=set()
trials=[]
configs=[1.30,1.10,.94,.77,.55,.35]
try:
    for release in configs:
        deltas,volume_counts=build(release)
        for i in old|deltas.keys():key.data[i].co=basis.data[i].co+inv@deltas.get(i,Vector())
        old=set(deltas)
        body.update_tag(refresh={'DATA'})
        bpy.context.view_layer.update()
        positions, triangles, ids, ff, T=mesh_eval(body)
        strict=strict_orbit([v*1000 for v in positions],triangles,ids)
        new=BVHTree.FromPolygons(positions,faces)
        raw_after={tuple(sorted((a,b))) for a,b in new.overlap(new) if a!=b and facesets[a].isdisjoint(facesets[b])}
        new_raw=sorted(raw_after-raw_before)
        changed=[d.length for d in deltas.values()]
        report={'volume_gain':release,'orbital_volume_controls':volume_counts,'projection_station_mm':station_map(T),'initial_exact_transverse_pairs':sorted(strict_before),
                'new_and_remaining_strict_transverse_pairs':sorted(strict),'new_raw_native_polygon_candidates':new_raw,
                'strict_narrow_test_pass':not strict and not new_raw,'native_local_vertices':len(deltas),
                'total_change_mm':sum(changed)*1000,'max_change_mm':max(changed)*1000 if changed else 0}
        if report['strict_narrow_test_pass']:
            report['body_world_offsets_um']={i:[round(a*1e6) for a in v] for i,v in deltas.items()}
        trials.append(report)
    viable=[r for r in trials if r['strict_narrow_test_pass']]
    if viable:
        best=max(viable,key=lambda r:r['volume_gain'])
        selection=best['body_world_offsets_um']
        for i in old|selection.keys():key.data[i].co=basis.data[i].co+inv@(Vector(selection.get(i,(0,0,0)))*1e-6)
        body.update_tag(refresh={'DATA'})
        bpy.context.view_layer.update()
        frame={'min':[-.537,-.2685,0],'max':[.537,.2685,1.79],'center':[0,0,.895],'size':[1.074,.537,1.79]}
        for mode in ('clay','lookdev'):
            suffix='' if mode=='clay' else '_material'
            best[mode+'_renders']=bt.render_standard_views(scene,diagnostic_render_dir,'layered_orbital_floor_and_fold'+suffix,
                views=['face_front','face_side','face_three_quarter'],res=(480,600),samples=8,focus_boxes=bc.face_focus_boxes(scene),
                use_gpu=True,mode=mode,verify_framing=True,comparison_bounds=frame)['renders']
finally:
    body.shape_key_remove(key)
    bpy.context.view_layer.update()
with open(report_path,'x') as f:json.dump({'seed_native_vertices':sorted(seeds),'results':trials},f,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'trials':len(trials)}))
