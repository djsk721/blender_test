from pathlib import Path
from statistics import mean
from math import hypot

assert len(p)==13102
globes={name:mesh_eval(scene.objects['SM_Eye_Seated_'+name]) for name in ('L','R')}

def pick(source,label):
    rows=json.load(open(source))['ckpt_143']['form']['variants']
    chosen=next(row for row in rows if row['label']==label)
    assert chosen['fixed_renders'] and not chosen['new_nonadjacent_triangle_overlaps']
    assert not any(s['new_deep_mouth_openings'] for s in chosen['exact_mouth_lattice'].values())
    return chosen,{int(i):Vector(v)*1e-6 for i,v in chosen['offsets_world_um'].items()}

eye_points,eyes=pick(eyes_source,eye_variant)
chin_points,chin=pick(chin_source,chin_variant)
assert not eyes.keys()&chin.keys()
controls={**eyes,**chin}

def quality(coords):
    pointsets={tuple(t) for t in tri if set(t)&controls.keys()}
    area=[]
    winding=[]
    degenerate=inverted=0
    for i,j,k in sorted(pointsets):
        before=(p[j]-p[i]).cross(p[k]-p[i])
        after=(coords[j]-coords[i]).cross(coords[k]-coords[i])
        if before.length<2e-12:continue
        area.append(after.length/before.length)
        if after.length<2e-12:
            degenerate+=1
        else:
            dot=before.normalized().dot(after.normalized())
            winding.append(dot)
            inverted+=int(dot<=0.)
    return {'matched_triangles':len(area),'new_degenerate':degenerate,'new_inverted':inverted,
            'minimum_area_ratio':min(area),'minimum_normal_dot':min(winding)}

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
    for tag,moves in [('rebuilt_eye_openings_and_square_chin',controls)]:
        for i,q in enumerate(basis.data):key.data[i].co=q.co+inv@moves.get(i,Vector())
        body.update_tag(refresh={'DATA'})
        bpy.context.view_layer.update()
        q=mesh_eval(body)
        exposed=eye_area(q[-1])
        relative={k:exposed[k]/v if v else None for k,v in src.items()}
        crosses=sorted(intersections(q)-base_cross)
        oral={}
        for k,(d,rays) in mouth.items():
            updated=[q[-1].ray_cast(v,d,.24)[3] for v,e in rays]
            oral[k]={'rays':len(rays),'new_deep_mouth_openings':sum(a is None or a>b+.017 for a,(_,b) in zip(updated,rays)),
                     'maximum_depth_change_mm':max((abs(a-b)*1000 for a,(_,b) in zip(updated,rays) if a is not None),default=0.)}
        stations={}
        for x,z in ((0,1.538),(0,1.554),(.013,1.554),(.018,1.554),(.024,1.554),(0,1.576),(0,1.582),(.018,1.542),(0,1.565)):
            start=Vector((x,-.235,z));direction=Vector((0,1,0))
            before=origin.ray_cast(start,direction,.4)[0]
            after=q[-1].ray_cast(start,direction,.4)[0]
            if before is not None and after is not None:stations[str(x)+'/'+str(z)]=[before.y*1000,after.y*1000,(after.y-before.y)*1000]
        shape_quality=quality(q[0])
        row={'label':tag,'edited_triangle_quality':shape_quality,'nose_to_lower_face_world_stations_mm':stations,
             'eye_visibility_ratios':relative,'new_nonadjacent_triangle_overlaps':crosses,
             'exact_mouth_lattice':oral,'body_controls':len(moves)}
        if not crosses and not shape_quality['new_inverted'] and not shape_quality['new_degenerate'] and not any(r['new_deep_mouth_openings'] for r in oral.values()) and min(v for v in relative.values() if v)> .78:
            row['fixed_renders']=[]
            for mode in ('clay','lookdev'):
                row['fixed_renders']+=bt.render_standard_views(scene,diagnostic_render_dir,tag if mode=='clay' else tag+'_material',
                    views=['face_front','face_side','face_three_quarter'],res=(480,600),samples=8,focus_boxes=focus,
                    use_gpu=True,mode=mode,verify_framing=True,comparison_bounds=frame)['renders']
            row['offsets_world_um']={i:[round(a*1e6) for a in v] for i,v in moves.items()}
        trials.append(row)
    with open(report_path,'x') as f:json.dump({'original_eyes_preserved':True,'eye_variant':eye_variant,'chin_variant':chin_variant,'eye_sections_mm':eye_points['section_mm'],'variants':trials},f,separators=(',',':'))
finally:
    body.shape_key_remove(key)
    bpy.context.view_layer.update()
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'variants':len(trials)}))
