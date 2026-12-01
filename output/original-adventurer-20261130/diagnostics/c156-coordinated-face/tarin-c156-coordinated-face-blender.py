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
        first=old_start+832*(sign<0)
        globe=globes[side][-1]
        for column in range(64):
            ids=[remap[i] for i in range(first+13*column,first+13*column+13)]
            row=[p[i].copy() for i in ids]
            wet=row[7]
            a=(sign*wet.x-.03192)/.01293
            b=(wet.z-1.65489-.00077*a)/.005
            phi=atan2(b,a)
            side_arc,vertical=cos(phi),sin(phi)
            lower=max(0.,-vertical)
            upper=max(0.,vertical)
            medial=max(0.,-side_arc)**3.4
            lateral=max(0.,side_arc)**3.4
            rim_relief=.64*lower+.36*upper
            # Rebuild the contour from the real globe outward. The dry lid
            # banks lead into short, distinct junctions at both corners.
            dx=sign*lids*(.47*medial-.18*lateral)
            dz=lids*(.15*lower-.09*upper-.33*medial+.10*lateral)
            wet_target=wet+Vector((dx,0.,dz))*.001
            hit=front(globe,wet_target)
            if hit is not None: wet_target.y=hit-.000078
            dy=(wet_target.y-wet.y)*1000
            tangent=Vector((row[5].x-wet.x,0.,row[5].z-wet.z)).normalized()
            sweep=(0.,0.,.07,.14,.26,.56,.90,1.,1.,.19,0.,0.,0.)
            outline=(0.,0.,.04,.12,.20,.28,.34,0.,0.,0.,0.,0.,0.)
            thickness=(0.,0.,2.80,2.06,2.24,1.86,1.40,0.,0.,0.,0.,0.,0.)
            arm=(0.,0.,.17,.54,.79,.93,.93,0.,0.,0.,0.,0.,0.)
            for rail in range(1,10):
                v=row[rail]+Vector((dx,dy,dz))*sweep[rail]*.001
                v+=tangent*outline[rail]*lids*.001*(.60+.4*lower)*(1-.42*medial)
                if arm[rail]:
                    depth=(thickness[rail]*(1.-.21*medial-.18*lateral)+.15*lower)
                    target=wet_target.y-depth*.001
                    strength=min(.97,arm[rail]*lids*(.71+.27*rim_relief))
                    v.y+=(target-v.y)*strength
                seated=front(globe,v)
                if seated is not None:
                    if rail==7:v.y=seated-.000078
                    elif rail==8:v.y=seated+.00088
                    elif rail<=6:v.y=min(v.y,seated-(.00038 if rail>=5 else .00055))
                q=[round(c*1e6) for c in v-row[rail]]
                if any(q):controls[ids[rail]]=Vector(q)*1e-6

    for i,q in enumerate(p):
        if i in rings:continue
        x,y,z=q*1000
        u=abs(x)
        if not(1553.<z<1673. and -112.<y<-20. and u<64.):continue
        anterior=smooth((-y-29.)/24.)
        # Keep the alar floor broad while carrying the root through a
        # shallow upper bridge and blending its junction into the tip.
        x_mid=1.-smooth((u-2.6)/10.7)
        x_root=1.-smooth((u-3.2)/8.1)
        nasal=bridge_shape*(-3.26*bell(z,1650.3,6.6)*x_root
            -1.92*bell(z,1637.9,6.0)*x_mid
            +1.58*bell(z,1621.1,4.78)*bell(u,0.,4.9))
        shield=1.-bell(z,1582.35,1.25)
        area=(1.-smooth((u-13.8)/9.2))*shield
        upper_lip=2.12*bell(z,1587.1,3.13)*bell(u,0.,4.85)-1.32*bell(z,1586.45,2.5)*bell(u,6.7,3.0)
        philtrum=.89*bell(z,1593.,3.83)*bell(u,0.,2.33)-.58*bell(z,1591.4,4.50)*bell(u,5.75,2.96)
        low_lip=.62*bell(z,1577.42,2.44)*bell(u,0.,4.8)-.85*bell(z,1577.7,2.05)*bell(u,10.3,3.52)
        labiomental=-2.32*bell(z,1568.7,3.65)*bell(u,6.,12.8)
        contour=29.+.28*(z-1597.)
        cheek=jaw*(2.92*bell(u,contour+10.,6.7)*bell(z,1612.6,9.5)
                  -1.65*bell(u,contour,6.1)*bell(z,1599.,10.2)
                  +1.18*bell(u,47.2,6.7)*bell(z,1575.,8.9))
        chin_mask=smooth((z-1553.)/8.1)
        upper_fade=smooth((1645-z)/10.)
        dx=-jaw*.91*bell(u,49.,6.4)*bell(z,1581.,8.7)*chin_mask*anterior*(1. if x>=0 else -1.)
        dy=anterior*(nasal+muzzle*area*(upper_lip+philtrum+low_lip)+muzzle*chin_mask*labiomental+upper_fade*cheek)
        dz=anterior*muzzle*.44*bell(z,1586.5,2.4)*bell(u,6.1,2.85)*area
        k=[round(1000*f) for f in (dx,dy,dz)]
        if any(k):controls[i]=Vector(k)*1e-6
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
        ('saved_checkpoint_156_face',0.,0.,0.,0.),
        ('coordinated_shallow_bridge_and_joined_lids',.91,.91,.90,.91),
        ('defined_orbital_rim_and_muzzle_planes',1.13,1.17,1.13,1.12)):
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
