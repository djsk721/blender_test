from pathlib import Path
from statistics import mean
from math import hypot

from math import exp

assert len(p)==13102
globes={name:mesh_eval(scene.objects['SM_Eye_Seated_'+name]) for name in ('L','R')}
source=json.load(open(lip_reference))['ckpt_143']['form']['variants']
source=next(v for v in source if v['label']=='relieved_lip_ledge_with_retained_seam')
lips={int(i):Vector(v)*1e-6 for i,v in source['offsets_world_um'].items()}
pins=set(source['anchors'])

def ease(x):
    x=max(0.,min(1.,x))
    return x*x*(3.-2.*x)

def g(x,a,b):
    return exp(-.5*((x-a)/b)**2)

def draft(chin, underside, lip):
    edits={i:Vector([round(d*lip*1e6)*1e-6 for d in v]) for i,v in lips.items()} if lip else {}
    for i,q in enumerate(p):
        if i in pins:
            continue
        x,y,z=q*1000
        u=abs(x)
        if not(-84<y<-17 and 1524<z<1573 and u<49):continue
        support=ease((y+84)/13)*(1-ease((y+41)/21))
        # Flatten only the anterior chin pad, maintaining the chin tip
        # and the width at the more posterior mandibular angle.
        patch=chin*g(z,1553.6,6.3)*g(u,18.4,7.9)*ease((u-5.5)/7.0)
        patch*=1-ease((z-1560)/7.3)
        turn=underside*g(z,1538,6.0)*g(u,13.0,13.0)
        throat=underside*.61*g(z,1533,5.75)*g(u,17.0,15.1)*(1-ease((y+21)/6.0))
        step=-.70*g(z,1566.1,4.65)*g(u,6.1,12.5)*(1-ease((z-1570)/3.0))
        dx=(1 if x>0 else -1)*patch*.39
        dy=-patch+turn+throat+step
        d=Vector((round(dx*support*1000),round(dy*support*1000),0))*1e-6
        if d.length>5e-10:edits[i]=edits.get(i,Vector())+d
    return edits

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
    for tag,scale,crease,depth in (('short_squared_chin_and_mandibular_turn',4.6,2.15,0.),
                                    ('defined_square_chin_with_softer_lip_crest',4.2,2.00,.63),
                                    ('firm_chin_with_guarded_jaw_to_throat',3.4,2.6,.38)):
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
        for x,z in ((0,1.538),(0,1.554),(.013,1.554),(.018,1.554),(.024,1.554),(0,1.576),(0,1.582),(.018,1.542),(0,1.565)):
            start=Vector((x,-.235,z));direction=Vector((0,1,0))
            before=origin.ray_cast(start,direction,.4)[0]
            after=q[-1].ray_cast(start,direction,.4)[0]
            if before is not None and after is not None:stations[str(x)+'/'+str(z)]=[before.y*1000,after.y*1000,(after.y-before.y)*1000]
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
    with open(report_path,'x') as f:json.dump({'original_eyes_preserved':True,'sealed_lip_pin_vertices':source['anchors'],'variants':trials},f,separators=(',',':'))
finally:
    body.shape_key_remove(key)
    bpy.context.view_layer.update()
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'variants':len(trials)}))
