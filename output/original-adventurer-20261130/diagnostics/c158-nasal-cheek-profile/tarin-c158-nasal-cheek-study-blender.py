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

rings={remap[i] for i in range(old_start,old_start+1664)}

def bell(a,center,width):
    return exp(-.5*((a-center)/width)**2)

local_views={
    'muzzle_front':{'target':[0.,-.076,1.584],'offset':[0.,-.298,.009],'lens':79.},
    'muzzle_three_quarter':{'target':[0.,-.076,1.584],'offset':[.142,-.279,.012],'lens':79.},
    'muzzle_profile':{'target':[0.,-.076,1.584],'offset':[.303,-.009,.011],'lens':79.},
}

def draft(lids,bridge_shape,muzzle,jaw):
    controls={}
    if not lids:return controls
    for side,sign in (('L',1),('R',-1)):
        globe=globes[side][-1]
        offset=old_start+832*(sign<0)
        for column in range(64):
            ids=[remap[offset+13*column+lane] for lane in range(13)]
            row=[p[i].copy() for i in ids]
            wet=row[7]
            a=(sign*wet.x-.03192)/.01293
            b=(wet.z-1.65489-.00077*a)/.005
            phi=atan2(b,a)
            corner=abs(cos(phi))
            lower=max(0.,-sin(phi))
            strength=lids*(smooth((lower-.14)/.59)*(.82+.18*max(0.,cos(phi))))
            if not strength:continue
            # Use the actual radial distances through the soft tissue. Preserve
            # the wet margin and make the return meet the tangent of the cheek.
            length=[hypot(v.x-wet.x,v.z-wet.z) for v in row]
            span=length[1]
            if not span:continue
            dcheek=(row[0].y-row[1].y)/max(.0004,length[0]-span)
            dcheek=max(-.6,min(.65,dcheek))
            for lane in range(2,7):
                f=max(0.,min(1.,length[lane]/span))
                h00=2*f**3-3*f**2+1;h01=1-h00
                h10=f**3-2*f**2+f;h11=f**3-f**2
                outward_initial_slope=-.70-.10*lower
                target=h00*wet.y+h01*row[1].y+span*(h10*outward_initial_slope+h11*dcheek)
                target-=.00074*bell(f,.28,.175)*smooth(f/.16)*smooth((1-f)/.29)*(1.-.6*corner)
                v=row[lane].copy()
                v.y+=(target-v.y)*strength
                eye=front(globe,v)
                if eye is not None:
                    v.y=min(v.y,eye-(.00053 if lane>=5 else .00085))
                q=[round(d*1e6) for d in v-row[lane]]
                if any(q):controls[ids[lane]]=Vector(q)*1e-6
    for i,q in enumerate(p):
        if i in rings:continue
        x,y,z=q*1000
        u=abs(x)
        if not(1543.<z<1615. and -105.<y<-28. and u<66.):continue
        anterior=smooth((-y-32.)/26.)
        # Extend the lower-lip roll into the groove with a wider, continuous
        # transition to the chin pad. The neutral lip seam stays pinned.
        below=1.-smooth((z-1577.9)/4.4)
        central=1.-smooth((u-10.)/14.5)
        fill=-3.05*bell(z,1568.3,5.13)*bell(u,4.6,12.5)
        reduce_concentrated_roll=1.45*bell(z,1576.25,2.75)*bell(u,2.8,8.85)
        ease_chin=.85*bell(z,1557.15,3.60)*bell(u,0.,10.2)
        corner=smooth((u-16.4)/6.)*smooth((29.0-u)/5.)
        corner_ledge=bridge_shape*.86*corner*bell(z,1582.8,4.25)
        chin_mask=smooth((z-1543.)/12.)
        taper=jaw*(-1.74*bell(z,1562.7,8.2)*bell(u,43.1,8.25)
                   +.63*bell(z,1584.0,7.7)*bell(u,47.7,5.7))*anterior*chin_mask
        dy=anterior*(muzzle*below*central*(fill+reduce_concentrated_roll+ease_chin)+corner_ledge)
        dz=anterior*muzzle*.40*bell(z,1575.25,2.64)*bell(u,7.7,5.9)*below
        offset=[round(1000*d) for d in (taper*(1. if x>=0 else -1.),dy,dz)]
        if any(offset):controls[i]=Vector(offset)*1e-6
    return controls

from bisect import bisect_right

nose_curve=((1610.,-79.4),(1614.,-82.1),(1618.,-84.0),(1622.,-84.6),(1626.,-86.9),
            (1630.,-89.5),(1634.,-91.2),(1638.,-91.7),(1642.,-91.4),(1646.,-89.8),
            (1650.,-87.8),(1654.,-85.1),(1658.,-82.3),(1662.,-79.6),(1666.,-77.2),
            (1670.,-75.6),(1673.,-75.3))
knots=[z for z,y in nose_curve]

def profile(z):
    i=max(0,min(len(knots)-2,bisect_right(knots,z)-1))
    z0,y0=nose_curve[i]
    z1,y1=nose_curve[i+1]
    xp,yp=nose_curve[max(0,i-1)]
    xn,yn=nose_curve[min(len(knots)-1,i+2)]
    m0=(y1-yp)/(z1-xp)
    m1=(yn-y0)/(xn-z0)
    t=min(1.,max(0.,(z-z0)/(z1-z0)))
    return ((2*t**3-3*t**2+1)*y0+(-2*t**3+3*t**2)*y1
            +(t**3-2*t**2+t)*(z1-z0)*m0+(t**3-t**2)*(z1-z0)*m1)

source_front={}
for i in range(16100,16731):
    hit=front(origin,Vector((0.,0.,i*1e-4)))
    if hit is not None:source_front[i]=hit*1000
assert 16500 in source_front and 16650 in source_front
base_draft=draft

def draft(lids,bridge_shape,muzzle,jaw):
    if not bridge_shape:return {}
    controls=base_draft(lids,.63,muzzle,jaw)
    for i,q in enumerate(p):
        if i in rings:continue
        x,y,z=q*1000
        u=abs(x)
        if not(1556.<z<1673. and -114.<y<-33. and u<53.):continue
        actual=front(origin,q)
        if actual is None or abs(q.y-actual)>.0046:continue
        skin=smooth((4.6-abs(y-actual*1000))/3.7)
        nose_dy=columella=0.
        if 1610.<z<1673. and u<16.5:
            sample=source_front.get(round(z*10))
            if sample is not None:
                end=smooth((z-1610.)/6.)*smooth((1673.-z)/6.)
                outer=6.7+2.*bell(z,1634.,11.)
                midline=1.-smooth((u-2.9)/outer)
                nose_dy=bridge_shape*skin*end*midline*(profile(z)-sample)
                columella=bridge_shape*skin*1.45*bell(z,1613.5,3.8)*bell(u,1.2,3.1)*smooth((z-1609.)/6.)
        tone=smooth((-y-38.)/17.)
        roll=(1.-smooth((z-1638.)/4.))*(1.-smooth((1593.-z)/7.))
        # Fill the abrupt trough from orbital floor to mouth. The cheek turn
        # remains defined by the lateral bone and a broad, low relief plane.
        shallow_cheek=-2.70*bell(u,32.8,9.4)*bell(z,1620.8,12.4)*roll
        nose_cheek_join=-.93*bell(u,20.3,6.3)*bell(z,1627.0,7.2)*roll
        cheek_to_mouth=-1.20*bell(u,22.4,5.7)*bell(z,1596.3,6.8)*roll
        safe=1.-bell(z,1582.27,1.18)
        cupid=.58*bell(u,0.,2.1)*bell(z,1586.0,1.55)-1.35*bell(u,6.15,3.05)*bell(z,1585.6,2.1)
        sculpt_lip=bridge_shape*skin*tone*cupid*safe*(1.-smooth((u-13)/5.))
        cheek=bridge_shape*skin*tone*(shallow_cheek+nose_cheek_join+cheek_to_mouth)
        q=controls.get(i,Vector())+Vector((0.,nose_dy+cheek+sculpt_lip,columella))*.001
        pick=[round(t*1e6) for t in q]
        if any(pick):controls[i]=Vector(pick)*1e-6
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
        ('saved_checkpoint_158_face',0.,0.,0.,0.),
        ('continuous_dorsum_and_filled_cheek_transition',.74,.74,.78,.77),
        ('defined_nasal_contour_with_suborbital_support',.87,1.08,1.02,.89)):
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
             'exact_mouth_lattice':oral,'body_controls':len(moves)}
        if not crosses and not quality['new_inverted'] and not quality['new_collapsed'] and not any(p['new_deep_mouth_openings'] for p in oral.values()):
            row['fixed_renders']=[]
            for mode in ('clay','lookdev'):
                row['fixed_renders']+=bt.render_standard_views(scene,diagnostic_render_dir,tag if mode=='clay' else tag+'_material',
                    views=['face_front','face_side','face_three_quarter'],res=(480,600),samples=8,focus_boxes=focus,
                    use_gpu=True,mode=mode,verify_framing=True,comparison_bounds=frame)['renders']
            row['detail_renders']=[]
            all_details=dict(local_views)
            all_details['nasal_profile']={'target':[0,-.075,1.635], 'offset':[.325,-.008,.015], 'lens':78.}
            all_details['eyes_three_quarter']={'target':[0,-.054,1.655], 'offset':[.145,-.265,.012], 'lens':78.}
            for mode in ('clay','lookdev'):
                row['detail_renders']+=bt.render_standard_views(scene,diagnostic_render_dir,tag+'_detail_'+mode,
                    views=list(all_details),res=(672,624),samples=12,focus_boxes=all_details,
                    use_gpu=True,mode=mode,verify_framing=True,comparison_bounds=frame)['renders']
            row['offsets_world_um']={i:[round(a*1e6) for a in v] for i,v in moves.items()}
        trials.append(row)
    with open(report_path,'x') as f:json.dump({'original_eye_transform_mesh_and_gaze_preserved':True,'variants':trials},f,separators=(',',':'))
finally:
    body.shape_key_remove(key)
    bpy.context.view_layer.update()
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'variants':len(trials)}))
