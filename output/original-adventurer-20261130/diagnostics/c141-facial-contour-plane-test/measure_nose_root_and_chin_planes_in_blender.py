from pathlib import Path
from statistics import mean
from math import hypot

from math import exp

assert len(p)==13102
globes={a:mesh_eval(scene.objects['SM_Eye_Seated_'+a]) for a in ('L','R')}
def smooth(a):
    q=max(0.,min(1.,a))
    return q*q*(3.-2.*q)

def g(v,a,b):
    return exp(-.5*((v-a)/b)**2)
def draft(dorsum,midface,chin):
    moves={}
    fixed=[]
    for i,q in enumerate(p):
        x,y,z=q
        u=abs(x)
        if y>-.019 or y<-.117 or z>1.652 or z<1.528 or u>.075:continue
        s=1 if x>=0 else -1
        anterior=smooth((y+.124)/.033)*(1-smooth((y+.045)/.026))
        mid=smooth((z-1.604)/.014)*(1-smooth((z-1.646)/.007))
        core=1-smooth((u-.005)/.012)
        y_nose=mid*core*dorsum*(-2.86*g(z,1.6395,.0056)+2.76*g(z,1.621,.0059)+.93*g(z,1.6117,.0046))
        y_cheek=midface*(1.95*g(u,.040,.0107)*g(z,1.621,.014)-.72*g(u,.057,.009)*g(z,1.622,.012))
        y_cheek*=smooth((z-1.597)/.014)*(1-smooth((z-1.639)/.011))
        # Keep the mouth seam and upper lip contact in their original form and
        # sharpen the larger transition that starts below the lower vermilion.
        hold=1-smooth((z-1.5725)/.0068)
        y_chin=chin*hold*(
            +2.25*g(z,1.5665,.0039)*g(u,0,.0183)
            -.36*g(z,1.5514,.0055)*g(u,0,.0185))
        transition=chin*g(z,1.544,.0084)*g(u,.048,.015)*(1-smooth((u-.066)/.008))
        dx=-s*transition*1.52*anterior
        dy=anterior*(y_nose+y_cheek+y_chin)
        vec=tuple(round(v*1000) for v in (dx,dy,0))
        if any(vec):moves[i]=Vector(vec)*.000001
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
    for tag,scale,crease,depth in (('clearer_mid_bridge_and_lip_chin_turn',1.,.93,1.),
                                    ('natural_bridge_and_lower_face',.77,1.14,.83),
                                    ('tapered_chin_and_shallow_dorsal_break',.94,.81,1.38)):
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
        for x,z in ((0,1.621),(0,1.640),(.015,1.620),(.04,1.623),(.056,1.624),(0,1.566),(0,1.553),(.007,1.567)):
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
    with open(report_path,'x') as f:json.dump({'original_eyes_preserved':True,'variants':trials},f,separators=(',',':'))
finally:
    body.shape_key_remove(key)
    bpy.context.view_layer.update()
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'variants':len(trials)}))
