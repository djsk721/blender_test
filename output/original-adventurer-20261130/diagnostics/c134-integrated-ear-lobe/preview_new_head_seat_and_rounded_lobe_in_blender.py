from collections import Counter
from itertools import chain
from pathlib import Path
import numpy as np
from mathutils.geometry import delaunay_2d_cdt

disks=json.load(open(disk_file))['ckpt_134']['form']
master=body.data
assert len(p)==12353
original={name:scene.objects['SM_Ear_ConchaHelix_'+name] for name in ('L','R')}
form_original={name:mesh_eval(o) for name,o in original.items()}
baseline_faces=[set(f) for f in faces]
def first_overlap(T,ids,blocks):
    return {tuple(sorted((ids[a],ids[b]))) for a,b in T.overlap(T) if ids[a]!=ids[b] and blocks[ids[a]].isdisjoint(blocks[ids[b]])}
before=first_overlap(origin,tri_ids,baseline_faces)
focus=bc.face_focus_boxes(scene)
def links(ring):
    return zip(ring,ring[1:]+ring[:1])
def pair(a,b):
    return (a,b) if a<b else (b,a)
def inside(q,perimeter):
    x,y=q
    return bool(sum((a.y>y)!=(b.y>y) and x<a.x+(b.x-a.x)*(y-a.y)/(b.y-a.y) for a,b in links(perimeter))%2)
def segment_distance(point,a,b):
    d=b-a
    t=max(0.,min(1.,(point-a).dot(d)/d.length_squared))
    return (point-(a+t*d)).length
def evaluate_field(rim,max_rho,mod):
    samples=np.array([[p[i].y*1000,p[i].z*1000] for i in rim])
    center=samples.mean(axis=0)
    points=(samples-center)/14.
    depth=np.array([abs(p[i].x)*1000 for i in rim])
    def phi(dist):
        d=np.maximum(dist,1e-9)
        return d*d*np.log(d)
    radial=np.linalg.norm(points[:,None,:]-points[None,:,:],axis=2)
    pol=np.column_stack((np.ones(len(rim)),points))
    K=np.block([[phi(radial)+np.eye(len(rim))*max_rho,pol],[pol.T,np.zeros((3,3))]])
    w=np.linalg.solve(K,np.concatenate((depth,np.zeros(3))))
    def query(y,z):
        relative=(np.array((y,z))-center)/14.
        r=np.linalg.norm(points-relative,axis=1)
        return float(phi(r)@w[:len(rim)]+np.array((1,*relative))@w[-3:])+mod*max(0.,1.-np.linalg.norm(relative)/1.55)**2
    return query

def patch(side,plan,grid,mod):
    rim=plan['rim']
    border=[Vector((p[i].y*1000,p[i].z*1000)) for i in rim]
    loops=list(links(border))
    pts=border.copy()
    for iy in range(1+int((max(v.y for v in border)-min(v.y for v in border))/grid)):
        yy=min(v.y for v in border)+(iy+.44)*grid
        for ix in range(1+int((max(v.x for v in border)-min(v.x for v in border))/grid)):
            xx=min(v.x for v in border)+(ix+.35*(iy%2)+.23)*grid
            q=Vector((xx,yy))
            if inside(q,border) and min(segment_distance(q,a,b) for a,b in loops)>grid*.36:pts.append(q)
    boundary=list(links(list(range(len(rim)))))
    valid,_,cells,src,_,_=delaunay_2d_cdt(pts,boundary,[],0,1e-6,True)
    assert all(len(i)==1 for i in src) and len(pts)==len(valid)
    ids=[[src[i][0] for i in cell] for cell in cells if inside(sum((valid[i] for i in cell),Vector((0,0)))/len(cell),border)]
    assert all(len(i)==3 for i in ids)
    ec=Counter(pair(a,b) for f in ids for a,b in links(f))
    borders={pair(a,b) for a,b in boundary}
    assert all(ec[k]==1 for k in borders) and all(n==(1 if k in borders else 2) for k,n in ec.items())
    expected=1
    assert len(pts)-len(ec)+len(ids)==expected
    depth=evaluate_field(rim,.0015,mod)
    xyz=[p[i] for i in rim]+[Vector((side*depth(q.x,q.y),q.x,q.y))*.001 for q in pts[len(rim):]]
    border_edges={pair(a,b) for a,b in links(rim)}
    hole=set(plan['faces'])
    directed={pair(a,b):(b,a) for i,row in enumerate(faces) if i not in hole for a,b in links(row) if pair(a,b) in border_edges}
    choose=next((a,b) for f in ids for a,b in links(f) if pair(a,b) in borders)
    if (rim[choose[0]],rim[choose[1]])!=directed[pair(rim[choose[0]],rim[choose[1]])]:
        ids=[list(reversed(f)) for f in ids]
    assert all((rim[a],rim[b])==directed[pair(rim[a],rim[b])] for f in ids for a,b in links(f) if pair(a,b) in borders)
    normals=[(xyz[j]-xyz[i]).cross(xyz[k]-xyz[i]) for i,j,k in ids]
    return {'rim':rim,'points':xyz[len(rim):],'local_faces':ids,'area_min_mm2':min(n.length for n in normals)*5e5,
            'minimum_side_normal':min(n.normalized().x*side for n in normals),'cut':hole,'deleted':set(plan['removed_vertices'])}

def merge(left,right):
    regions=[left,right]
    kept=[j for j in range(len(p)) if j not in left['deleted']|right['deleted']]
    old_to_new={j:i for i,j in enumerate(kept)}
    evaluated=[p[j] for j in kept]
    payload_faces=[j for j in range(len(faces)) if j not in left['cut']|right['cut']]
    added=[]
    all_faces=[tuple(old_to_new[j] for j in faces[i]) for i in payload_faces]
    for a in regions:
        mapping=[old_to_new[j] for j in a['rim']]
        mapping+=list(range(len(evaluated),len(evaluated)+len(a['points'])))
        evaluated+=a['points']
        add=[tuple(mapping[j] for j in row) for row in a['local_faces']]
        all_faces+=add
        added+=add
    return kept,evaluated,payload_faces,all_faces,added

def preview_geometry(points,kept,fs,authored):
    m=bpy.data.meshes.new('TMP_SculptedEarSeat')
    inv=body.matrix_world.inverted()
    m.from_pydata([inv@v for v in points],[],fs)
    m.update(calc_edges=True)
    for mat in master.materials:m.materials.append(mat)
    for i,poly in enumerate(m.polygons):
        if i<len(authored):
            old=master.polygons[authored[i]]
            poly.material_index=old.material_index
            poly.use_smooth=old.use_smooth
        else:
            poly.material_index=master.polygons[400].material_index
            poly.use_smooth=True
    return m
frame={'min':[-.537,-.2685,0],'max':[.537,.2685,1.79],'center':[0,0,.895],'size':[1.074,.537,1.79]}
source_ear_visibility={name:ear.hide_render for name,ear in original.items()}
lofts=json.load(open(lobe_study))['ckpt_134']['form']['matched_staged_results']
lobe_shape=next(row for row in lofts if row['label']=='lobe_more_exposed')['native_ears_motion_mm']
ear_basis={}
for side,ear in original.items():
    basis=ear.data.shape_keys.reference_key
    added=ear.shape_key_add(name='TMP_Round_Lobe_With_Welded_Head_Seat',from_mix=False)
    added.relative_key=basis
    added.value=1.
    for i,q in enumerate(basis.data):added.data[i].co=q.co
    ear_basis[side]=(basis,added,ear.matrix_world.to_3x3().inverted())
def set_lobe(strength):
    for side,ear in original.items():
        sign='1' if side=='L' else '-1'
        ref,key,inv=ear_basis[side]
        for number,v in lobe_shape[sign].items():
            i=int(number)
            key.data[i].co=ref.data[i].co+inv@(Vector(v)*strength*.001)
        ear.update_tag(refresh={'DATA'})
    bpy.context.view_layer.update()

def ear_crossing(mesh):
    q,t,ids,ff,T=mesh
    return first_overlap(T,ids,[set(f) for f in ff])
prior_ear_crossings={s:ear_crossing(form_original[s]) for s in original}
trials=[]
try:
    available=min(len(disks[s]['candidates']) for s in ('L','R'))
    for lc,rc,grid,mod,lobe_gain in ((0,0,2.4,-1.55,.82),(1,1,2.55,-1.6,1.15),(2,2,2.45,-1.9,1.10),(3,3,2.38,-1.82,1.13)):
        if max(lc,rc)>=available:continue
        try:
            left=patch(1,disks['L']['candidates'][lc],grid,mod)
            right=patch(-1,disks['R']['candidates'][rc],grid,mod)
        except (AssertionError,np.linalg.LinAlgError,ValueError) as e:
            trials.append({'family':[lc,rc,grid,mod],'error':repr(e)})
            continue
        retained,points,authored,total,added=merge(left,right)
        active=preview_geometry(points,retained,total,authored)
        body.data=active
        bpy.context.view_layer.update()
        set_lobe(lobe_gain)
        t=mesh_eval(body)
        ears_now={s:mesh_eval(o) for s,o in original.items()}
        blocks=[set(f) for f in t[3]]
        hits=first_overlap(t[-1],t[2],blocks)
        newpairs=sorted([x for x in hits if max(x)>=len(authored) or (authored[x[0]],authored[x[1]]) not in before])
        row={'family':[lc,rc,grid,mod,lobe_gain],'new_ear_self_overlaps':{s:sorted(ear_crossing(q)-prior_ear_crossings[s]) for s,q in ears_now.items()},'source_vertices_preserved':len(retained),'new_vertices_added':len(points)-len(retained),
             'removed_face_count':len(faces)-len(authored),'new_patch_faces':len(added),'minimum_area_mm2':min(left['area_min_mm2'],right['area_min_mm2']),
             'minimum_normal_toward_ear':min(left['minimum_side_normal'],right['minimum_side_normal']),
             'new_triangle_overlap_pairs':newpairs,
             'ear_to_head_triangle_intersection_count':{s:len(ear[-1].overlap(t[-1])) for s,ear in ears_now.items()}}
        if not newpairs and not any(row['new_ear_self_overlaps'].values()) and min(row['ear_to_head_triangle_intersection_count'].values())>60 and row['minimum_area_mm2']>1e-4:
            label=f'ear_seat_{lc}_{rc}_{int(grid*100)}_{round(-mod*100)}'
            slots=[]
            for mode in ('clay','lookdev'):
                for o in original.values():o.hide_render=False
                tag=label if mode=='clay' else label+'_material'
                slots+=bt.render_standard_views(scene,diagnostic_render_dir,tag,views=['face_side','face_three_quarter'],
                    res=(480,600),samples=8,focus_boxes=focus,use_gpu=True,mode=mode,
                    verify_framing=True,comparison_bounds=frame)['renders']
            row['diagnostic_renders']=slots
            row['operations']={'retained_source_vertex_ids':retained,'retained_source_face_ids':authored,
                'new_evaluated_world_points_m':[list(v) for v in points[len(retained):]],'new_patch_faces':added,'round_lobe_world_delta_mm':{side:{i:[component*lobe_gain for component in delta] for i,delta in table.items()} for side,table in lobe_shape.items()}}
        body.data=master
        bpy.data.meshes.remove(active)
        for k,e in original.items():e.hide_render=source_ear_visibility[k]
        bpy.context.view_layer.update()
        trials.append(row)
        if sum('diagnostic_renders' in q for q in trials)>=2:break
finally:
    body.data=master
    for k,e in original.items():
        e.shape_key_remove(ear_basis[k][1])
        e.hide_render=source_ear_visibility[k]
    bpy.context.view_layer.update()
with open(report_path,'x') as f:
    json.dump({'trials':trials,'destination_preview_only':True},f,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'eligible':sum('diagnostic_renders' in q for q in trials)}))
