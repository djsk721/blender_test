from pathlib import Path
from statistics import mean
from math import hypot

orig_layout=json.load(open(orbital_transfer))['mesh']['retained_source_vertex_ids']
ear_layout=json.load(open(ear_transfer))['ckpt_134']['form']['mesh']['retained_source_vertex_ids']
remap={j:i for i,j in enumerate(ear_layout)}
old_start=len(orig_layout)
assert len(p)==13102
D=json.load(open(prior_contour))['SM_BaseBody']
D={int(i):Vector(v)*1e-6 for i,v in next(iter(D.values())).items()}
globes={a:mesh_eval(scene.objects['SM_Eye_Seated_'+a]) for a in ('L','R')}
def gate(a):
    q=max(0.,min(1.,a))
    return q*q*(3.-2.*q)
def front(tree,q):
    point=tree.ray_cast(Vector((q.x,-.235,q.z)),Vector((0,1,0)),.3)[0]
    return point.y if point is not None else None
def draft(scale,crease,depth):
    offsets={}
    info={}
    holding=[]
    for side,s in (('L',1),('R',-1)):
        base=old_start+832*(s<0)
        wet=[];bands=[];rest=[]
        for k in range(64):
            ix=base+13*k
            ids=[remap[i] for i in range(ix,ix+13)]
            original=[p[i] for i in ids]
            anchor=original[6]
            lateral=(s*anchor.x-.032)/.01275
            lower=max(0.,min(1.,(1.655+.00065*lateral-anchor.z)/.00485))
            canthus=1.-gate((abs(lateral)-.63)/.33)
            w=lower**1.27*canthus
            if w<.012:
                holding.extend(ids)
                continue
            corrected=[]
            for j,(i,q) in enumerate(zip(ids,original)):
                offset=D.get(ix+j,Vector()).copy()*scale*w
                offset.y-=.00085*scale*w*(0,.12,.27,.42,.59,.73,.89,1,1,1,1,.98,.93)[j]
                offset.y+=.001*w*((0.,0,.18,.64,1.,.16,0,0,0,0,0,0,0)[j]*crease
                                  -(0.,0,0,0,.12,.76,.22,0,0,0,0,0,0)[j]*depth)
                point=q+offset
                if j in (7,8):
                    optical=front(globes[side][-1],point)
                    if optical is not None:
                        seated=optical+(-.000105 if j==7 else .00089)
                        weight=.72*w
                        point.y=(1.-weight)*point.y+weight*seated
                        if j==7 and w>.72:wet.append((point.y-optical)*1000)
                uv=tuple(round(a*1e6) for a in point-q)
                if any(uv):offsets[i]=Vector(uv)*1e-6
                corrected.append(point)
            if w>.72:
                bands.append(hypot(corrected[4].x-corrected[7].x,corrected[4].z-corrected[7].z)*1000)
                rest.append((corrected[3].y-corrected[5].y)*1000)
        info[side]={'visible_lid_to_wet_margin_width_mm':mean(bands),'under_eye_step_mm':mean(rest),'wet_rim_to_existing_globe_mm':mean(wet)}
    return offsets,info,holding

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
    for tag,scale,crease,depth in (('lower_lid_taper_and_unchanged_canthus',.94,.42,.41),
                                    ('simpler_round_lower_roll',1.06,.22,.29),
                                    ('defined_lower_to_cheek_blend',.83,.62,.52)):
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
        row={'label':tag,'canthus_and_upper_lid_unchanged_vertices':len(set(holding)),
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
