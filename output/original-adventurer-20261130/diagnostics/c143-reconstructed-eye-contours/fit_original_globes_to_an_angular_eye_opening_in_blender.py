from pathlib import Path
from statistics import mean
from math import hypot

from math import atan2, cos, sin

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

def draft(arch, upper, relief):
    moves={}
    measurements={}
    held=[]
    for side,sign in (('L',1),('R',-1)):
        start=old_start+832*(sign<0)
        sections=defaultdict(list)
        eye=globes[side][-1]
        for column in range(64):
            old=start+column*13
            ids=[remap[i] for i in range(old,old+13)]
            v=[p[i].copy() for i in ids]
            wet=v[7]
            x=(sign*wet.x-.03192)/.01293
            z=(wet.z-1.65489-.00077*x)/.005
            angle=atan2(z,x)
            lateral,vertical=cos(angle),sin(angle)
            peak=abs(vertical)
            # Move the lateral corner up and out. Give the lower arc a
            # gently full center and mate both eye corners to the globe.
            dx=sign*.001*arch*(1.08*lateral+.38*(1-peak)**2)
            dz=.001*arch*(1.75*max(lateral,0.)**2-.70*max(-lateral,0.)**2
                            +(upper if vertical>=0 else .62)*vertical)
            move=Vector((dx,0,dz))
            new_front=None
            for gain in (1,.84,.67,.50,.33,.16,0):
                trial=wet+move*gain
                try_y=front(eye,trial)
                if try_y is not None:
                    new_front=try_y
                    move*=gain
                    break
            if new_front is None:
                continue
            wet_y=new_front-.000075
            dy=wet_y-wet.y
            weights=(0,.20,.34,.50,.72,.90,1,1,.96,.34,.19,.07,0)
            crown=peak**.68
            angle_blend=(.83 if vertical>=0 else .92)*crown+.17*(1-crown)
            edge_pre=(1.27+.17*max(vertical,0.))*.001
            plateau=(2.3 if vertical>=0 else 2.02)*.001
            posed=v.copy()
            for j,rate in enumerate(weights):
                if rate==0:
                    held.append(ids[j]);continue
                point=v[j]+move*rate
                point.y+=dy*rate
                if j==7:point.y=wet_y
                if j==6:
                    forward=front(eye,point)
                    point.y=min(wet_y-edge_pre,forward-.00046) if forward is not None else wet_y-edge_pre
                if j==8:
                    behind=front(eye,point)
                    point.y=(behind+.00085) if behind is not None else wet_y+.00119
                if j in (2,3,4,5):
                    crest={2:1.05,3:.81,4:1.04,5:.94}[j]*plateau
                    target=wet_y-crest if j>2 else min(point.y,wet_y-crest)
                    if j==3:target+=.00060*relief*crown
                    support=relief*angle_blend*{2:.11,3:.62,4:.55,5:.81}[j]
                    point.y+=(target-point.y)*support
                    ray=front(eye,point)
                    if ray is not None:point.y=min(point.y,ray-.00055)
                d=[round(x*1e6) for x in point-v[j]]
                if any(d):moves[ids[j]]=Vector(d)*1e-6
                posed[j]=point
            if lateral>.87:
                sections['outer_corner_lift_mm'].append(1000*(posed[7].z-v[7].z))
            if lateral<-.87:
                sections['inner_corner_change_mm'].append(1000*(posed[7].z-v[7].z))
            if vertical>.91:
                sections['upper_arch_lift_mm'].append(1000*(posed[7].z-v[7].z))
            if vertical<-.91:
                sections['lower_arc_drop_mm'].append(1000*(v[7].z-posed[7].z))
            sections['globe_following_wet_dist_mm'].append(1000*(new_front-posed[7].y))
        measurements[side]=summarize(sections)
    return moves,measurements,held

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
    for tag,scale,crease,depth in (('tilted_canthi_and_smooth_arch',.9,1.28,.77),
                                    ('confident_broader_almond',1.18,1.46,.95),
                                    ('subtle_lateral_lift_and_tissue_contact',.67,1.13,.81)):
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
        if not crosses and not any(p['new_deep_mouth_openings'] or p['maximum_depth_change_mm']>.0005 for p in oral.values()) and min(v for v in relative.values() if v)> .80 and max(v for v in relative.values() if v)<1.82:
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
