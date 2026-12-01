from bisect import bisect_right
from collections import Counter
from math import atan2,cos,sin,exp,pi,remainder,hypot
from statistics import mean

prior=json.load(open(layout_path))['ckpt_132']['form']
assert prior['source_vertices']==len(p) and prior['source_faces']==len(faces)
old_mesh=body.data
matrix=body.matrix_world.copy()
inv=matrix.inverted()
optics={s:mesh_eval(scene.objects['SM_Eye_Seated_'+side])[-1] for s,side in ((1,'L'),(-1,'R'))}
design={'L':prior['sides']['L']['cut_layouts'][0],'R':prior['sides']['R']['cut_layouts'][1]}
assert [design[k]['radii_mm'] for k in 'LR']==[[26,20],[26,20]]
removed=set(design['L']['face_ids'])|set(design['R']['face_ids'])
assert len(removed)==sum(v['size'] for v in design.values())
retained=[i for i in range(len(faces)) if i not in removed]
old_ids=sorted({v for i in retained for v in faces[i]})
lookup={i:j for j,i in enumerate(old_ids)}
old_faces=[tuple(lookup[v] for v in faces[i]) for i in retained]
original_edges={}
for i in removed:
    for u,v in zip(faces[i],faces[i][1:]+faces[i][:1]):original_edges[tuple(sorted((u,v)))]=(u,v)

xcenter,zcenter=.03192,1.65489

def clamp(a,lo,hi):return max(lo,min(a,hi))
def smooth(a):
    a=clamp(a,0.,1.)
    return a*a*(3-2*a)
def bell(a,b,w):return exp(-.5*((a-b)/w)**2)
def eye_hit(side,q):return optics[side].ray_cast(Vector((q.x,-.232,q.z)),Vector((0,1,0)),.36)[0]

def lens_centerline(side,ray,y):
    center=Vector((side*xcenter,y,1.65597))
    outside=center+ray*.031
    q=optics[side].ray_cast(outside,-ray,.034)[0]
    return max(.0,(q-center).dot(ray)) if q is not None else None

def chart_frame(ids,side,outer,desired=None):
    original=original_edges[tuple(sorted(ids[:2]))]
    if ((ids[0],ids[1])==original)!=outer:ids=list(reversed(ids))
    centerx=xcenter if outer else mean(side*p[k].x for k in ids)
    centerz=zcenter if outer else mean(p[k].z for k in ids)
    angle=lambda i:atan2((p[i].z-centerz)/.006,(side*p[i].x-centerx)/.014)
    winding=1 if sum(remainder(angle(b)-angle(a),2*pi) for a,b in zip(ids,ids[1:]+ids[:1]))>0 else -1
    assert desired is None or desired==winding,(side,outer,desired,winding)
    sequence=min(range(len(ids)),key=lambda i:abs(angle(ids[i])))
    ids=ids[sequence:]+ids[:sequence]
    current=[angle(k)*winding for k in ids]
    d=[max(.013,remainder(v-u,2*pi)) for u,v in zip(current,current[1:]+current[:1])]
    total=sum(d)
    offset=current[0]/(2*pi)
    phases=[offset+sum(d[:i])/total for i in range(len(d))]
    # Ensure coverage includes the shared seam at fraction zero.
    cut=next((i for i,f in enumerate(phases) if f>=0),len(ids))
    if cut==len(ids):cut=0
    # Independent uniform rings start at the same measured phase as the front edge.
    return ids,phases,winding

def anchor(ids,phases,t):
    t=phases[0]+(t-phases[0])%1
    marks=[*phases,phases[0]+1]
    j=min(len(ids)-1,max(0,bisect_right(marks,t)-1))
    a,b=marks[j:j+2]
    return p[ids[j]].lerp(p[ids[(j+1)%len(ids)]],(t-a)/(b-a))

def rotate_ring(ids,phases,start):
    entries=sorted(zip(ids,(start+(f-start)%1 for f in phases)),key=lambda s:s[1])
    return [k for k,t in entries],[t for k,t in entries]

def bridge(a,b,ta,tb):
    # Only the retained boundary zipper has triangles. Twelve equal-count sculpt rings are quad strips.
    total=[]
    i=j=0
    n,m=len(a),len(b)
    while i<n or j<m:
        u=ta[(i+1)%n]+(1 if i+1==n else 0) if i<n else 2
        v=tb[(j+1)%m]+(1 if j+1==m else 0) if j<m else 2
        if abs(u-v)<1e-8:
            total.append((a[i%n],a[(i+1)%n],b[(j+1)%m],b[j%m]));i+=1;j+=1
        elif u<v:
            total.append((a[i%n],a[(i+1)%n],b[j%m]));i+=1
        else:
            total.append((a[i%n],b[(j+1)%m],b[j%m]));j+=1
    return total

skin_tree=[BVHTree.FromPolygons(p,[tri[k] for k,i in enumerate(tri_ids) if i in set(row['face_ids'])],all_triangles=True) for row in design.values()]
row_tris=[[k for k,i in enumerate(tri_ids) if i in set(row['face_ids'])] for row in design.values()]

def assemble(points,fresh_faces,weights):
    scratch=bpy.data.meshes.new('TMP_Tarin_Orbital_Retopology')
    scratch.from_pydata([inv@p[i] for i in old_ids]+[inv@q for q in points],[],old_faces+fresh_faces)
    for mat in old_mesh.materials:scratch.materials.append(mat)
    faces_material=[old_mesh.polygons[i].material_index for i in retained]
    for row,mati,j in zip(scratch.polygons,faces_material,retained):row.material_index=mati;row.use_smooth=old_mesh.polygons[j].use_smooth
    for row in list(scratch.polygons)[len(retained):]:
        j=next(v-len(old_ids) for v in row.vertices if v>=len(old_ids))
        row.material_index=old_mesh.polygons[tri_ids[weights[j][0]]].material_index
        row.use_smooth=True
    scratch.update()
    old_mesh.calc_loop_triangles()
    for uvl in old_mesh.uv_layers:
        new_uv=scratch.uv_layers.new(name=uvl.name)
        old_tables={}
        for dst,src in zip(scratch.polygons,retained):
            for li,j in zip(dst.loop_indices,old_mesh.polygons[src].loop_indices):
                new_uv.uv[li].vector=uvl.uv[j].vector
                old_tables.setdefault(scratch.loops[li].vertex_index,uvl.uv[j].vector.copy())
        for f in list(scratch.polygons)[len(retained):]:
            for li in f.loop_indices:
                k=scratch.loops[li].vertex_index
                if k<len(old_ids):new_uv.uv[li].vector=old_tables[k]
                else:
                    tr,sw=weights[k-len(old_ids)]
                    new_uv.uv[li].vector=sum((uvl.uv[l].vector*w for l,w in zip(old_mesh.loop_triangles[tr].loops,sw)),Vector((0,0)))
    return scratch

focus=bc.face_focus_boxes(scene)

def optical_coverage(T):
    results={}
    for side in (1,-1):
        for label,entry in focus.items():
            tr=Vector(entry['target']); off=Vector(entry['offset']); eye=optics[side]
            if side<0:off.x*=-1
            camera=tr+off;n=-off.normalized()
            right=n.cross(Vector((0,0,1))).normalized();up=right.cross(n)
            apex=Vector((side*xcenter,-.055,zcenter))-camera
            results[f'{side}/{label}']=0
            for x in range(-65,66):
                for z in range(-34,35):
                    d=(apex+(right*x+up*z)*.00034).normalized()
                    land=eye.ray_cast(camera,d,1.3)[3]
                    if land is None:continue
                    skull=T.ray_cast(camera,d,1.3)[3]
                    if skull is None or land+.000020<skull:results[f'{side}/{label}']+=1
    return results

orig_visible=optical_coverage(origin)
source=json.load(open(prototype_report))['ckpt_132']['form']['trials']
model=next(q for q in source if q['config']['name']=='raised_lower_lid')
D=model['transfer']
assert D['retained_source_vertex_ids']==old_ids and D['retained_source_polygon_ids']==retained
old_source_count=len(old_ids)
rest=[p[i] for i in old_ids]+[Vector(q) for q in D['added_world_vertices_m']]
F=old_faces+[tuple(f) for f in D['added_mesh_faces']]
facesets=[set(f) for f in F]
neighbor=[set() for i in rest]
for f in F:
    for a,b in zip(f,f[1:]+f[:1]):neighbor[a].add(b);neighbor[b].add(a)
outer_nodes={lookup[i] for q in design.values() for i in q['loops'][0]['ids']}
ring_count=model['parts']['L']['rings']
assert ring_count==13
fields={}
for j in range(old_source_count,len(rest)):
    r=(j-old_source_count)%ring_count
    if r<4:fields[j]=(1.,.92,.64,.27)[r]
last=outer_nodes.copy()
all_old=set()
for w in (.98,.44,.17):
    for i in last:fields[i]=w
    all_old|=last
    last={j for i in last for j in neighbor[i] if j<old_source_count}-all_old

def fair(loops,cap):
    positions=[q.copy() for q in rest]
    for step in range(2*loops):
        f=.49 if step%2==0 else -.31
        dest=positions.copy()
        for i,w in fields.items():
            pairs=[(1/max(.0013,(rest[i]-rest[j]).length)**.68,positions[j]) for j in neighbor[i]]
            avg=sum((a*v for a,v in pairs),Vector())/sum(a for a,_ in pairs)
            base=rest[i]
            q=positions[i]+(avg-positions[i])*(f*w)-base
            max_p=cap*w*(.70 if i<old_source_count else 1.)
            q.x=clamp(q.x,-max_p*.79,max_p*.79)
            q.y=clamp(q.y,-max_p,max_p)
            q.z=clamp(q.z,-max_p*.79,max_p*.79)
            dest[i]=base+q
        positions=dest
    return positions

initial_T=BVHTree.FromPolygons(rest,F)
initial_pairs={tuple(sorted((a,b))) for a,b in initial_T.overlap(initial_T) if a!=b and facesets[a].isdisjoint(facesets[b])}
result=[];choices=[]
frame={'min':[-.537,-.2685,0],'max':[.537,.2685,1.79],'center':[0,0,.895],'size':[1.074,.537,1.79]}

for cycles,cap in ((8,.0013),(15,.0018),(24,.0021),(30,.0025)):
    coords=fair(cycles,cap)
    old_warps={i:coords[i]-rest[i] for i in all_old if (coords[i]-rest[i]).length>1e-7}
    scratch=assemble(coords[old_source_count:],F[len(retained):],D['nearest_source_triangulation_and_barycentric_weights'])
    for i,weights in old_warps.items():scratch.vertices[i].co=inv@coords[i]
    scratch.update()
    bm=bmesh.new()
    try:
        bm.from_mesh(scratch)
        bad=sum(not e.is_manifold for e in bm.edges)
        winding=sum(e.is_manifold and not e.is_contiguous for e in bm.edges)
        area=sum(f.calc_area()<5e-13 for f in bm.faces)
    finally:bm.free()
    T=BVHTree.FromPolygons(coords,F)
    seen=optical_coverage(T)
    ratio={k:round(seen[k]/n,4) if n>0 else None for k,n in orig_visible.items()}
    overlaps=sorted({tuple(sorted((a,b))) for a,b in T.overlap(T) if a!=b and facesets[a].isdisjoint(facesets[b])}-initial_pairs)
    stats={'cycles':cycles,'displacement_cap_mm':cap*1000,'config':model['config']|{'name':'faired_'+str(cycles)},
           'parts':model['parts'],'moved_retained_vertices':len(old_warps),'max_retained_displacement_mm':max(v.length for v in old_warps.values())*1000,
           'boundary_or_nonmanifold':bad,'bad_winding':winding,'degenerate_faces':area,'new_region_raw_overlap_pairs':overlaps,'optical_coverage':ratio}
    result.append(stats)
    if not bad and not winding and not area and len(overlaps)<15:
        choices.append((len(overlaps),stats,coords,old_warps,scratch))
    else:bpy.data.meshes.remove(scratch)
try:
    for _,m,coords,old_warps,scratch in sorted(choices,key=lambda v:(v[0],-v[1]['cycles']))[:2]:
        body.data=scratch
        bpy.context.view_layer.update()
        name=m['config']['name']
        for label in ('clay','lookdev'):
            tag=name if label=='clay' else name+'_material'
            m[label]=bt.render_standard_views(scene,diagnostic_render_dir,tag,views=['face_front','face_side','face_three_quarter'],res=(480,600),samples=8,
                  focus_boxes=focus,use_gpu=True,mode=label,verify_framing=True,comparison_bounds=frame)['renders']
        m['transfer']=D|{'added_world_vertices_m':[list(v) for v in coords[old_source_count:]],
                          'retained_world_position_offsets_m':{old_ids[k]:list(v) for k,v in old_warps.items()}}
finally:
    body.data=old_mesh
    for _,_,_,_,m in choices:bpy.data.meshes.remove(m)
    bpy.context.view_layer.update()
with open(report_path,'x') as f:json.dump({'source_covered_eye_rays':orig_visible,'trials':result},f,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'rendered':sum('clay' in q for q in result)}))
