from pathlib import Path
from statistics import mean
from math import hypot

from math import exp

assert len(p)==13102
globes={a:mesh_eval(scene.objects['SM_Eye_Seated_'+a]) for a in ('L','R')}
source=json.load(open(sagittal_reference))['ckpt_142']['form']
orbital=json.load(open(lid_reference))['ckpt_142']['form']['variants']
lid=next(v for v in orbital if v['label']=='round_tarsal_band_with_held_contact')
eye_change={int(i):Vector(v)*1e-6 for i,v in lid['offsets_world_um'].items()}
assert len(eye_change)==639
def smooth(a):
    a=max(0.,min(1.,a))
    return a*a*(3.-2.*a)

def g(v,a,b):
    return exp(-.5*((v-a)/b)**2)

def pchip(knots):
    xs,ys=zip(*knots)
    widths=[b-a for a,b in zip(xs,xs[1:])]
    slopes=[(b-a)/h for a,b,h in zip(ys,ys[1:],widths)]
    derivatives=[0.]
    for i in range(1,len(xs)-1):
        a,b=slopes[i-1:i+1]
        if a*b<=0:
            derivatives.append(0.)
        else:
            l,r=widths[i-1:i+1]
            derivatives.append(3*(l+r)/((2*r+l)/a+(r+2*l)/b))
    derivatives.append(0.)
    def sample(v):
        if v<=xs[0]:return ys[0]
        if v>=xs[-1]:return ys[-1]
        i=next(i for i in range(len(xs)-1) if xs[i]<=v<xs[i+1])
        h=widths[i]
        t=(v-xs[i])/h
        return (2*t**3-3*t*t+1)*ys[i]+(t**3-2*t*t+t)*h*derivatives[i]+(-2*t**3+3*t*t)*ys[i+1]+(t**3-t*t)*h*derivatives[i+1]
    return sample

def deviations(target,axis):
    ray=source[str(axis)]
    return pchip([(z,want-ray[str(z)][0]) for z,want in target])

# Full guide curve joins the alar tip, dorsal step and root in one silhouette.
dorsum=deviations([(1606,-76.317),(1610,-79.1),(1614,-85.6),(1618,-89.1),
                    (1622,-90.0),(1626,-89.1),(1630,-87.2),(1634,-86.8),
                    (1638,-87.5),(1642,-87.6),(1646,-85.0),(1650,-78.2),(1654,-75.338)],0)
nose_edge=deviations([(1606,-75.1),(1610,-74.8),(1614,-82.8),(1618,-85.5),
                      (1622,-86.2),(1626,-85.4),(1630,-84.5),(1634,-83.7),
                      (1638,-83.6),(1642,-81.6),(1646,-77.7),(1650,-73.0)],6)
def draft(nose_strength, lip_strength, chin_strength):
    moves=eye_change.copy()
    # The actual orbit and the original wet lip seam are shielded from this profile field.
    for i,q in enumerate(p):
        if i in eye_change:continue
        x,y,z=q*1000
        u=abs(x)
        if not(-113<y<-18 and 1526<z<1655 and u<67):continue
        identity=smooth((y+113)/25)*(1-smooth((y+40)/22))
        nz=smooth((z-1606)/3)*(1-smooth((z-1651)/4))
        ax=1-smooth((u-6)/13)
        interior=smooth(u/6)
        nose=nose_strength*ax*nz*((1-interior)*dorsum(z)+interior*nose_edge(z))
        vermilion=(1-smooth((u-13)/14))*(1-g(z,1582.4,1.48))
        # Reduce the lip-center projection, preserving the seal and allowing
        # the volumes to fade out before the actual commissure.
        lip=lip_strength*vermilion*(2.72*g(z,1577,2.65)+1.22*g(z,1588,3.28))
        relief=chin_strength*(-1.66*g(z,1555.5,8)*g(u,13,15)-.68*g(z,1565.7,4.0)*g(u,4,15))
        cheek=.36*g(z,1617,17)*(g(u,38,10)-g(u,49,7))
        square=chin_strength*1.45*g(z,1549,9)*g(u,16,7)*smooth(u/8)
        delta=Vector((square if x>0 else -square, nose+lip+relief+cheek, 0))*identity
        rounded=[round(f*1000) for f in delta]
        if any(rounded):moves[i]=Vector(rounded)*1e-6
    return moves

before_fset=[set(f) for f in faces]
def intersections(q):
    v,t,i,f,T=q
    return {tuple(sorted((i[a],i[b]))) for a,b in T.overlap(T) if i[a]!=i[b] and before_fset[i[a]].isdisjoint(before_fset[i[b]])}
base_cross=intersections((p,tri,tri_ids,faces,origin))
focus=bc.face_focus_boxes(scene)
def eye_area(mesh):
    res={}
    for side,s in (('L',1),('R',-1)):
        opt=globes[side][-1]
        point=Vector((s*.032,-.055,1.6549))
        for n,spec in [*focus.items(),('face_far_three_quarter',focus['face_three_quarter'])]:
            off=Vector(spec['offset'])
            if side=='R':off.x=-off.x
            if 'far' in n:off.x=-off.x
            origin_eye=Vector(spec['target'])+off
            direction=-off.normalized()
            r=direction.cross(Vector((0,0,1))).normalized();u=r.cross(direction)
            count=0
            for i in range(-61,62):
                for j in range(-36,37):
                    ray=(point-origin_eye+(r*i+u*j)*.00035).normalized()
                    a=opt.ray_cast(origin_eye,ray,1.4)[3]
                    if a is not None:
                        b=mesh.ray_cast(origin_eye,ray,1.4)[3]
                        count+=b is None or a+.000020<b
            res[side+'/'+n]=count
    return res
src=eye_area(origin)
basis=body.data.shape_keys.reference_key
key=body.shape_key_add(name='TMP_Tarin_TaperedLowerLidMidsections',from_mix=False)
key.relative_key=basis
key.value=1.
inv=body.matrix_world.to_3x3().inverted()
frame={'min':[-.537,-.2685,0],'max':[.537,.2685,1.79],'center':[0,0,.895],'size':[1.074,.537,1.79]}
mouth={}
for k,angle in enumerate(((0,1,0),(0,.994,.109),(-.4,.902,.146),(.40,.902,.146),(-.48,.86,-.11),(.48,.86,-.11))):
    d=Vector(angle).normalized()
    h=d.cross(Vector((0,0,1))).normalized();u=h.cross(d).normalized()
    cam=Vector((0,-.076,1.5821))-d*.14
    rays=[]
    for i in range(-173,174):
        for j in range(-30,31):
            point=cam+(h*i+u*j)*.00016
            expected=origin.ray_cast(point,d,.24)[3]
            if expected is not None and expected<.16:rays.append((point,expected))
    mouth[str(k)]=(d,rays)
trials=[]
try:
    for tag,scale,crease,depth in (('continuous_nose_profile_and_shaped_lids',.96,.75,.78),
                                    ('broader_nasal_tip_and_square_chin',1.0,1.0,1.08),
                                    ('balanced_profile_with_guarded_lips',.79,.27,.81),
                                    ('continuous_nose_and_lids_preserve_lip_relief',.96,0.,.60)):
        moves=draft(scale,crease,depth)
        for i,q in enumerate(basis.data):key.data[i].co=q.co+inv@moves.get(i,Vector())
        body.update_tag(refresh={'DATA'})
        bpy.context.view_layer.update()
        q=mesh_eval(body)
        exposed=eye_area(q[-1])
        relative={k:exposed[k]/v if v else None for k,v in src.items()}
        crosses=sorted(intersections(q)-base_cross)
        oral={}
        for k,(d,rays) in mouth.items():
            updated=[q[-1].ray_cast(v,d,.24)[3] for v,e in rays]
            oral[k]={'rays':len(rays),'new_deep_mouth_openings':sum(a is None or a>b+.017 for a,(_,b) in zip(updated,rays)),
                     'maximum_depth_change_mm':max((abs(a-b)*1000 for a,(_,b) in zip(updated,rays) if a is not None),default=0.)}
        stations={}
        for x,z in ((0,1.621),(0,1.640),(.015,1.620),(0,1.634),(0,1.577),(0,1.582),(0,1.586),(0,1.553),(.014,1.549)):
            start=Vector((x,-.235,z));direction=Vector((0,1,0))
            before=origin.ray_cast(start,direction,.4)[0]
            after=q[-1].ray_cast(start,direction,.4)[0]
            if before is not None and after is not None:stations[str(x)+'/'+str(z)]=(after.y-before.y)*1000
        row={'label':tag,'nose_to_lower_face_world_stations_mm':stations,
             'eye_visibility_ratios':relative,'new_nonadjacent_triangle_overlaps':crosses,
             'exact_mouth_lattice':oral,'body_controls':len(moves)}
        if not crosses and not any(r['new_deep_mouth_openings'] for r in oral.values()) and min(v for v in relative.values() if v)> .78:
            row['fixed_renders']=[]
            for mode in ('clay','lookdev'):
                row['fixed_renders']+=bt.render_standard_views(scene,diagnostic_render_dir,tag if mode=='clay' else tag+'_material',
                    views=['face_front','face_side','face_three_quarter'],res=(480,600),samples=8,focus_boxes=focus,
                    use_gpu=True,mode=mode,verify_framing=True,comparison_bounds=frame)['renders']
            row['offsets_world_um']={i:[round(a*1e6) for a in v] for i,v in moves.items()}
        trials.append(row)
    with open(report_path,'x') as f:json.dump({'original_eyes_preserved':True,'lid_section_mm':lid['section_mm'],'variants':trials},f,separators=(',',':'))
finally:
    body.shape_key_remove(key)
    bpy.context.view_layer.update()
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'variants':len(trials)}))
