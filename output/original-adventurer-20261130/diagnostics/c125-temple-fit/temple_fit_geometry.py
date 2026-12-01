from math import exp
from collections import defaultdict

def smooth(d,a,b):
    k=max(0.,min(1.,(d-a)/(b-a)))
    return k*k*(3-2*k)

def gaussian(d,m,w):
    return exp(-.5*((d-m)/w)**2)

def window(q,a,b,c,d):
    return smooth(q,a,b)*(1-smooth(q,c,d))

crop=scene.objects['SM_Hair_CroppedScalp']
old=mesh_eval(crop)
h,ht,ids,hf,H=old
stored={1:scene.objects['SM_Ear_ConchaHelix_L'],-1:scene.objects['SM_Ear_ConchaHelix_R']}
ear={side:mesh_eval(obj)[-1] for side,obj in stored.items()}
other=[mesh_eval(o)[-1] for o in scene.objects if o.name in ('SM_Hair_CrownRoll','SM_Hair_BrowRoll','SM_Hair_NapeRoll')]
zero=Vector((0,0,0))
scope={}
for i,q in enumerate(h):
    x,y,z=q; side=1 if x>0 else -1
    if not (.042<abs(x)<.083 and -.050<y<.080 and 1.642<z<1.721):continue
    skin,normal,poly,current=origin.find_nearest(q,.029)
    if skin is None:continue
    near,n,nidx,dist=ear[side].find_nearest(q,.022)
    apart=(q-skin).dot(normal)
    cover=1-smooth(abs(apart),.0045,.014)
    superior=window(z,1.646,1.662,1.706,1.721)
    if cover*superior>.02:scope[i]=(side,y,z,cover*superior,dist if dist is not None else .023)
assert len(scope)>450,len(scope)

edge_vertices=[set(f) for f in hf]
edges=sorted({tuple(sorted((f[i-1],j))) for f in hf for i,j in enumerate(f) if j in scope or f[i-1] in scope})
linked=defaultdict(list)
for a,b in edges:
    w=1/max((h[a]-h[b]).length,.00065)
    linked[a].append((b,w))
    linked[b].append((a,w))

def source_field(config):
    tuck,fill,rear=config
    f={}
    for i,(side,y,z,w,ear_sep) in scope.items():
        along=window(y,.006,.018,.040,.054)
        around=window(z,1.655,1.665,1.679,1.692)
        stop=1-smooth(ear_sep,.004,.019)
        ear_break=along*around*(.57+.43*stop)
        notch=gaussian(y,.016,.0042)*gaussian(z,1.6882,.00365)
        rear_notch=gaussian(y,.0545,.0064)*gaussian(z,1.6848,.00345)
        # Tuck the free lower edge above the ear. Fill the two unbroken
        # scalp strips at the roots just outside the detached-looking tips.
        dx=side*(fill*.0016*notch+rear*.00122*rear_notch-tuck*.00168*ear_break)
        dz=tuck*.0041*ear_break-fill*.00090*notch-rear*.00098*rear_notch
        dy=tuck*.00088*ear_break*window(y,.026,.033,.044,.054)
        v=Vector((dx,dy,dz))*w
        if v.length>1e-6:f[i]=v
    work={i:f.get(i,zero).copy() for i in scope}
    for _ in range(12):
        new={}
        for i,v in work.items():
            adj=linked[i]
            avg=sum((work.get(j,zero)*x for j,x in adj),zero)/sum(w for j,w in adj)
            new[i]=v*.44+avg*.32+f.get(i,zero)*.24
        work=new
    return work

options={'broken_edge_refit':(1.,1.22,.98),'tapered_temple_fit':(1.27,1.27,1.03),'broad_nape_transition':(.96,1.47,1.27)}
fields={k:source_field(v) for k,v in options.items()}
basis=crop.data.shape_keys.reference_key
key=crop.shape_key_add(name='TMP_FairTemporalCropAndHelixClearance')
key.relative_key=basis
inv=crop.matrix_world.to_3x3().inverted()
for i,v in enumerate(basis.data):key.data[i].co=v.co
key.value=1.0

def apply(data,g):
    exact={i:Vector(tuple(round(x*g*1e6)*1e-6 for x in v)) for i,v in data.items()}
    for i in scope:key.data[i].co=basis.data[i].co+inv@exact[i]
    crop.update_tag(refresh={'DATA'})
    bpy.context.view_layer.update()
    return mesh_eval(crop),exact

focus=Vector((0,.008266426623,1.640435379744))
photo={}
for s in (-1,1):
    for kind,vector in (('side',(s*.906681,0,.004318)),('quarter',(s*.598409,-.670944,.00864))):
        cam=focus+Vector(vector)
        forward=-Vector(vector).normalized()
        lr=forward.cross(Vector((0,0,1))).normalized()
        up=lr.cross(forward).normalized()
        approx=Vector((s*.063,.030,1.656))-cam
        approx*=approx.length/approx.dot(forward)
        shots=[]
        for x in range(-82,83):
            for z in range(-78,79):
                ray=(approx+lr*x*.00031+up*z*.00031).normalized()
                ep,_,_,dist=ear[s].ray_cast(cam,ray,1.4)
                if ep is None:continue
                props=[t.ray_cast(cam,ray,1.4)[3] for t in [origin,*other]]
                if any(d is not None and d+.000025<dist for d in props):continue
                shots.append((ray,dist,ep.z>1.661))
        photo[s,kind]=(cam,shots)

def ear_coverage(T):
    report={}
    for (s,kind),(cam,shots) in photo.items():
        points=0;cap=0
        for ray,dist,upper in shots:
            ahead=T.ray_cast(cam,ray,1.4)[3]
            if ahead is None or ahead+.000025>=dist:
                points+=1
                cap+=int(upper)
        report[str(s)+'/'+kind]={'visible_ear_mm2':points*.31**2,'visible_upper_helix_mm2':cap*.31**2}
    return report

lattice={}
for s in (-1,1):
    for band,yr,zr in (('temple',range(12,23),range(1685,1691)),('rear',range(48,59),range(1681,1688))):
        scans=[]
        for y in yr:
            for z in zr:
                v=Vector((-s,0,0))
                cam=Vector((s*.150,y*.001,z*.001))
                skin=origin.ray_cast(cam,v,.16)[3]
                if skin is None:continue
                scans.append((cam,v,skin))
        lattice[s,band]=scans
def shell_coverage(T):
    return {str(s)+'/'+tag:sum((d:=T.ray_cast(cam,angle,.16)[3]) is not None and d+.00008<skin
                              for cam,angle,skin in scan) for (s,tag),scan in lattice.items()}

def overlap(T,face_ids):
    return {tuple(sorted((face_ids[a],face_ids[b]))) for a,b in T.overlap(T)
            if face_ids[a]!=face_ids[b] and edge_vertices[face_ids[a]].isdisjoint(edge_vertices[face_ids[b]])}

def fixed_area(coords):
    for i,t in enumerate(ht):
        a,c,d=[coords[j] for j in t]
        yield (c-a).cross(d-a).length

old_areas=list(fixed_area(h))
old_ear=ear_coverage(H)
old_lattice=shell_coverage(H)
self0=overlap(H,ids)
frame={'min':[-.537,-.2685,0],'max':[.537,.2685,1.79],'center':[0,0,.895],'size':[1.074,.537,1.79]}
trials=[];ranked=[];renders=[]
try:
    for name,field in fields.items():
        for gain in (1.,.82,.65):
            data,exact=apply(field,gain)
            pos,tri,ii,faces,T=data
            assert hf==faces, "Native scalp polygon topology changed"
            bad=sorted(overlap(T,ii)-self0)
            visible=ear_coverage(T)
            filled=shell_coverage(T)
            ratio=min(n/o for n,o in zip(fixed_area(pos),old_areas) if o>1e-12)
            grow=min(visible[k]['visible_upper_helix_mm2']-v['visible_upper_helix_mm2'] for k,v in old_ear.items())
            improvement=sum(filled[k]-n for k,n in old_lattice.items())
            row={'profile':name,'gain':gain,'native_mesh_self_pairs_added':bad,'visible_ear':visible,'coverage':filled,
                 'minimum_visible_helix_gain_mm2':grow,'new_skin_coverage_samples':improvement,'minimum_area_ratio':ratio}
            trials.append(row)
            if not bad and grow>=-1.2 and ratio>.59 and improvement>=0:
                ranked.append((improvement+.36*sum(v['visible_upper_helix_mm2']-old_ear[k]['visible_upper_helix_mm2'] for k,v in visible.items()),row,field,gain,exact))
    used=set()
    for _,row,field,gain,exact in sorted(ranked,key=lambda a:a[0],reverse=True):
        name=row['profile']
        if name in used:continue
        used.add(name);apply(field,gain)
        clay=bt.render_standard_views(scene,diagnostic_render_dir,name,views=['face_front','face_side','face_three_quarter'],
              res=(480,600),samples=8,focus_boxes=bc.face_focus_boxes(scene),use_gpu=True,mode='clay',verify_framing=True,comparison_bounds=frame)['renders']
        mat=bt.render_standard_views(scene,diagnostic_render_dir,name+'_material',views=['face_side','face_three_quarter'],
              res=(480,600),samples=8,focus_boxes=bc.face_focus_boxes(scene),use_gpu=True,mode='lookdev',verify_framing=True,comparison_bounds=frame)['renders']
        renders.append({**row,'clay':clay,'material':mat,
            'native_crop_displacements_um':{i:[round(v*1e6) for v in d] for i,d in exact.items() if d.length>.5e-6}})
        if len(renders)==2:break
    with open(report_path,'x') as f:
        json.dump({'calibrated_ear_baseline':old_ear,'calibrated_hair_coverage_baseline':old_lattice,'trials':trials,'rendered':renders},f,separators=(',',':'))
finally:
    crop.shape_key_remove(key)
    bpy.context.view_layer.update()
print('__ORCH_JSON__:'+json.dumps({'vertices':len(h),'faces':len(hf),'rendered':len(renders)}))
