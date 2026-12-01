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

def draft(rounding,raise_lower,shape_corners):
    controls={}
    stats={}
    held=[]
    for side,sign in (('L',1),('R',-1)):
        offset=old_start+832*(sign<0)
        optical=globes[side][-1]
        metrics=defaultdict(list)
        for j in range(64):
            ids=[remap[i] for i in range(offset+13*j,offset+13*j+13)]
            row=[p[i].copy() for i in ids]
            rim=row[7]
            x=(sign*rim.x-.03192)/.01293
            z=(rim.z-1.65489-.00077*x)/.005
            angle=atan2(z,x)
            a,b=cos(angle),sin(angle)
            lower=max(0.,-b)
            upper=max(0.,b)
            nasal=max(0.,-a)**3.9
            outer=max(0.,a)**3.9
            # Turn the skin along the globe without preserving the source's
            # round lower opening. Taper width and relief at both junctions.
            dx=sign*shape_corners*(.23*nasal-.36*outer)
            dz=(raise_lower*lower**.87-.25*upper**.94)-shape_corners*(.36*nasal-.14*outer)
            if not rounding and not raise_lower:dz=0.
            target=rim+Vector((dx,0.,dz))*.001
            hit=front(optical,target)
            if hit is not None:target.y=hit-.000078
            dy=(target.y-rim.y)*1000
            migration=(0.,.035,.11,.21,.38,.66,.90,1.,1.,.20,0.,0.,0.)
            posed=row.copy()
            for rail in range(1,10):
                amt=migration[rail]
                q=row[rail]+Vector((dx,dy,dz))*amt*.001
                if rail in (4,5,6):
                    # Tarsal thickness blends across the central arc into
                    # the cheek. The shape is lighter at the corners.
                    section=(1.94,1.47,1.04)[rail-4]
                    strength=rounding*lower**.69*(1-.39*nasal-.24*outer)
                    aim=target.y-section*.001
                    q.y+=(aim-q.y)*strength
                if rail==3:
                    q.y-=rounding*.00042*lower**.77*(1-.60*nasal)
                contact=front(optical,q)
                if contact is not None:
                    if rail==7:q.y=contact-.000078
                    elif rail==8:q.y=contact+.00088
                    elif rail<=6:q.y=min(q.y,contact-(.00039 if rail>=5 else .00050))
                d=tuple(round(v*1e6) for v in (q-row[rail]))
                if any(d):controls[ids[rail]]=Vector(d)*1e-6
                posed[rail]=q
            held.extend(ids[i] for i in (0,10,11,12))
            if lower>.83:
                metrics['lower_aperture_lift_mm'].append((posed[7].z-rim.z)*1000)
                metrics['trimmed_skin_profile_relief_mm'].append((posed[5].y-row[5].y)*1000)
            if max(nasal,outer)>.6:
                metrics['canthal_vertical_change_mm'].append((posed[7].z-rim.z)*1000)
        stats[side]=summarize(metrics)
    return controls,stats,held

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
detail={
    'eyes_front_detail': {'target':[0,-.054,1.655], 'offset':[0,-.29,.008], 'lens':78.},
    'eyes_left_front_detail': {'target':[0,-.054,1.655], 'offset':[.145,-.265,.012], 'lens':78.},
    'eyes_right_front_detail': {'target':[0,-.054,1.655], 'offset':[-.145,-.265,.012], 'lens':78.},
    'eyes_profile_detail': {'target':[.028,-.065,1.653], 'offset':[.295,-.041,.007], 'lens':87.},
}
basis=body.data.shape_keys.reference_key
key=body.shape_key_add(name='TMP_Tarin_NewLowerTarsalSection',from_mix=False)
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
    for tag,rounding,lift,corner in (
        ('subtle_lid_to_cheek_continuity',.72,.59,.82),
        ('wrapped_lower_lid_and_tapered_corners',.95,1.03,1.04),
        ('higher_lower_lid_with_shallow_return',.89,1.36,.82)):
        moves,seating,holding=draft(rounding,lift,corner)
        conditioning=relax_marginal_triangles(moves)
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
        quality=triangle_quality(q[0],set(moves))
        root_line={}
        for z in (1614,1621,1627,1636,1640,1646,1651,1655):
            begin=Vector((0,-.235,z*.001));direction=Vector((0,1,0))
            a=origin.ray_cast(begin,direction,.4)[0];b=q[-1].ray_cast(begin,direction,.4)[0]
            if a is not None and b is not None:root_line[str(z)]=(b.y-a.y)*1000
        row={'label':tag,'relaxation':conditioning,'edit_quality':quality,'central_nasal_root_delta_mm':root_line,
             'held_outer_and_posterior_mesh_vertices':len(set(holding)),
             'designed_section_before_local_triangle_relaxation_mm':seating,'eye_visibility_ratios':relative,'new_nonadjacent_triangle_overlaps':crosses,
             'exact_mouth_lattice':oral,'body_controls':len(moves)}
        if not crosses and not quality['new_inverted'] and not quality['new_collapsed'] and not any(p['new_deep_mouth_openings'] for p in oral.values()):
            row['fixed_renders']=[]
            for mode in ('clay','lookdev'):
                row['fixed_renders']+=bt.render_standard_views(scene,diagnostic_render_dir,tag if mode=='clay' else tag+'_material',
                    views=['face_front','face_side','face_three_quarter'],res=(480,600),samples=8,focus_boxes=focus,
                    use_gpu=True,mode=mode,verify_framing=True,comparison_bounds=frame)['renders']
            for mode in ('clay','lookdev'):
                row['detail_renders']=row.get('detail_renders',[])+bt.render_standard_views(
                    scene,diagnostic_render_dir,tag+'_orbital_'+mode,
                    views=list(detail),res=(768,672),samples=16,focus_boxes=detail,use_gpu=True,
                    mode=mode,verify_framing=True,comparison_bounds=frame)['renders']
            row['offsets_world_um']={i:[round(a*1e6) for a in v] for i,v in moves.items()}
        trials.append(row)
    with open(report_path,'x') as f:json.dump({'original_eye_transform_mesh_and_gaze_preserved':True,'variants':trials},f,separators=(',',':'))
finally:
    body.shape_key_remove(key)
    bpy.context.view_layer.update()
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'variants':len(trials)}))
