from collections import Counter
from itertools import chain
from math import floor
from pathlib import Path
import numpy as np

body_plan=json.load(open(integrated_preview))['ckpt_134']['form']['trials'][1]
assert body_plan['family']==[1,1,2.55,-1.6,1.15]
assert not body_plan['new_triangle_overlap_pairs'] and not any(body_plan['new_ear_self_overlaps'].values())
ops=body_plan['operations']
kept=ops['retained_source_vertex_ids']
face_ids=ops['retained_source_face_ids']
new_points=[Vector(v) for v in ops['new_evaluated_world_points_m']]
new_faces=[tuple(row) for row in ops['new_patch_faces']]
ref=body.data
assert len(ref.vertices)==len(p)==12353 and len(ref.polygons)==len(faces)==12677
assert all(tuple(q.vertices)==tuple(faces[q.index]) for q in ref.polygons)
new_z_offset=0
faces_scope=set(range(len(faces)))-set(face_ids)
donors={s:[i for i,j in enumerate(tri_ids) if j in faces_scope and p[tri[i][0]].x*s>0] for s in (-1,1)}
trees={s:BVHTree.FromPolygons(p,[tri[i] for i in indices],all_triangles=True) for s,indices in donors.items()}
def weights(i,point):
    a,b,c=[p[j] for j in tri[i]]
    a0,b0,c0=b-a,c-a,point-a
    u,v,w=a0.dot(a0),a0.dot(b0),b0.dot(b0)
    yy,zz=a0.dot(c0),b0.dot(c0)
    determinant=u*w-v*v
    if abs(determinant)<1e-22:return [1.,0.,0.]
    B=(w*yy-v*zz)/determinant
    C=(u*zz-v*yy)/determinant
    result=[max(0.,1-B-C),max(0.,B),max(0.,C)]
    return [a/sum(result) for a in result]
samples=[]
distances=[]
for point in new_points:
    s=1 if point.x>0 else -1
    q,_,index,d=trees[s].find_nearest(point,.04)
    assert index is not None
    i=donors[s][index]
    samples.append((i,weights(i,q)))
    distances.append(d*1000)

known=[p[j] for j in kept]+new_points
native_ids={j:i for i,j in enumerate(kept)}
face_lists=[tuple(native_ids[j] for j in faces[i]) for i in face_ids]+new_faces
ref.calc_loop_triangles()
triangles=[q for q in ref.loop_triangles if q.polygon_index not in faces_scope]
equality=Counter()
for f in new_faces:
    assert len(f)==3 and sum(known[i].x>0 for i in f) in (0,3)
    equality[known[f[0]].x>0]+=1
by_sign={s:{i for f in new_faces if (known[f[0]].x>0)==s for i in f} for s in (False,True)}
loop_uv={}
alloc={}
N=192
def bbox_map(layer):
    blockage=np.zeros((N,N),dtype=np.int32)
    for tri in triangles:
        uv=[layer.uv[i].vector for i in tri.loops]
        if max(q.x for q in uv)<0 or min(q.x for q in uv)>1 or max(q.y for q in uv)<0 or min(q.y for q in uv)>1:continue
        bx=[max(0,min(N-1,floor(t*N))) for t in (min(q.x for q in uv),max(q.x for q in uv))]
        by=[max(0,min(N-1,floor(t*N))) for t in (min(q.y for q in uv),max(q.y for q in uv))]
        blockage[by[0]:by[1]+1,bx[0]:bx[1]+1]=1
    return blockage

def reserve(occ,w,h):
    border=3
    c=np.pad(occ,((1,0),(1,0))).cumsum(axis=0).cumsum(axis=1)
    for y in range(border,N-h-border):
        for x in range(border,N-w-border):
            a,b=x-border,y-border
            aa,bb=x+w+border,y+h+border
            if c[bb,aa]-c[b,aa]-c[bb,a]+c[b,a]:continue
            occ[b:bb,a:aa]=1
            return x/N,y/N
    return None

for layer in ref.uv_layers:
    if layer.name!='UVMap':
        boundary={}
        for i in face_ids:
            for j in ref.polygons[i].loop_indices:
                k=native_ids[ref.loops[j].vertex_index]
                u=layer.uv[j].vector
                if u.length>1e-6:boundary.setdefault(k,list(u))
        coords={}
        for sign in (False,True):
            for i in by_sign[sign]:
                x,y,z=known[i]
                if layer.name=='FaceProjection':
                    uv=(x/.164+.5,(z-1.535)/.187)
                else:
                    uv=(x/.152+.5,(z-1.631)/.093)
                coords[i]=boundary.get(i,list(uv))
        loop_uv[layer.name]=[coords[i] for face in new_faces for i in face]
        alloc[layer.name]={'mode':'native_frontal_projection_with_retained_boundary_coordinates'}
        continue
    occ=bbox_map(layer)
    coordinates={}
    layout={}
    for s in (False,True):
        idx=by_sign[s]
        lows=[min(known[i][a] for i in idx) for a in (1,2)]
        size=[max(known[i][a] for i in idx)-b for a,b in zip((1,2),lows)]
        found=None
        for density in (1.30,1.20,1.03,.91,.75,.62,.50):
            w,h=[max(5,int(t*N*density+1)) for t in size]
            found=reserve(occ,w,h)
            if found is not None:break
        assert found is not None,layer.name
        # Left/right charts have opposite winding in the world YZ projection.
        for i in idx:
            q=known[i]
            U=(q.y-lows[0])/size[0]
            if not s:U=1-U
            V=(q.z-lows[1])/size[1]
            coordinates[i]=[found[0]+U*(w-1)/N,found[1]+V*(h-1)/N]
        layout['L' if s else 'R']={'origin':found,'width_height_uv':[w/N,h/N],'linear_uv_density':density}
    rows=[coordinates[i] for face in new_faces for i in face]
    loop_uv[layer.name]=rows
    alloc[layer.name]=layout
    assert len(rows)==3*len(new_faces)
guard_preview={'retained_source_vertex_ids':kept,'retained_source_polygon_ids':face_ids,'retained_world_position_offsets_m':{},
         'added_world_vertices_m':[list(a) for a in new_points],
         'nearest_source_triangulation_and_barycentric_weights':samples,'added_mesh_faces':new_faces}
ear_controls={}
for src,part in (('1','L'),('-1','R')):
    ear_controls['SM_Ear_ConchaHelix_'+part]={'Tarin_RoundLobeOnSculptedAbutment':{
        k:[round(f*1000) for f in q] for k,q in ops['round_lobe_world_delta_mm'][src].items()}}
with open(report_path,'x') as f:
    json.dump({'mesh':guard_preview,'new_polygon_uv_values_in_loop_order':loop_uv,'ear_shape_tables':ear_controls,
        'measured_uv_island_layout':alloc,'max_native_donor_distance_mm':max(distances),'new_left_and_right_faces':dict(equality)},f,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'donors':len(samples),'uv_layers':len(loop_uv)}))
