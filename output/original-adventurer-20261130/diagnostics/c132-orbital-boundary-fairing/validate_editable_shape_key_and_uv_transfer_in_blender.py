from mathutils import Vector
from mathutils.bvhtree import BVHTree
from collections import Counter

asset=scene.objects['SM_BaseBody']
source=asset.data
matrix=asset.matrix_world.copy()
inv=matrix.inverted()
rot=inv.to_3x3()
source_keys=source.shape_keys
assert source_keys is not None and source_keys.use_relative and source_keys.animation_data is None
blocks=list(source_keys.key_blocks)
assert len(blocks)==37
studies=json.load(open(transfer_file))['ckpt_132']['form']['trials']
D=next(row['transfer'] for row in studies if row['config']['name']==variant)
old_ids=D['retained_source_vertex_ids']
old_polys=D['retained_source_polygon_ids']
new_polys=[tuple(row) for row in D['added_mesh_faces']]
new_world=[Vector(p) for p in D['added_world_vertices_m']]
new_vertices=[inv@q for q in new_world]
weights=D['nearest_source_triangulation_and_barycentric_weights']
old_warps={int(i):rot@Vector(v) for i,v in D.get('retained_world_position_offsets_m',{}).items()}
assert len(new_vertices)==len(weights)
reverse={i:j for j,i in enumerate(old_ids)}
old_face_rows=[tuple(reverse[v] for v in source.polygons[i].vertices) for i in old_polys]
zero=Vector()

def shown_pose(o):
    depsgraph=bpy.context.evaluated_depsgraph_get()
    ev=o.evaluated_get(depsgraph)
    me=ev.to_mesh()
    try:
        me.calc_loop_triangles()
        return [q.co.copy() for q in me.vertices],[(tuple(t.vertices),tuple(t.loops),t.polygon_index) for t in me.loop_triangles]
    finally:ev.to_mesh_clear()

posed,eval_tris=shown_pose(asset)
assert len(posed)==len(source.vertices)
source_weights=[{g.group:g.weight for g in v.groups} for v in source.vertices]
source_groups=[(g.name,g.lock_weight) for g in asset.vertex_groups]
assert all(max(r,default=-1)<len(source_groups) for r in source_weights)
active_group=asset.vertex_groups.active_index
progress_vertices=[posed[i]+old_warps.get(i,zero) for i in old_ids]+new_vertices

def blend_vectors(arr,ids,ws):return sum((arr[i]*w for i,w in zip(ids,ws)),Vector())

def mix_scalar(arr,ids,ws):return sum(w*arr[i] for i,w in zip(ids,ws))

routes=[]
for index,w in weights:
    a,b,c=eval_tris[index]
    w=tuple(max(0,min(1,v)) for v in w)
    s=sum(w)
    routes.append((a,b,c,tuple(v/s for v in w)))

key_info=[{'name':q.name,'relative':q.relative_key.name,'slider_min':q.slider_min,'slider_max':q.slider_max,
           'value':q.value,'mute':q.mute,'vertex_group':q.vertex_group,'interpolation':q.interpolation,
           'co':[v.co.copy() for v in q.data]} for q in blocks]
backup_mode=bpy.context.view_layer.objects.active
source_edges={tuple(sorted(e.vertices)):e.index for e in source.edges}
dst=bpy.data.meshes.new('Tarin_Orbital_Retopology_Verified')
dst.from_pydata([key_info[0]['co'][i]+old_warps.get(i,zero) for i in old_ids]+new_vertices,[],old_face_rows+new_polys)
for m in source.materials:dst.materials.append(m)
for i,old in zip(dst.polygons,old_polys):
    f=source.polygons[old]
    i.material_index=f.material_index
    i.use_smooth=f.use_smooth
for q in list(dst.polygons)[len(old_polys):]:
    n=next(v-len(old_ids) for v in q.vertices if v>=len(old_ids))
    q.material_index=source.polygons[routes[n][2]].material_index
    q.use_smooth=True

source_layout=json.load(open(boundary_layout_file))['ckpt_132']['form']['sides']
rectangle_table=json.load(open(uv_layout_file))['ckpt_132']['form']['candidate_uv_rectangles']
assert all(rectangle_table)
removed=set(range(len(source.polygons)))-set(old_polys)
border_edges={}
for i in removed:
    f=list(source.polygons[i].vertices)
    for u,v in zip(f,f[1:]+f[:1]):border_edges[tuple(sorted((u,v)))]=(u,v)
from math import atan2,pi,remainder
from statistics import mean
atlas_side={}
N=64;K=13

def anchored_phase(ids,side,outer,desired=None):
    direction=border_edges[tuple(sorted(ids[:2]))]
    if (tuple(ids[:2])==direction)!=outer:ids=list(reversed(ids))
    x0=.03192 if outer else mean(side*(matrix@posed[k]).x for k in ids)
    z0=1.65489 if outer else mean((matrix@posed[k]).z for k in ids)
    def angle(i):
        v=matrix@posed[i]
        return atan2((v.z-z0)/.006,(side*v.x-x0)/.014)
    winding=1 if sum(remainder(angle(b)-angle(a),2*pi) for a,b in zip(ids,ids[1:]+ids[:1]))>0 else -1
    assert desired is None or winding==desired
    n=min(range(len(ids)),key=lambda i:abs(angle(ids[i])))
    ids=ids[n:]+ids[:n]
    phi=[angle(k)*winding for k in ids]
    widths=[max(.013,remainder(v-u,2*pi)) for u,v in zip(phi,phi[1:]+phi[:1])]
    t0=phi[0]/(2*pi)
    return ids,[t0+sum(widths[:i])/sum(widths) for i in range(len(widths))],winding

for region,(letter,layout_idx) in enumerate((('L',0),('R',1))):
    outer,inner=[a['ids'] for a in source_layout[letter]['cut_layouts'][layout_idx]['loops']]
    sign=1 if letter=='L' else -1
    ext,ap,winding=anchored_phase(outer,sign,True)
    deep,bp,_=anchored_phase(inner,sign,False,winding)
    start=ap[0]
    table={reverse[i]:((u-start)%1,0.) for i,u in zip(ext,ap)}
    table.update({reverse[i]:((u-start)%1,1.) for i,u in zip(deep,bp)})
    for j in range(N*K):
        col,ring=divmod(j,K)
        table[len(old_ids)+region*N*K+j]=(col/N,(ring+1)/(K+1))
    atlas_side[region]=table

uv_rings_by_polygon={}
all_world_vertices=[matrix@q for q in progress_vertices]
for f in list(dst.polygons)[len(old_polys):]:
    region=next((v-len(old_ids))//(N*K) for v in f.vertices if v>=len(old_ids))
    coords=[atlas_side[region][v] for v in f.vertices]
    crosses=max(u for u,v in coords)-min(u for u,v in coords)>.50
    coords=[(u+1 if crosses and u<.5 else u,v) for u,v in coords]
    uv_rings_by_polygon[f.index]=(region,coords)
chart_u_width={s:max(u for t,coords in uv_rings_by_polygon.values() if s==t for u,v in coords) for s in atlas_side}
new_uvs={}
for uvl in source.uv_layers:
    uv=dst.uv_layers.new(name=uvl.name)
    uv.active_render=uvl.active_render
    retained_corner_by_vertex={}
    for a,k in zip(dst.polygons,old_polys):
        face=source.polygons[k]
        for j,v in zip(a.loop_indices,face.loop_indices):
            val=uvl.uv[v].vector.copy()
            uv.uv[j].vector=val
            if val.length>1e-6:retained_corner_by_vertex.setdefault(dst.loops[j].vertex_index,val)
    loops=[]
    for f in list(dst.polygons)[len(old_polys):]:
        side,chart=uv_rings_by_polygon[f.index]
        loc=rectangle_table[side]
        for l,(u,v) in zip(f.loop_indices,chart):
            i=dst.loops[l].vertex_index
            if uvl.name=='UVMap':
                arr=(loc[0]+loc[2]*u/chart_u_width[side],loc[1]+loc[3]*v)
            else:
                W=all_world_vertices[i]
                x,y,z=W
                co=Vector((x/.164+.5,(z-1.535)/.187)) if uvl.name=='FaceProjection' else Vector((x/.152+.5,(z-1.631)/.093))
                if i<len(old_ids):co=retained_corner_by_vertex.get(i,co)
                elif v>.56:
                    # The original skin images use frontal projection. A small cylindrical turn maps
                    # the posterior skin to the adjacent pixels rather than accumulating degenerate UVs.
                    k=(v-.56)
                    co.x+=k*.021*__import__('math').sin(2*pi*u)
                    co.y+=k*.023*__import__('math').cos(2*pi*u)
                arr=tuple(co)
            uv.uv[l].vector=arr
            loops.append(arr)
    new_uvs[uvl.name]=loops
if source.uv_layers.active is not None:dst.uv_layers.active=dst.uv_layers[source.uv_layers.active.name]

mask=source.attributes.get('.sculpt_mask')
if mask is not None:
    values=[a.value for a in mask.data]
    out=dst.attributes.new('.sculpt_mask','FLOAT','POINT')
    for i,v in enumerate(old_ids):out.data[i].value=values[v]
    for j,(ids,_,_,ws) in enumerate(routes,len(old_ids)):out.data[j].value=mix_scalar(values,ids,ws)
crease=source.attributes.get('crease_edge')
if crease is not None:
    c=dst.attributes.new('crease_edge','FLOAT','EDGE')
for e in dst.edges:
    if max(e.vertices)>=len(old_ids):continue
    i=source_edges.get(tuple(sorted(old_ids[v] for v in e.vertices)))
    if i is None:continue
    e.use_seam=source.edges[i].use_seam
    e.use_edge_sharp=source.edges[i].use_edge_sharp
    if crease is not None:c.data[e.index].value=crease.data[i].value
sets=source.attributes.get('.sculpt_face_set')
if sets is not None:
    assigned=dst.attributes.new('.sculpt_face_set','INT','FACE')
    for i,old in enumerate(old_polys):assigned.data[i].value=sets.data[old].value
    for f in list(dst.polygons)[len(old_polys):]:
        j=next(v-len(old_ids) for v in f.vertices if v>=len(old_ids))
        assigned.data[f.index].value=sets.data[routes[j][2]].value

dst.update()
keep_env=source.use_fake_user
source.use_fake_user=True
asset.data=dst
try:
    # Group identities stay on the source object and weights follow the exact source mapping.
    if not asset.vertex_groups:
        for name,locked in source_groups:
            g=asset.vertex_groups.new(name=name)
            g.lock_weight=locked
    groups=list(asset.vertex_groups)
    assert [g.name for g in groups]==[name for name,_ in source_groups]
    if 0<=active_group<len(groups):asset.vertex_groups.active_index=active_group
    for i,v in enumerate(old_ids):
        for g,w in source_weights[v].items():groups[g].add([i],w,'REPLACE')
    for i,(ids,_,_,ws) in enumerate(routes,len(old_ids)):
        for g in set().union(*(source_weights[v] for v in ids)):
            w=sum(values*source_weights[v].get(g,0.) for v,values in zip(ids,ws))
            if w>1e-7:groups[g].add([i],w,'REPLACE')
    tracks={}
    for meta in key_info:
        key=asset.shape_key_add(name=meta['name'],from_mix=False)
        key.slider_min=meta['slider_min'];key.slider_max=meta['slider_max']
        assert len(meta['co'])==len(posed),(meta['name'],len(meta['co']),len(posed))
        assert len(key.data)==len(progress_vertices),(meta['name'],len(key.data),len(progress_vertices),len(dst.vertices))
        for i,s in enumerate(old_ids):
            try:key.data[i].co=meta['co'][s]+old_warps.get(s,zero)
            except IndexError as exc:raise IndexError((meta['name'],i,s,len(meta['co']),len(key.data),len(old_ids))) from exc
        deltas=[v-q for v,q in zip(meta['co'],posed)]
        for i,(ids,_,_,ws) in enumerate(routes):
            key.data[len(old_ids)+i].co=new_vertices[i]+blend_vectors(deltas,ids,ws)
        tracks[meta['name']]=key
    for m in key_info:
        q=tracks[m['name']]
        q.relative_key=tracks[m['relative']];q.value=m['value'];q.mute=m['mute']
        q.vertex_group=m['vertex_group'];q.interpolation=m['interpolation']
    bpy.context.view_layer.update()
    actual,new_tris=shown_pose(asset)
    retained_delta=max((v-q).length for v,q in zip(actual[:len(old_ids)],progress_vertices))
    assert retained_delta<6e-7,retained_delta
    for i in range(len(old_ids),len(progress_vertices)):
        delta=progress_vertices[i]-actual[i]
        if delta.length>5e-8:
            for q in tracks.values():q.data[i].co+=delta
    asset.update_tag(refresh={'DATA'})
    bpy.context.view_layer.update()
    actual,new_tris=shown_pose(asset)
    max_deviation=max((v-q).length for v,q in zip(actual,progress_vertices))
    assert max_deviation<7e-7 and len(tracks)==37
    assert all(a.name==b['name'] and a.relative_key.name==b['relative'] for a,b in zip(dst.shape_keys.key_blocks,key_info))
    all_world=[matrix@v for v in actual]
    T=BVHTree.FromPolygons(all_world,[x[0] for x in new_tris],all_triangles=True)
    incident=[set(f.vertices) for f in dst.polygons]
    pairs=sorted({tuple(sorted((new_tris[i][2],new_tris[j][2]))) for i,j in T.overlap(T)
                    if new_tris[i][2]!=new_tris[j][2] and max(new_tris[i][2],new_tris[j][2])>=len(old_polys) and incident[new_tris[i][2]].isdisjoint(incident[new_tris[j][2]])})
    uv_bad={}
    for uv in dst.uv_layers:
        zero=0
        for _,ls,i in new_tris:
            if i<len(old_polys):continue
            u,v,w=[uv.uv[j].vector.copy() for j in ls]
            area=abs((v.x-u.x)*(w.y-u.y)-(w.x-u.x)*(v.y-u.y))
            zero+=area<1e-11
        uv_bad[uv.name]=zero
    measurable={'retained_vertices':len(old_ids),'added_vertices':len(new_vertices),'retained_faces':len(old_polys),'added_faces':len(new_polys),
                'retained_displacement_count':len(old_warps),'key_count':len(tracks),'groups':len(groups),'uv_degenerate_new_triangles':uv_bad,
                'maximum_retained_pose_error_m':retained_delta,'maximum_pose_error_m':max_deviation,'patch_evaluated_triangle_overlap_pairs':pairs,
                'unique_primary_uv_tiles':rectangle_table,'added_face_uv_values_in_loop_order':new_uvs}
    with open(report_path,'x') as f:json.dump(measurable,f,separators=(',',':'))
finally:
    asset.data=source
    source.use_fake_user=keep_env
    bpy.data.meshes.remove(dst)
    bpy.context.view_layer.objects.active=backup_mode
    bpy.context.view_layer.update()
print('__ORCH_JSON__:'+json.dumps({'vertices':len(posed),'faces':len(source.polygons),'transfer':{k:v for k,v in measurable.items() if k!='added_face_uv_values_in_loop_order'}}))
