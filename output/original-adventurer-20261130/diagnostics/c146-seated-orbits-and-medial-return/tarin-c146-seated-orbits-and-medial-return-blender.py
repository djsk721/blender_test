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

materials={name:scene.objects['SM_Eye_Seated_'+name] for name in ('L','R')}
base_eye_matrices={name:obj.matrix_world.copy() for name,obj in materials.items()}
medial_data=json.load(open(medial_probe))['ckpt_146']['form']['variants']
medial_data=next(v for v in medial_data if v['label']=='rounded_medial_canthal_seat')
medial={int(i):Vector(v)*1e-6 for i,v in medial_data['offsets_world_um'].items()}
all_rings={remap[i] for i in range(old_start,old_start+1664)}

def move_optics(inset):
    for name,obj in materials.items():
        actual=base_eye_matrices[name].copy()
        actual.translation+=Vector((0,inset*1e-3,0))
        obj.matrix_world=actual
    bpy.context.view_layer.update()
    return {name:mesh_eval(obj) for name,obj in materials.items()}

def draft(stepped_bed, root_rise, relief):
    edits={}
    measure={}
    held=[]
    for s,sign in (('L',1),('R',-1)):
        base=old_start+832*(sign<0)
        eye=globes[s][-1]
        samples=defaultdict(list)
        for col in range(64):
            ids=[remap[i] for i in range(base+13*col,base+13*col+13)]
            row=[p[i].copy() for i in ids]
            r=row[7]
            x=(sign*r.x-.03192)/.01293
            z=(r.z-1.65489-.00077*x)/.005
            angle=atan2(z,x)
            l,h=cos(angle),sin(angle)
            coverage=max(0.,-h)**.84
            peak=abs(h)**.49
            radial=1-.33*smooth((abs(l)-.81)/.19)
            bed_weight=(0,.17,.42,.72,.94,.97,1,1,1,.46,.26,.12,0)
            back_wall=(0,0,.09,.41,.35,.10,0,0,0,.18,.12,.04,0)
            posed=row.copy()
            for j,weight in enumerate(bed_weight):
                if weight==0:
                    held.append(ids[j])
                    continue
                point=row[j]+medial.get(ids[j],Vector())
                point.y+=.001*stepped_bed*weight
                point.y+=.001*back_wall[j]*relief*peak*radial
                if j in (4,5):
                    point.y-=.00023*coverage*relief*radial*{4:.65,5:1.0}[j]
                old_or_new_eye=front(eye,point)
                if j==7 and old_or_new_eye is not None:point.y=old_or_new_eye-.000078
                if j==8 and old_or_new_eye is not None:point.y=old_or_new_eye+.00088
                if j<=6 and old_or_new_eye is not None:
                    point.y=min(point.y,old_or_new_eye-(.00045 if j>=5 else .00063))
                offset=[round(v*1e6) for v in point-row[j]]
                if any(offset):edits[ids[j]]=Vector(offset)*1e-6
                posed[j]=point
            clearance=front(eye,posed[7])
            if clearance is not None:samples['contact_clearance_mm'].append(1000*(clearance-posed[7].y))
            if coverage>.85:
                samples['scleral_lid_ledge_mm'].append(1000*(posed[7].y-posed[6].y))
                samples['lower_fold_depth_change_mm'].append(1000*(posed[3].y-row[3].y))
            if l<-.87:
                samples['medial_corner_depth_change_mm'].append(1000*(posed[7].y-row[7].y))
        measure[s]=summarize(samples)
    if root_rise:
        for i,q in enumerate(p):
            if i in all_rings:continue
            x,y,z=q*1000
            u=abs(x)
            if not(-96<y<-47 and u<17.6 and 1636.5<z<1667.4):continue
            w=(1-smooth((u-4.)/13.6))*(1-smooth((y+64.)/17.))*smooth((z-1636.5)/5.0)*(1-smooth((z-1662)/5.4))
            dy=-1000*root_rise*exp(-.5*((z-1650.8)/5.75)**2)*w
            value=round(dy)
            if value:edits[i]=Vector((0,value*1e-6,0))
    return edits,measure,held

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
    for tag,shift,nose,depth in (('recessed_orbit_and_medial_return',2.20,1.38,1.0),
                                    ('deep_orbit_and_continuous_bridge',2.85,1.69,1.13),
                                    ('moderate_socket_and_shallow_dorsal_turn',1.36,1.14,.84)):
        globes=move_optics(shift)
        moves,seating,holding=draft(shift,nose,depth)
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
        for z in (1639,1646,1651,1655):
            begin=Vector((0,-.235,z*.001));direction=Vector((0,1,0))
            a=origin.ray_cast(begin,direction,.4)[0];b=q[-1].ray_cast(begin,direction,.4)[0]
            if a is not None and b is not None:root_line[str(z)]=(b.y-a.y)*1000
        matrices={obj.name:[list(v) for v in obj.matrix_world] for obj in materials.values()}
        row={'label':tag,'optical_local_translation_mm':shift,'new_eye_world_matrices':matrices,
             'edit_quality':quality,'central_nasal_root_delta_mm':root_line,'boundary_wet_margin_and_posterior_vertices_unchanged':len(set(holding)),
            'section_mm':seating,'eye_visibility_ratios':relative,'new_nonadjacent_triangle_overlaps':crosses,
            'exact_mouth_lattice':oral,'body_controls':len(moves)}
        if not crosses and not quality['new_inverted'] and not quality['new_collapsed'] and not any(p['new_deep_mouth_openings'] or p['maximum_depth_change_mm']>.0005 for p in oral.values()) and min(v for k,v in relative.items() if v and 'face_side' not in k)>.84:
            row['fixed_renders']=[]
            for mode in ('clay','lookdev'):
                row['fixed_renders']+=bt.render_standard_views(scene,diagnostic_render_dir,tag if mode=='clay' else tag+'_material',
                    views=['face_front','face_side','face_three_quarter'],res=(480,600),samples=8,focus_boxes=focus,
                    use_gpu=True,mode=mode,verify_framing=True,comparison_bounds=frame)['renders']
            row['offsets_world_um']={i:[round(a*1e6) for a in v] for i,v in moves.items()}
        trials.append(row)
    with open(report_path,'x') as f:json.dump({'original_eye_mesh_and_gaze_preserved':True,'variants':trials},f,separators=(',',':'))
finally:
    move_optics(0.)
    body.shape_key_remove(key)
    bpy.context.view_layer.update()
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'variants':len(trials)}))
