from pathlib import Path
from statistics import mean
from math import hypot

from math import atan2, sin

layout=json.load(open(orbital_transfer))['mesh']
ear_layout=json.load(open(ear_transfer))['ckpt_134']['form']['mesh']['retained_source_vertex_ids']
remap={j:i for i,j in enumerate(ear_layout)}
old_start=len(layout['retained_source_vertex_ids'])
assert len(p)==13102
globes={a:mesh_eval(scene.objects['SM_Eye_Seated_'+a]) for a in ('L','R')}

def smooth(x):
    x=max(0.,min(1.,x))
    return x*x*(3.-2.*x)

def front(tree,q):
    point=tree.ray_cast(Vector((q.x,-.235,q.z)),Vector((0,1,0)),.3)[0]
    return point.y if point is not None else None

def summarize(rows):
    return {name:round(mean(values),4) for name,values in rows.items() if values}

def draft(fit, upper, lower):
    result={}
    sections={}
    fixed=[]
    for side,sign in (('L',1),('R',-1)):
        start=old_start+832*(sign<0)
        checks=defaultdict(list)
        for col in range(64):
            old=start+13*col
            ids=[remap[n] for n in range(old, old+13)]
            v=[p[i].copy() for i in ids]
            wet=v[7]
            r=v[6]
            x=(sign*r.x-.03192)/.01293
            z=(r.z-1.65489-.00077*x)/.005
            angle=atan2(z,x)
            polarity=sin(angle)
            central=abs(polarity)**.7
            # Both extreme canthi and the posterior flange stay anchored.
            angular=(.24+.76*central)*(1-.84*smooth((abs(x)-.82)/.19))
            tarsus=(upper if polarity>=0 else lower)
            front_depth=.001*(2.80 if polarity>=0 else 2.36)*tarsus
            # Warm skin lamella goes forwards continuously from the wet margin
            # to the visible band before turning back into the under-eye/brow.
            template={6:.51, 5:.86, 4:1.0, 3:.72, 2:.54}
            ease={6:.54, 5:1.0, 4:.88, 3:.80, 2:.24}
            q=v.copy()
            for j in (2,3,4,5,6):
                point=v[j].copy()
                goal=wet.y-front_depth*template[j]
                clearance=front(globes[side][-1],point)
                if clearance is not None:
                    goal=min(goal,clearance-.00058 if j>=5 else clearance-.00130)
                point.y+=(goal-point.y)*fit*angular*ease[j]
                diff=tuple(round(n*1e6) for n in point-v[j])
                if any(diff):
                    result[ids[j]]=Vector(diff)*1e-6
                q[j]=point
            fixed.extend(ids[j] for j in (0,1,7,8,9,10,11,12))
            if central>.88:
                name='upper' if polarity>=0 else 'lower'
                distance=max(.00015,hypot(q[5].x-q[6].x,q[5].z-q[6].z))
                checks[name+'_source_step_mm'].append((v[6].y-v[5].y)*1000)
                checks[name+'_faired_step_mm'].append((q[6].y-q[5].y)*1000)
                checks[name+'_faired_slope'].append(abs(q[5].y-q[6].y)/distance)
                checks[name+'_band_width_mm'].append(1000*hypot(q[4].x-wet.x,q[4].z-wet.z))
                checks[name+'_projected_cavity_mm'].append((q[3].y-q[4].y)*1000)
        sections[side]=summarize(checks)
    return result,sections,fixed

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
    for tag,scale,crease,depth in (('round_tarsal_band_with_held_contact',.89,1.13,1.08),
                                    ('more_open_and_recessed_lid_turn',1.0,.99,.93),
                                    ('held_globe_with_sober_upper_lid',.67,1.23,1.14)):
        moves,seating,holding=draft(scale,crease,depth)
        assert not any(i in moves for i in holding)
        for i,q in enumerate(basis.data):key.data[i].co=q.co+inv@moves.get(i,Vector())
        body.update_tag(refresh={'DATA'})
        bpy.context.view_layer.update()
        q=mesh_eval(body)
        assert max((a-b).length for i,(a,b) in enumerate(zip(p,q[0])) if i in holding)<7e-7
        exposed=eye_area(q[-1])
        relative={k:exposed[k]/v if v else None for k,v in src.items()}
        crosses=sorted(intersections(q)-base_cross)
        oral={}
        for k,(d,rays) in mouth.items():
            updated=[q[-1].ray_cast(v,d,.24)[3] for v,e in rays]
            oral[k]={'rays':len(rays),'new_deep_mouth_openings':sum(a is None or a>b+.017 for a,(_,b) in zip(updated,rays)),
                     'maximum_depth_change_mm':max((abs(a-b)*1000 for a,(_,b) in zip(updated,rays) if a is not None),default=0.)}
        row={'label':tag,'boundary_wet_margin_and_posterior_vertices_unchanged':len(set(holding)),
            'section_mm':seating,'eye_visibility_ratios':relative,'new_nonadjacent_triangle_overlaps':crosses,
            'exact_mouth_lattice':oral,'body_controls':len(moves)}
        if not crosses and not any(p['new_deep_mouth_openings'] or p['maximum_depth_change_mm']>.0005 for p in oral.values()) and min(v for v in relative.values() if v)> .78:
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
