from pathlib import Path
from statistics import mean
from math import hypot

from math import atan2, cos, sin

layout=json.load(open(orbital_transfer))['mesh']
old_start=len(layout['retained_source_vertex_ids'])
assert old_start==10689 and len(p)==12353 and len(faces)==12677
remap={i:i for i in range(len(p))}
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

rings={remap[i] for i in range(old_start,old_start+1664)}

def bell(a,center,width):
    return exp(-.5*((a-center)/width)**2)

local_views={
    'eyes_front':{'target':[0.,-.052,1.655],'offset':[0.,-.275,.006],'lens':86.},
    'eyes_other_three_quarter':{'target':[0.,-.052,1.655],'offset':[-.153,-.255,.008],'lens':85.},
    'eyes_skimming_profile':{'target':[.018,-.052,1.655],'offset':[.235,-.116,.012],'lens':81.},
}

from mathutils import Matrix

optic_objects={a:scene.objects['SM_Eye_Seated_'+a] for a in ('L','R')}
base_matrices={a:obj.matrix_world.copy() for a,obj in optic_objects.items()}
centers={}
for side,geo in globes.items():
    native=geo[0]
    centers[side]=Vector(tuple((min(v[i] for v in native)+max(v[i] for v in native))*.5 for i in range(3)))


def install_globes(scale):
    for side,obj in optic_objects.items():
        center=centers[side]
        frame=Matrix.Translation(center)
        obj.matrix_world=frame@Matrix.Diagonal((scale,scale,scale,1.))@frame.inverted()@base_matrices[side]
    bpy.context.view_layer.update()
    globes.update({a:mesh_eval(obj) for a,obj in optic_objects.items()})


def draft(aperture,scale,lid_push,unused):
    install_globes(scale)
    controls={}
    if not aperture:return controls
    for side,sign in (('L',1),('R',-1)):
        start=old_start+832*(sign<0)
        globe=globes[side][-1]
        for col in range(64):
            ids=[remap[i] for i in range(start+13*col,start+13*col+13)]
            row=[p[i].copy() for i in ids]
            wet0=row[7]
            a=(sign*wet0.x-.03192)/.01293
            b=(wet0.z-1.65489-.00077*a)/.005
            phi=atan2(b,a)
            up=max(0.,sin(phi))
            down=max(0.,-sin(phi))
            outer=max(0.,cos(phi))**3
            inner=max(0.,-cos(phi))**3
            # Enlarge the globe and visibly open the orbit together, with
            # the same physical globe center and aim for both eyes.
            dx=sign*aperture*(.56*outer-.24*inner)
            dz=aperture*(.66*up-1.12*down)*(1.-.31*outer-.24*inner)
            wet=wet0+Vector((dx,0.,dz))*.001
            front_y=front(globe,wet)
            if front_y is None:continue
            wet.y=front_y-.000085
            delta=wet-wet0
            row_weight=(0.,.025,.11,.25,.43,.70,.92,1.,1.,.13,0.,0.,0.)
            lip_mass=(0.,0.,0.,.17,.48,.67,.51,0.,0.,0.,0.,0.,0.)
            for j in range(1,10):
                target=row[j]+delta*row_weight[j]
                target.y-=.001*lid_push*lip_mass[j]*(.39+.51*up+.29*down)*(1.-.31*inner-.26*outer)
                cover=front(globe,target)
                if cover is not None:
                    if j==7:target.y=cover-.000085
                    elif j==8:target.y=cover+.00080
                    elif j<=6:target.y=min(target.y,cover-(.00050 if j>=5 else .00064))
                amount=[round(v*1e6) for v in target-row[j]]
                if any(amount):controls[ids[j]]=Vector(amount)*1e-6
    return controls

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
key=body.shape_key_add(name='TMP_Tarin_CoordinatedFaceSculpt',from_mix=False)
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
    for tag,lids,bridge,muzzle,jaw in (
        ('saved_checkpoint_162_face',0.,1.,0.,0.),
        ('coordinated_larger_eye_and_supported_lid_roll',.82,1.063,.84,0.),
        ('larger_stylized_orbits_with_the_same_gaze',1.09,1.096,1.09,0.)):
        moves=draft(lids,bridge,muzzle,jaw)
        conditioning=relax_marginal_triangles(moves)
        held_oral=set()
        held=[remap[old_start+side*832+13*col+j] for side in range(2) for col in range(64) for j in (0,10,11,12)]
        holding=set(held)
        assert not (holding & moves.keys())
        region_collisions=[]
        relaxed_faces=set()
        for attempt in range(21):
            for i,b in enumerate(basis.data):key.data[i].co=b.co+inv@moves.get(i,Vector())
            body.update_tag(refresh={'DATA'})
            bpy.context.view_layer.update()
            q=mesh_eval(body)
            needed=set()
            for d,rays in mouth.values():
                for point,expected in rays:
                    got=q[-1].ray_cast(point,d,.24)[3]
                    if got is not None and got<=expected+.017:continue
                    idx=origin.ray_cast(point,d,.24)[2]
                    if idx is not None:needed.update(k for k in tri[idx] if k in moves)
            conflicts=intersections(q)-base_cross
            region_collisions.append(len(conflicts))
            if (not needed and not conflicts) or attempt==20:break
            held_oral.update(needed)
            for i in needed:del moves[i]
            conflicted={index for pair in conflicts for face_id in pair for index in faces[face_id] if index in moves}
            relaxed_faces.update(conflicted)
            for index in conflicted:
                move=Vector([round(d*.58e6)*1e-6 for d in moves[index]])
                if move.length:moves[index]=move
                else:del moves[index]
        assert max((a-b).length for i,(a,b) in enumerate(zip(p,q[0])) if i in holding)<7e-7
        exposed=eye_area(q[-1])
        relative={k:exposed[k]/v if v else None for k,v in src.items()}
        crosses=sorted(intersections(q)-base_cross)
        oral={}
        for k,(d,rays) in mouth.items():
            updated=[q[-1].ray_cast(v,d,.24)[3] for v,e in rays]
            oral[k]={'rays':len(rays),'new_deep_mouth_openings':sum(a is None or a>b+.017 for a,(_,b) in zip(updated,rays)),
                     'maximum_depth_change_mm':max((abs(a-b)*1000 for a,(_,b) in zip(updated,rays) if a is not None),default=0.)}
        quality=triangle_quality(q[0],set(moves)) if moves else {'new_collapsed':0,'new_inverted':0}
        root_line={}
        for z in (1555,1570,1577,1582,1586,1592,1614,1621,1627,1636,1640,1646,1651,1655,1660):
            begin=Vector((0,-.235,z*.001));direction=Vector((0,1,0))
            a=origin.ray_cast(begin,direction,.4)[0];b=q[-1].ray_cast(begin,direction,.4)[0]
            if a is not None and b is not None:root_line[str(z)]=(b.y-a.y)*1000
        contour={}
        for z in (1550,1564,1578,1592,1606,1620):
            band=[i for i,x in enumerate(p) if abs(x.z-z*.001)<.0012 and x.y<-.016]
            if band:
                contour[z]={'width_mm_before':(max(p[i].x for i in band)-min(p[i].x for i in band))*1000,
                            'width_mm_after':(max(q[0][i].x for i in band)-min(q[0][i].x for i in band))*1000}
        row={'label':tag,'relaxation':conditioning,'edit_quality':quality,'central_nasal_root_delta_mm':root_line,
             'boundary_wet_margin_and_posterior_vertices_unchanged':len(set(holding)),
             'oral_closure_support_pins':sorted(held_oral),'lower_face_width_measurements':contour,'local_relaxation_vertices':sorted(relaxed_faces),'intersections_by_relaxation_pass':region_collisions,'eye_visibility_ratios':relative,'new_nonadjacent_triangle_overlaps':crosses,
             'exact_mouth_lattice':oral,'body_controls':len(moves),
             'world_eye_scales':bridge,'eye_world_matrices':{a:[list(r) for r in obj.matrix_world] for a,obj in optic_objects.items()}}
        if not crosses and not quality['new_inverted'] and not quality['new_collapsed'] and not any(p['new_deep_mouth_openings'] for p in oral.values()):
            row['fixed_renders']=[]
            for mode in ('clay','lookdev'):
                row['fixed_renders']+=bt.render_standard_views(scene,diagnostic_render_dir,tag if mode=='clay' else tag+'_material',
                    views=['face_front','face_side','face_three_quarter'],res=(480,600),samples=8,focus_boxes=focus,
                    use_gpu=True,mode=mode,verify_framing=True,comparison_bounds=frame)['renders']
            row['detail_renders']=[]
            all_details=dict(local_views)
            all_details['muzzle_three_quarter']={'target':[0.,-.076,1.584],'offset':[.142,-.279,.012],'lens':79.}
            all_details['eyes_three_quarter']={'target':[0,-.054,1.655], 'offset':[.145,-.265,.012], 'lens':78.}
            for mode in ('clay','lookdev'):
                row['detail_renders']+=bt.render_standard_views(scene,diagnostic_render_dir,tag+'_detail_'+mode,
                    views=list(all_details),res=(672,624),samples=12,focus_boxes=all_details,
                    use_gpu=True,mode=mode,verify_framing=True,comparison_bounds=frame)['renders']
            row['offsets_world_um']={i:[round(a*1e6) for a in v] for i,v in moves.items()}
        trials.append(row)
    with open(report_path,'x') as f:json.dump({'original_eye_meshes_centers_and_gaze_directions_preserved':True ,'variants':trials},f,separators=(',',':'))
finally:
    install_globes(1.)
    body.shape_key_remove(key)
    bpy.context.view_layer.update()
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'variants':len(trials)}))
