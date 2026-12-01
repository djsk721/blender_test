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

lip_rows=json.load(open(lip_study))['ckpt_146']['form']['variants']
lips=next(v for v in lip_rows if v['label']=='defined_lip_arch_and_retained_contact')
assert not lips['new_intersections']
lip={int(i):Vector(q)*.000001 for i,q in lips['offsets_world_um'].items()}
all_rings={remap[i] for i in range(old_start,old_start+1664)}

def g(value,center,width):
    return exp(-.5*((value-center)/width)**2)

def draft(roll,groove,middle):
    edits={}
    tests={}
    held=[]
    for side,sign in (('L',1),('R',-1)):
        start=old_start+832*(sign<0)
        eye=globes[side][-1]
        samples=defaultdict(list)
        for column in range(64):
            ids=[remap[i] for i in range(start+13*column,start+13*column+13)]
            row=[p[i].copy() for i in ids]
            rim=row[7]
            x=(sign*rim.x-.03192)/.01293
            z=(rim.z-1.65489-.00077*x)/.005
            angle=atan2(z,x)
            horizontal,vertical=cos(angle),sin(angle)
            top=vertical>=0
            arc=.25+.75*abs(vertical)**.70
            medial=max(0.,-horizontal)**3
            lateral=max(0.,horizontal)**4
            outer=Vector((row[4].x-rim.x,0,row[4].z-rim.z)).normalized()
            relief=roll*arc
            # Locate the roll near the wet margin and let the fifth and fourth
            # rails form its broad tangent into a distinct, recessed crease.
            depth=(0.0,-.04,.37,groove*(1.12 if top else .98),
                    .22,-1.12 if top else -1.22,-1.58 if top else -1.19)
            radial=(0.,0.,-.08,-.12,-.25,-.39,.20 if top else .12)
            posed=row.copy()
            for j in range(1,7):
                q=row[j].copy()
                q.y+=depth[j]*relief*.001
                q+=outer*radial[j]*relief*.001
                q.y-=.00068*(.84*medial+.52*lateral)*roll*(1. if j==6 else .57 if j==5 else .0)
                hit=front(eye,q)
                if hit is not None:
                    q.y=min(q.y,hit-(.00043 if j>=5 else .00057))
                move=[round(v*1e6) for v in q-row[j]]
                if any(move):edits[ids[j]]=Vector(move)*1e-6
                posed[j]=q
            held.extend(ids[j] for j in (0,7,8,9,10,11,12))
            if abs(vertical)>.78:
                name='upper' if top else 'lower'
                samples[name+'_near_lid_forward_of_seam_mm'].append((rim.y-posed[6].y)*1000)
                samples[name+'_crease_behind_roll_mm'].append((posed[3].y-posed[5].y)*1000)
            if medial>.7 or lateral>.7:
                name='medial' if medial>.7 else 'lateral'
                samples[name+'_near_lid_forward_of_seam_mm'].append((rim.y-posed[6].y)*1000)
        tests[side]=summarize(samples)
    if middle:
        for i,q in enumerate(p):
            if i in all_rings:continue
            x,y,z=q*1000
            u=abs(x)
            if not(-115<y<-36 and u<62 and 1568<z<1661):continue
            forward=smooth((-y-36)/18)
            center=(1-smooth((u-3.4)/10.0))
            dorsum=-2.46*g(z,1640,5.9)*center
            tip=1.77*g(z,1621,4.1)*g(u,0,5.1)
            ala=-.83*g(z,1614,2.8)*(g(u,13.0,2.9)-.21*g(u,7.9,1.9))
            cheek=1.80*g(z,1622,11.5)*(g(u,37,7.6)-.50*g(u,51,6.8))
            qd=Vector((0,round(1000*middle*forward*(dorsum+tip+ala+cheek))*1e-6,0))
            v=qd+middle*lip.get(i,Vector())
            if v.length:edits[i]=Vector([round(w*1e6)*1e-6 for w in v])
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
    for tag,roll,groove,middle in (
            ('defined_tarsal_curve_and_lower_roll',.90,1.68,0.),
            ('limited_tarsal_curve_and_full_midface',.85,1.66,1.),
            ('firm_upper_edge_with_continuous_midface',1.27,1.79,.82)):
        moves,seating,holding=draft(roll,groove,middle)
        conditioning=relax_marginal_triangles(moves)
        assert not any(i in moves for i in holding)
        for i,q in enumerate(basis.data):key.data[i].co=q.co+inv@moves.get(i,Vector())
        body.update_tag(refresh={'DATA'})
        bpy.context.view_layer.update()
        q=mesh_eval(body)
        assert max((a-b).length for i,(a,b) in enumerate(zip(p,q[0])) if i in holding)<7e-7
        for side,sign in (('L',1),('R',-1)):
            start=old_start+832*(sign<0)
            samples=defaultdict(list)
            for column in range(64):
                ids=[remap[i] for i in range(start+13*column,start+13*column+13)]
                row=[q[0][i] for i in ids]
                rim=row[7]
                x=(sign*rim.x-.03192)/.01293
                z=(rim.z-1.65489-.00077*x)/.005
                angle=atan2(z,x)
                horizontal,vertical=cos(angle),sin(angle)
                if abs(vertical)>.78:
                    name='upper' if vertical>=0 else 'lower'
                    samples[name+'_near_lid_forward_of_seam_mm'].append((rim.y-row[6].y)*1000)
                    samples[name+'_crease_behind_roll_mm'].append((row[3].y-row[5].y)*1000)
                if abs(horizontal)**4>.70:
                    name='medial' if horizontal<0. else 'lateral'
                    samples[name+'_near_lid_forward_of_seam_mm'].append((rim.y-row[6].y)*1000)
            seating[side]=summarize(samples)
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
             'boundary_wet_margin_and_posterior_vertices_unchanged':len(set(holding)),
             'section_mm':seating,'eye_visibility_ratios':relative,'new_nonadjacent_triangle_overlaps':crosses,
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
