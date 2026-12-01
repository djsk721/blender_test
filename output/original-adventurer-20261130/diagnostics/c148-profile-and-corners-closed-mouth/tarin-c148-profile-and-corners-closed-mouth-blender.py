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

from math import exp

def g(q,center,width):
    return exp(-.5*((q-center)/width)**2)

ear_options=json.load(open(ear_sculpt))['ckpt_147']['form']['variants']
ears=next(v for v in ear_options if v['label']=='defined_tragus_and_rounded_lobe')
assert not ears['new_nonadjacent_triangle_overlaps']
ear={int(i):Vector(q)*.000001 for i,q in ears['offsets_world_um'].items()}
all_rings={remap[i] for i in range(old_start,old_start+1664)}

def draft(eye_gain,face_gain,ear_gain):
    edits={}
    tests={}
    held=[]
    for side,sign in (('L',1),('R',-1)):
        start=old_start+832*(sign<0)
        optic=globes[side][-1]
        samples=defaultdict(list)
        for column in range(64):
            ids=[remap[i] for i in range(start+13*column,start+13*column+13)]
            row=[p[i].copy() for i in ids]
            rim=row[7]
            u=(sign*rim.x-.03192)/.01293
            v=(rim.z-1.65489-.00077*u)/.005
            angle=atan2(v,u)
            lateral,vertical=cos(angle),sin(angle)
            top=vertical>=0.
            outer=max(0.,lateral)
            inner=max(0.,-lateral)
            arch=abs(vertical)
            compression=.71*outer**1.50+.28*inner**2
            tasteful_overhang=.43*g(lateral,.06,.72) if top else .10
            shiftz=(-1 if top else 1)*eye_gain*arch**.68*(compression+tasteful_overhang)
            # Converge both lid corners horizontally while preserving globe centers.
            shiftx=sign*eye_gain*(-.58*outer**4+.17*inner**3)
            # Retain the current wet-lid contact in the new cross-section.
            target=row[7]+Vector((shiftx,0.,shiftz))*.001
            hit=front(optic,target)
            dry=(.11*outer**3+.07*inner**3) if not top else 0.
            target.y=hit-.000078 if hit is not None else target.y
            edge_depth=(target.y-rim.y)*1000
            weights=(0,.04,.13,.28,.53,.77,.97,1.,1.,.14,0,0,0)
            depth=(0,0,-.27,.32,-.01,.09,.20 if not top else -.22,0.,0.,0.,0.,0.,0.)
            posed=row.copy()
            for j in range(1,10):
                weight=weights[j]
                seed=row[j]
                point=seed+Vector((weight*shiftx,weight*edge_depth,weight*shiftz))*.001
                if j in (3,4,5,6):
                    point.y+=.001*depth[j]*eye_gain*(.74*arch+.26)
                    if not top:
                        point.y+=.001*dry*eye_gain
                eye_point=front(optic,point)
                if eye_point is not None:
                    if j==7:point.y=eye_point-.000078
                    elif j==8:point.y=eye_point+.00088
                    elif j<=6:point.y=min(point.y,eye_point-(.00046 if j>=5 else .00062))
                edit=[round(k*1e6) for k in point-seed]
                if any(edit):edits[ids[j]]=Vector(edit)*1e-6
                posed[j]=point
            held.extend(ids[j] for j in (0,10,11,12))
            seated=front(optic,posed[7])
            if seated is not None:samples['tearline_anterior_clearance_mm'].append((seated-posed[7].y)*1000)
            if top and arch>.8:samples['central_upper_rim_lowering_mm'].append((rim.z-posed[7].z)*1000)
            if outer>.82:samples['outer_rim_taper_total_displacement_mm'].append((posed[7]-rim).length*1000)
        tests[side]=summarize(samples)
    if face_gain:
        for i,q in enumerate(p):
            if i in all_rings or i in ear:continue
            x,y,z=q*1000
            u=abs(x)
            if not(-117<y<-18 and u<65 and 1544<z<1670):continue
            forward=smooth((-y-24)/31)
            near_center=(1-smooth((u-3.7)/11.8))
            preservation=smooth((z-1608)/9.)*smooth((1670-z)/9.)
            bridge=near_center*preservation*(-4.43*g(z,1645.5,8.7)-.80*g(z,1635,6.1)+.42*g(z,1620,4.6))
            # A broad plane rather than a concentrated cheek mound.
            cheek=g(z,1625,10.5)*(2.35*g(u,36.0,7.2)-.68*g(u,48.6,5.0))*smooth((z-1607)/7)
            lip_mask=(1-smooth((u-9)/14.5))*(1-g(z,1582.15,1.55))
            lips=lip_mask*(.92*g(z,1576.8,2.30)+.71*g(z,1585.0,1.80)-1.80*g(z,1569.6,2.90))
            jaw_dx=.95*g(u,42.5,8.1)*g(z,1566.0,7.5)*smooth((z-1545)/9)*smooth((1579-z)/7)
            jaw_dy=-.66*g(u,39.5,9.1)*g(z,1560,8.8)
            d=Vector(((1 if x>0 else -1)*jaw_dx,bridge+cheek+lips+jaw_dy,0))*forward*face_gain
            rounded=[round(w*1000) for w in d]
            if any(rounded):edits[i]=Vector(rounded)*1e-6
    if ear_gain:
        for i,v in ear.items():edits[i]=Vector([round(k*ear_gain*1e6)*1e-6 for k in v])
    return edits,tests,held

def triangle_quality(new,indices):
    picked={tuple(f) for f in tri if set(f)&indices}
    ratios=[]
    dots=[]
    collapsed=inverted=0
    for i,j,k in sorted(picked):
        a=(p[j]-p[i]).cross(p[k]-p[i])
        b=(new[j]-new[i]).cross(new[k]-new[i])
        if a.length<2e-12:continue
        ratios.append(b.length/a.length)
        if b.length<2e-12:
            collapsed+=1
        else:
            v=a.normalized().dot(b.normalized())
            dots.append(v)
            inverted+=int(v<=0.)
    return {'minimum_area_ratio':min(ratios),'minimum_normal_dot':min(dots),'new_collapsed':collapsed,'new_inverted':inverted,'sample_count':len(ratios)}

def relax_marginal_triangles(moves):
    regions=[(i,j,k) for i,j,k in tri if {i,j,k}&moves.keys()]
    base_normals=[(p[j]-p[i]).cross(p[k]-p[i]) for i,j,k in regions]
    affected=set()
    steps=[]
    for attempt in range(24):
        bad=set()
        for (i,j,k),a in zip(regions,base_normals):
            if a.length<2e-12:continue
            v,w,x=(p[n]+moves.get(n,Vector()) for n in (i,j,k))
            b=(w-v).cross(x-v)
            if b.length<a.length*.18 or a.normalized().dot(b.normalized())<.16:
                bad.update(n for n in (i,j,k) if n in moves)
        if not bad:break
        steps.append(len(bad))
        affected.update(bad)
        for i in bad:
            q=Vector([round(a*.72e6)*1e-6 for a in moves[i]])
            if q.length:moves[i]=q
            else:del moves[i]
    return {'damped_vertices':len(affected),'affected_per_step':steps}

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
key=body.shape_key_add(name='TMP_Tarin_ProfileCanthiAndLobes',from_mix=False)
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
    for tag,eye,face,ear_strength in (
            ('calm_corners_and_continuous_bridge',1.,1.,.9),
            ('restrained_corner_turn_with_full_facial_planes',.68,.88,1.),
            ('stronger_canthus_and_guarded_nasal_profile',1.25,.76,1.12)):
        moves,seating,holding=draft(eye,face,ear_strength)
        conditioning=relax_marginal_triangles(moves)
        assert not any(i in moves for i in holding)
        protected_oral_vertices=set()
        for oral_round in range(8):
            for i,q in enumerate(basis.data):
                key.data[i].co=q.co+inv@moves.get(i,Vector())
            body.update_tag(refresh={'DATA'})
            bpy.context.view_layer.update()
            q=mesh_eval(body)
            seal=set()
            for direction,rays in mouth.values():
                for point,expected in rays:
                    got=q[-1].ray_cast(point,direction,.24)[3]
                    if got is not None and got<=expected+.017:continue
                    triangle=origin.ray_cast(point,direction,.24)[2]
                    if triangle is not None:seal.update(i for i in tri[triangle] if i in moves)
            if not seal or oral_round==7:break
            protected_oral_vertices.update(seal)
            for i in seal:del moves[i]
        assert max((a-b).length for i,(a,b) in enumerate(zip(p,q[0])) if i in holding)<7e-7
        exposed=eye_area(q[-1])
        relative={k:exposed[k]/v if v else None for k,v in src.items()}
        crosses=sorted(intersections(q)-base_cross)
        oral={}
        for k,(d,rays) in mouth.items():
            updated=[q[-1].ray_cast(v,d,.24)[3] for v,e in rays]
            oral[k]={'rays':len(rays),'new_deep_mouth_openings':sum(a is None or a>b+.017 for a,(_,b) in zip(updated,rays)),
                     'maximum_depth_change_mm':max((abs(a-b)*1000 for a,(_,b) in zip(updated,rays) if a is not None),default=0.)}
        quality=triangle_quality(q[0],set(moves))
        root_line={}
        for z in (1555,1569,1576,1582,1586,1614,1621,1627,1636,1640,1646,1651,1655,1662):
            begin=Vector((0,-.235,z*.001));direction=Vector((0,1,0))
            a=origin.ray_cast(begin,direction,.4)[0];b=q[-1].ray_cast(begin,direction,.4)[0]
            if a is not None and b is not None:root_line[str(z)]=(b.y-a.y)*1000
        row={'label':tag,'relaxation':conditioning,'oral_seal_vertices_pinned':sorted(protected_oral_vertices),'edit_quality':quality,'central_nasal_root_delta_mm':root_line,
             'boundary_wet_margin_and_posterior_vertices_unchanged':len(set(holding)),
             'planned_tearline_and_aperture_section_mm_before_local_relaxation':seating,'eye_visibility_ratios':relative,'new_nonadjacent_triangle_overlaps':crosses,
             'exact_mouth_lattice':oral,'body_controls':len(moves)}
        if not crosses and not quality['new_inverted'] and not quality['new_collapsed'] and not any(p['new_deep_mouth_openings'] for p in oral.values()):
            row['fixed_renders']=[]
            for mode in ('clay','lookdev'):
                row['fixed_renders']+=bt.render_standard_views(scene,diagnostic_render_dir,tag if mode=='clay' else tag+'_material',
                    views=['face_front','face_side','face_three_quarter'],res=(480,600),samples=8,focus_boxes=focus,
                    use_gpu=True,mode=mode,verify_framing=True,comparison_bounds=frame)['renders']
            row['offsets_world_um']={i:[round(a*1e6) for a in v] for i,v in moves.items()}
        trials.append(row)
    with open(report_path,'x') as f:json.dump({'original_eye_transform_mesh_and_gaze_preserved':True,'variants':trials},f,separators=(',',':'))
finally:
    body.shape_key_remove(key)
    bpy.context.view_layer.update()
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'variants':len(trials)}))
