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
    'nose_three_quarter':{'target':[0.,-.079,1.637],'offset':[.173,-.261,.014],'lens':83.},
    'nose_profile':{'target':[0.,-.084,1.640],'offset':[.312,-.012,.007],'lens':83.},
    'eyes_far_quarter':{'target':[0.,-.053,1.655],'offset':[-.178,-.231,.008],'lens':78.},
    'muzzle_front':{'target':[0.,-.076,1.584],'offset':[0.,-.298,.009],'lens':79.},
    'muzzle_three_quarter':{'target':[0.,-.076,1.584],'offset':[.142,-.279,.012],'lens':79.},
    'muzzle_profile':{'target':[0.,-.076,1.584],'offset':[.303,-.009,.011],'lens':79.},
}

from collections import defaultdict, deque
from hashlib import sha256
from struct import pack

adjacency = defaultdict(set)
for face in faces:
    for one, two in zip(face, (*face[1:], face[0])):
        adjacency[one].add(two)
        adjacency[two].add(one)

def native_digest():
    digest = sha256()
    mesh = body.data
    for vertex in mesh.vertices:
        digest.update(pack('<Ifff', vertex.index, *vertex.co))
        for group in vertex.groups:
            digest.update(pack('<IIf', vertex.index, group.group, group.weight))
    for face in mesh.polygons:
        digest.update(pack('<II', face.material_index, len(face.vertices)))
        digest.update(pack('<' + 'I'*len(face.vertices), *face.vertices))
    for layer in mesh.uv_layers:
        for record in layer.uv:
            digest.update(pack('<ff', *record.vector))
    for material in mesh.materials:
        digest.update((material.name if material else '').encode()+b'\0')
    return digest.hexdigest()

def optical_digest():
    return {side: {
        'native': bc.evaluated_mesh_fingerprint(scene.objects['SM_Eye_Seated_'+side]),
        'world': [list(row) for row in scene.objects['SM_Eye_Seated_'+side].matrix_world],
    } for side in globes}

aperture_ids=set()
protected_dry=set()
orbital_rows={}
for side, sign in (('L',1), ('R',-1)):
    ring_base=old_start+832*(sign<0)
    rows=[[remap[ring_base+13*column+rail] for rail in range(13)] for column in range(64)]
    orbital_rows[side]=rows
    for column, ids in enumerate(rows):
        wet=p[ids[7]]
        xnorm=(sign*wet.x-.03192)/.01293
        znorm=(wet.z-1.65489-.00077*xnorm)/.005
        aperture_ids.update(ids[7:])
        if abs(znorm)<.23 and abs(xnorm)>.78:
            aperture_ids.update(ids[3:7])
        # The right brow and its scar live above the dry outer rail.
        if sign<0:
            protected_dry.update(i for i in ids[:4] if p[i].z>1.6693)

shell={}
for i, v in enumerate(p):
    x,y,z=v
    if abs(x)<.070 and -.108<y<-.018 and 1.568<z<1.666:
        hit=front(origin,v)
        if hit is not None:
            weight=smooth((.0048-abs(y-hit))/.0039)
            if weight:
                shell[i]=weight
mouth_pins=set()
other_pins=set()
for i in shell:
    x,y,z=[q*1000 for q in p[i]]
    w=abs(x)
    seam=1582.30+.33*bell(w,3.4,3.4)-.36*bell(w,12,4.4)
    if (w<22.6 and abs(z-seam)<1.0) or (15.4<w<23.5 and abs(z-1582.05)<2.75):
        mouth_pins.add(i)
    if (w>5 and 1608<z<1628 and y<-71) or (w<15 and 1615<z<1627 and y<-86):
        other_pins.add(i)
    if x<0 and 18<w<46 and z>1667:
        other_pins.add(i)
hard_pins=aperture_ids|protected_dry|mouth_pins|other_pins
mesh_hash=native_digest()
optics_hash=optical_digest()

def rings_near_globe(points):
    result={}
    for side, rows in orbital_rows.items():
        tree=globes[side][-1]
        landmarks=[]
        for at, indices in enumerate(rows):
            upper=points[indices[7]].z>1.65489
            bands={}
            for j in (0,2,3,4,5,6,7,8,9):
                i=indices[j]
                nearest, normal, _, distance=tree.find_nearest(points[i])
                signed=(points[i]-nearest).dot(normal)
                bands[str(j)]={'vertex':i, 'world_mm':[round(v*1000,3) for v in points[i]],
                               'signed_nearest_globe_mm':round(signed*1000,3),
                               'distance_to_globe_mm':round(distance*1000,3)}
            landmarks.append({'column':at,'upper':upper,'bands':bands})
        result[side]=landmarks
    return result

atlas=json.loads(Path(component_path).read_text())['ckpt_169']['form']
seats={
    (8652,8653), (8649,8650), (10308,10326), (9487,9488), (9490,9491),
}
fixed_bottom={8907,9746}
fixed_top={8817,9656,10327}
seat_anchors=set().union(*[set(pair) for pair in seats])
assert seat_anchors<=set(int(i) for i in atlas['source_vertex_positions_mm'])
assert all(abs(p[lo].x-p[hi].x)<.00029 for lo,hi in seats)
assert all(p[lo].y>p[hi].y for lo,hi in seats)

def draft(closure, side_mix, inner_weight, sculpt):
    if not closure:
        return {},{}
    edits={}
    region={}
    untouched=protected_dry|other_pins
    for lower,upper in sorted(seats):
        gap_top=p[upper]
        gap_bottom=p[lower]
        target=gap_bottom.lerp(gap_top,side_mix)
        for seat,side in ((lower,-1),(upper,1)):
            dest=target+Vector((0.,0.,side*.000001))
            edits[seat]=(dest-p[seat])*closure
            region[seat]='measured_lip_contact'
    # Ease the displacement into the already connected cavity behind
    # the two lips, leaving the anterior sculpt and side corners fixed.
    near_contact={}
    for control,move in edits.items():
        for i in adjacency[control]:
            if i in seat_anchors or i in fixed_top or i in fixed_bottom or i in untouched:
                continue
            q=p[i]
            if not(-.078<q.y<-.057 and 1.5808<q.z<1.5843 and abs(q.x)<.009):
                continue
            influence=smooth((.006-(q-p[control]).length)/.005)*inner_weight
            if influence>.01:
                near_contact.setdefault(i,[]).append(move*influence)
    for i,coll in near_contact.items():
        edits[i]=sum(coll,Vector())/len(coll)
        region[i]='local_oral_return'
    if sculpt:
        sections=((8907,9233,8817,9218,8649,8650),(10307,10306,10327,10328,10308,10326),
                  (9746,10072,9656,10057,9487,9488))
        for j,(lower,flank,upper,upper_flank,seal_lower,seal_upper) in enumerate(sections):
            join=(p[seal_lower]+edits[seal_lower]+p[seal_upper]+edits[seal_upper])*.5
            upper_reach=1.46+.20*(j!=1)
            sequence=((upper,2.26,upper_reach), (upper_flank,4.65,.64),
                      (lower,-3.16,1.99), (flank,-6.65,.90))
            for i,height,reach in sequence:
                t=Vector((p[i].x,join.y-reach*.001,join.z+height*.001))
                edits[i]=(t-p[i])*sculpt
                region[i]='registered_dry_lip_sections'
    out={}
    for i,offset in edits.items():
        value=Vector([round(v*1e6) for v in offset])*1e-6
        if value.length>=2e-6:
            out[i]=value
    return out,region

def closure_metrics(tree):
    report={}
    for camera,delta in [('front',0.),('right',.25),('left',-.25)]:
        direction=Vector((delta,1.,0.)).normalized()
        total=0
        gaps=[]
        for xi in range(-135,136):
            for zi in range(158090,158410,5):
                intended=Vector((xi*.00010,-.077,zi*1e-5))
                contact=tree.ray_cast(intended-direction*.145,direction,.240)[0]
                total+=1
                if contact is None or contact.y>-.044:
                    gaps.append((xi,zi))
        report[camera]={'rays':total,'deep_hit_or_miss_count':len(gaps),
                        'projected_gap_area_mm2':round(len(gaps)*.005,6),
                        'gap_x_mm':None if not gaps else [min(q[0] for q in gaps)*.10,max(q[0] for q in gaps)*.10]}
    return report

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
def locked_aperture_grids():
    grids={}
    for side, sign in (('L',1),('R',-1)):
        opt=globes[side][-1]
        center=Vector((sign*.032,-.055,1.6549))
        view_specs=[*focus.items(),('face_far_three_quarter',focus['face_three_quarter'])]
        for name,spec in view_specs:
            camera_offset=Vector(spec['offset'])
            if side=='R':
                camera_offset.x=-camera_offset.x
            if 'far' in name:
                camera_offset.x=-camera_offset.x
            camera=Vector(spec['target'])+camera_offset
            direction=-camera_offset.normalized()
            horizontal=direction.cross(Vector((0,0,1))).normalized()
            vertical=horizontal.cross(direction)
            valid={}
            exposed=set()
            for i in range(-61,62):
                for j in range(-36,37):
                    ray=(center-camera+(horizontal*i+vertical*j)*.00035).normalized()
                    depth=opt.ray_cast(camera,ray,1.4)[3]
                    if depth is None:
                        continue
                    skin=origin.ray_cast(camera,ray,1.4)
                    is_exposed=skin[3] is None or depth+.000020<skin[3]
                    valid[(i,j)]=(ray,depth,skin[2])
                    if is_exposed:
                        exposed.add((i,j))
            grids[side+'/'+name]=(camera,valid,exposed)
    return grids

def full_pixel_neighborhood(pixel):
    x,y=pixel
    return {(x+i,y+j) for i in (-1,0,1) for j in (-1,0,1)}

def evaluate_aperture(grids,candidate,moves):
    evidence={}
    implicated=set()
    for label,(camera,rays,baseline) in grids.items():
        exposed=set()
        form_hits={}
        for pixel,(ray,eyeball,before_hit) in rays.items():
            now=candidate[-1].ray_cast(camera,ray,1.4)
            if now[3] is None or eyeball+.000020<now[3]:
                exposed.add(pixel)
            form_hits[pixel]=now[2]
        lost=baseline-exposed
        gained=exposed-baseline
        deep_losses={g for g in lost if full_pixel_neighborhood(g)<=baseline}
        deep_gains={g for g in gained if not full_pixel_neighborhood(g)&baseline}
        for pixel in deep_losses|deep_gains:
            before=rays[pixel][2]
            now=form_hits[pixel]
            if before is not None:
                implicated.update(n for n in tri[before] if n in moves)
            if now is not None:
                implicated.update(n for n in candidate[1][now] if n in moves)
        evidence[label]={'baseline_exposed_rays':len(baseline),'candidate_exposed_rays':len(exposed),
           'total_lost_rays':len(lost),'total_gained_rays':len(gained),'lost_beyond_one_sample_fringe':len(deep_losses),
           'gained_beyond_one_sample_fringe':len(deep_gains)}
    return evidence, implicated

grids=locked_aperture_grids()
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
        ('saved_checkpoint_169_face',0.,0.,0.,0.),
        ('near_exact_contact_plane_49',1.,.49,.29,.62),
        ('near_exact_contact_plane_48',1.,.48,.29,.62),
        ('near_exact_contact_plane_50',1.,.50,.29,.62),
        ('near_exact_contact_plane_47',1.,.47,.29,.62),
        ('near_exact_contact_plane_51',1.,.51,.29,.62),
        ('near_exact_contact_plane_46',1.,.46,.29,.62),
        ('near_exact_contact_plane_52',1.,.52,.29,.62),
        ('near_exact_contact_plane_454',1.,.454,.29,.62),
        ('near_exact_contact_plane_535',1.,.535,.29,.62)):
        moves,regions=draft(lids,bridge,muzzle,jaw)
        conditioning=relax_marginal_triangles(moves)
        held_oral=set()
        held=[remap[old_start+side*832+13*col+j] for side in range(2) for col in range(64) for j in (7,8,9,10,11,12)]
        holding=set(held)|protected_dry|other_pins
        assert not (holding & moves.keys())
        region_collisions=[]
        aperture_relaxation=[]
        aperture_controls=set()
        repeated_conditioning=[]
        relaxed_faces=set()
        for attempt in range(21):
            if attempt:
                repeated_conditioning.append(relax_marginal_triangles(moves))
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
            aperture, apertures_to_fair=evaluate_aperture(grids,q,moves)
            aperture_relaxation.append(sum(row['gained_beyond_one_sample_fringe']+row['lost_beyond_one_sample_fringe']
                                         for row in aperture.values()))
            aperture_controls.update(apertures_to_fair)
            if (not conflicts and not apertures_to_fair) or attempt==20:break
            held_oral.update(needed)
            # Keep candidate contact pairs together for actual full-aperture
            # diagnosis, but retain the original no-new-openings render gate.
            conflicted={index for pair in conflicts for face_id in pair for index in faces[face_id] if index in moves}
            conflicted.update(apertures_to_fair & moves.keys())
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
                     'maximum_depth_change_mm':max((abs(a-b)*1000 for a,(_,b) in zip(updated,rays) if a is not None),default=0.),
                     'failed_exact_rays':[{'point_m':list(point),'direction':list(d),'before':b,'after':a,
                                           'source_triangle':origin.ray_cast(point,d,.24)[2],
                                           'source_hit_m':list(point+d*b)}
                                          for a,(point,b) in zip(updated,rays) if a is None or a>b+.017][:16]}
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
        sections=rings_near_globe(q[0])
        if not moves:
            sections_before=sections
        new_penetrations=[]
        for side,samples in sections.items():
            for sample, reference in zip(samples, sections_before[side],strict=True):
                for j in ('2','3','4','5','6'):
                    b=reference['bands'][j]['signed_nearest_globe_mm']
                    a=sample['bands'][j]['signed_nearest_globe_mm']
                    if a<min(-.035,b-.035):
                        new_penetrations.append([side,sample['column'],j,b,a])
        assert mesh_hash==native_digest() and optics_hash==optical_digest()
        assert len(p)==len(q[0])==13102 and q[3]==faces and len(faces)==14398
        row={'label':tag,'absolute_oral_aperture':closure_metrics(q[-1]),'tested_contact_pairs_retained':True,'locked_aperture_sample_pitch_mm':.35,'aperture_mask':aperture,
             'aperture_mismatch_by_pass':aperture_relaxation,'aperture_conditioned_indices':sorted(aperture_controls),'post_aperture_triangle_conditioning':repeated_conditioning, 'max_displacement_mm':1000*max((n.length for n in moves.values()),default=0.),
             'region_max_displacement_mm':{region:1000*max((v.length for i,v in moves.items()
              if regions[i]==region),default=0.) for region in sorted(set(regions.values()))},
             'pinned_aperture_mouth_nostril_and_right_brow_vertex_ids':sorted(holding),
             'orbital_sections':sections,'new_dry_lid_globe_penetrations':new_penetrations,'relaxation':conditioning,'edit_quality':quality,'central_nasal_root_delta_mm':root_line,
             'boundary_wet_margin_and_posterior_vertices_unchanged':len(set(holding)),
             'oral_closure_support_pins':sorted(held_oral),'lower_face_width_measurements':contour,'local_relaxation_vertices':sorted(relaxed_faces),'intersections_by_relaxation_pass':region_collisions,'eye_visibility_ratios':relative,'new_nonadjacent_triangle_overlaps':crosses,
             'exact_mouth_lattice':oral,'body_controls':len(moves)}
        if not aperture_relaxation[-1] and not new_penetrations and not crosses and not quality['new_inverted'] and not quality['new_collapsed'] and not any(p['new_deep_mouth_openings'] for p in oral.values()):
            row['fixed_renders']=[]
            for mode in ('clay','lookdev'):
                row['fixed_renders']+=bt.render_standard_views(scene,diagnostic_render_dir,tag if mode=='clay' else tag+'_material',
                    views=['face_front','face_side','face_three_quarter'],res=(480,600),samples=8,focus_boxes=focus,
                    use_gpu=True,mode=mode,verify_framing=True,comparison_bounds=frame)['renders']
            row['detail_renders']=[]
            all_details=dict(local_views)
            all_details['eyes_three_quarter']={'target':[0,-.054,1.655], 'offset':[.145,-.265,.012], 'lens':78.}
            for mode in ('clay',):
                row['detail_renders']+=bt.render_standard_views(scene,diagnostic_render_dir,tag+'_detail_'+mode,
                    views=list(all_details),res=(672,624),samples=12,focus_boxes=all_details,
                    use_gpu=True,mode=mode,verify_framing=True,comparison_bounds=frame)['renders']
            row['offsets_world_um']={i:[round(a*1e6) for a in v] for i,v in moves.items()}
        trials.append(row)
        if moves and row.get('fixed_renders') and all(phase['projected_gap_area_mm2']<.0501 for phase in row['absolute_oral_aperture'].values()):
            break
    with open(report_path,'x') as f:json.dump({'original_eye_transform_mesh_and_gaze_preserved':True,'native_cage_uv_material_weights_digest':mesh_hash,'original_eye_signatures':optics_hash,'variants':trials},f,separators=(',',':'))
finally:
    body.shape_key_remove(key)
    bpy.context.view_layer.update()
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'variants':len(trials)}))
