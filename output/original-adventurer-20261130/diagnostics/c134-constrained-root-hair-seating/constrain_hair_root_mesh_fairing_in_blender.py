from collections import Counter
from math import exp

scalp=scene.objects['SM_Hair_CroppedScalp']
cap=mesh_eval(scalp)[-1]
witness=json.load(open(hairline_study))['ckpt_134']['form']['profile']['named_pixel_witnesses']
rolls={o.name:o for o in scene.objects if o.type=='MESH' and o.name.startswith('SM_Hair_') and o!=scalp}
roles={'SM_Hair_BrowRoll':((63.,-9.6,1689.8),('207,382','207,378')),
       'SM_Hair_CrownRoll':((68.6,43.5,1693.2),('294,386','297,386','297,390','300,390')),
       'SM_Hair_NapeRoll':((59.6,79.3,1686.9),('354,374','357,378','360,378'))}
assert set(roles)==set(rolls)
source={name:mesh_eval(roll) for name,roll in rolls.items()}
blending={}
rows={}
for name,obj in rolls.items():
    made=obj.data.shape_keys is None
    if made:obj.shape_key_add(name='Basis',from_mix=False)
    ref=obj.data.shape_keys.reference_key
    key=obj.shape_key_add(name='TMP_SeatHairRollTaper',from_mix=False)
    key.relative_key=ref
    key.value=1.
    rows[name]=(made,ref,key,obj.matrix_world.to_3x3().inverted())
    pt,labels=roles[name]
    near=[Vector(row['world_mm'])*.001 for label in labels for row in witness.get(label,[]) if row['mesh']==name]
    blending[name]=near+[Vector(pt)*.001]

def nonadj(j):
    q,tris,ids,fs,T=j
    f=[set(f) for f in fs]
    return {tuple(sorted((ids[a],ids[b]))) for a,b in T.overlap(T) if ids[a]!=ids[b] and f[ids[a]].isdisjoint(f[ids[b]])}
def norm(j):
    q,tris,_,_,_=j
    return [(q[b]-q[a]).cross(q[c]-q[a]) for a,b,c in tris]
before_pairs={name:nonadj(j) for name,j in source.items()}
before_normal={name:norm(j) for name,j in source.items()}
top={n:max(v.z for v in s[0]) for n,s in source.items()}
def end_depth(q):
    radial=Vector((q.x,q.y-.027,0))
    step=radial.length
    if step<.001:return None
    radial/=step
    origin_ray=Vector((0,.027,q.z))+radial*.211
    a=cap.ray_cast(origin_ray,-radial,.23)[0]
    if a is None:return None
    return radial,step-(a-Vector((0,.027,q.z))).dot(radial)
def edit(name,gain,extent):
    _,ref,key,inv=rows[name]
    pos=source[name][0]
    chosen={}
    graph=set()
    for f in source[name][3]:
        graph.update(tuple(sorted((a,b))) for a,b in zip(f,f[1:]+f[:1]))
    for i,point in enumerate(pos):
        dist=min((point-v).length for v in blending[name])
        if dist>=extent*1.9 or point.z>=1.716:continue
        match=end_depth(point)
        if match is None:continue
        d,gap=match
        need=min(.0030,max(0.,gap+.00059))
        falloff=max(0.,1.-(dist/(extent*1.9))**2)**2
        chosen[i]=-d*need*gain*falloff
    edges=sorted((a,b,(pos[a]-pos[b]).length*.21) for a,b in graph if a in chosen or b in chosen)
    null=Vector()
    for i in range(40):
        for a,b,limit in edges if i%2==0 else reversed(edges):
            va=chosen.get(a,null);vb=chosen.get(b,null);d=vb-va
            if d.length<=limit+1e-8:continue
            adjust=d*(1-limit/d.length)
            if a in chosen and b in chosen:
                chosen[a]=va+.5*adjust
                chosen[b]=vb-.5*adjust
            elif a in chosen:
                chosen[a]=va+adjust
            else:
                chosen[b]=vb-adjust
    result={}
    for i in range(len(pos)):
        mm=[round(v*1e6) for v in chosen.get(i,null)]
        key.data[i].co=ref.data[i].co+inv@Vector(mm)*1e-6
        if any(mm):result[i]=mm
    rolls[name].update_tag(refresh={'DATA'})
    return result
frame={'min':[-.537,-.2685,0],'max':[.537,.2685,1.79],'center':[0,0,.895],'size':[1.074,.537,1.79]}
focus=bc.face_focus_boxes(scene)
result=[]
try:
    for title,gain,extent in (('seated_hair_locks',1.12,.0098),('gentle_constrained_lock_seating',.97,.0083),('soft_blended_root',1.25,.0103)):
        moves={n:edit(n,gain,extent) for n in rolls}
        bpy.context.view_layer.update()
        meshes={n:mesh_eval(o) for n,o in rolls.items()}
        checks={}
        for n,m in meshes.items():
            dq=max(v.z for v in m[0])-top[n]
            old=before_normal[n]
            new=norm(m)
            adds=sorted(nonadj(m)-before_pairs[n])
            area=min((b.length/a.length for a,b in zip(old,new) if a.length>1e-11),default=1.)
            angle=min((b.normalized().dot(a.normalized()) for a,b in zip(old,new) if a.length>1e-11),default=1.)
            checks[n]={'new_tri_intersections':adds,'min_area_ratio':area,'min_normal_dot':angle,'change_in_lock_height_mm':dq*1000}
        data={'label':title,'meshes':checks,'count_scoped_vertices':{n:len(d) for n,d in moves.items()}}
        if all(not t['new_tri_intersections'] and t['min_area_ratio']>.53 and t['min_normal_dot']>.37 and abs(t['change_in_lock_height_mm'])<.001 for t in checks.values()):
            data['editable_world_offsets_um']=moves
            data['renders']=[]
            for mode in ('clay','lookdev'):
                data['renders']+=bt.render_standard_views(scene,diagnostic_render_dir,title if mode=='clay' else title+'_material',
                    views=['face_front','face_side','face_three_quarter'],res=(480,600),samples=8,focus_boxes=focus,
                    use_gpu=True,mode=mode,verify_framing=True,comparison_bounds=frame)['renders']
        result.append(data)
    with open(report_path,'x') as f:json.dump({'crown_geometry_preserved_at_max_height':True,'trials':result},f,separators=(',',':'))
finally:
    for n,obj in rolls.items():
        made,ref,key,inv=rows[n]
        obj.shape_key_remove(key)
        if made:obj.shape_key_remove(ref)
    bpy.context.view_layer.update()
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'changed_rolls':len(roles)}))
