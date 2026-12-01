from pathlib import Path
from statistics import mean
from math import hypot

from math import exp

assert len(p)==13102
globes={name:mesh_eval(scene.objects['SM_Eye_Seated_'+name]) for name in ('L','R')}
layout=json.load(open(orbital_transfer))['mesh']
ear_layout=json.load(open(ear_transfer))['ckpt_134']['form']['mesh']['retained_source_vertex_ids']
remap={j:i for i,j in enumerate(ear_layout)}
old_start=len(layout['retained_source_vertex_ids'])
lip=json.load(open(lip_reference))['ckpt_143']['form']['variants']
lip=next(v for v in lip if v['label']=='defined_lip_corners_and_shallower_crest')
lip_moves={int(i):Vector(v)*1.e-6 for i,v in lip['offsets_world_um'].items()}
reserved=set(lip['anchors'])
assert len(lip_moves)==246 and len(reserved)==3
ring_ids={remap[i] for i in range(old_start,old_start+1664)}

def ease(a):
    a=max(0.,min(1.,a))
    return a*a*(3.-2.*a)

def ell(v,a,b):
    return exp(-.5*((v-a)/b)**2)

def push(data,index,dy):
    if abs(dy)>=.0005:
        candidate=data.get(index,Vector())+Vector((0,round(dy*1000)*1e-6,0))
        data[index]=candidate

def draft(cheek,orbital,chin):
    result=lip_moves.copy()
    for i,q in enumerate(p):
        if i in ring_ids or i in reserved:continue
        x,y,z=q*1000
        u=abs(x)
        if not(-106<y<-17 and 1554<z<1673 and u<66):continue
        surface=ease((y+106)/21)*(1-ease((y+38)/21))
        # Distribute volume across the cheek instead of raising the
        # existing central lump. Connect the lateral zygoma into the temple.
        lateral=cheek*(-1.9*ell(u,49.5,9.0)*ell(z,1629,11.6)
                       +1.8*ell(u,36.2,8.3)*ell(z,1627,9.9)
                       -.80*ell(u,22.1,5.1)*ell(z,1621,9.1))
        dorsal=-.81*ell(u,0,7.1)*ell(z,1641,4.65)
        mentolabial=-chin*1.48*ell(u,10,12.5)*ell(z,1565.5,3.75)*(1-ease((z-1571.0)/5.8))
        push(result,i,(lateral+dorsal+mentolabial)*surface)
    for sign in (1,-1):
        start=old_start+832*(sign<0)
        for col in range(64):
            idx=start+13*col
            ids=[remap[j] for j in range(idx,idx+13)]
            r=p[ids[6]]
            angle=(r.z-1.65489-.00077*((sign*r.x-.03192)/.01293))/.005
            a=min(1.,abs(angle))
            outer=min(1.,abs((sign*r.x-.03192)/.01293))
            shape=a**1.32*(1-.76*ease((outer-.64)/.36))
            if angle<0:
                for j,d in {0:-.36,1:.13,2:.90,3:1.08,4:-.31,5:-.32}.items():
                    push(result,ids[j],d*shape*orbital)
            else:
                for j,d in {0:-.17,1:.14,2:.65,3:.88,4:-.19,5:-.25}.items():
                    push(result,ids[j],d*shape*orbital)
    return result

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
    for tag,scale,crease,depth in (('continuous_malar_plane_with_sealed_lips',1.19,.83,1.),
                                    ('sculpted_orbital_shelf_and_simpler_muzzle',.93,1.18,.84),
                                    ('soft_rounded_transition_and_held_lip_seam',.76,.76,.56)):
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
        for x,z in ((0,1.621),(0,1.640),(.015,1.620),(.036,1.627),(.051,1.629),(0,1.577),(0,1.582),(0,1.586),(0,1.566)):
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
    with open(report_path,'x') as f:json.dump({'original_eyes_preserved':True,'reserved_lip_seam_vertices':lip['anchors'],'variants':trials},f,separators=(',',':'))
finally:
    body.shape_key_remove(key)
    bpy.context.view_layer.update()
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'variants':len(trials)}))
