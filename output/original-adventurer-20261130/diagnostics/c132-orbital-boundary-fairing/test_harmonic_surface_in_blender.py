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

def natural_depth(poly,query):
    delta=[Vector((v.x-query.x,v.z-query.z)) for v in poly]
    dist=[q.length for q in delta]
    for i,n in enumerate(dist):
        if n<1e-8:return poly[i].y
    tan=[]
    for i,a in enumerate(delta):
        j=(i+1)%len(delta)
        b=delta[j]
        det=a.x*b.y-a.y*b.x
        denom=dist[i]*dist[j]+a.dot(b)
        if abs(denom)<1e-13:
            scale=dist[i]+dist[j]
            return (dist[j]*poly[i].y+dist[i]*poly[j].y)/scale
        tan.append(det/denom)
    weights=[(tan[i-1]+tan[i])/n for i,n in enumerate(dist)]
    div=sum(weights)
    if abs(div)<.002:
        weights=[1/max(n*n,1e-10) for n in dist]
        div=sum(weights)
    value=sum(w*v.y for w,v in zip(weights,poly))/div
    return clamp(value,min(v.y for v in poly),max(v.y for v in poly))

def make_regions(config):
    points=[];fresh_faces=[];weights=[];parts={}
    for region_index,(letter,choice) in enumerate(design.items()):
        side=1 if letter=='L' else -1
        outer,op,sgn=chart_frame(choice['loops'][0]['ids'],side,True)
        inner,ip,_=chart_frame(choice['loops'][1]['ids'],side,False,sgn)
        start=op[0]
        inner,ip=rotate_ring(inner,ip,start)
        count=64
        phases=[start+i/count for i in range(count)]
        boundary=[p[i] for i in outer]
        # Front lamellae, visible rim, wet return, and posterior cavity.
        angles=[(sgn*t)*2*pi for t in phases]
        rings=[[] for _ in range(14)]
        surface_bias=[]
        for column,(t,a) in enumerate(zip(phases,angles)):
            v,c=sin(a),cos(a)
            h=config['upper'] if v>=0 else config['lower']
            target=Vector((side*(xcenter+config['width']*c),0,zcenter+config['tilt']*c+h*v*(.86+.14*abs(v))))
            ox=anchor(outer,op,t)
            back=anchor(inner,ip,t)
            g=eye_hit(side,target)
            assert g is not None, (letter,t,list(target))
            target.y=g.y-.00024
            origin_xz=Vector((side*xcenter,0,1.65597))
            ray=target-origin_xz;ray.y=0;ray.normalize()
            xz=ox-target;xz.y=0
            length=xz.length
            arch=max(0,v)
            valley=max(0,-v)
            natural_target=natural_depth(boundary,target)
            def fore(q):
                z=target.lerp(ox,q)
                distance=q*length
                lower=config['roll']*.001*valley**.60*bell(distance,.00170,.00125)
                upper=(.00024+.00041*arch)*arch**.55*bell(distance,.00136,.00120)
                tear=.00054*valley**.58*bell(distance,.0046,.00187)
                brow=.00105*arch**.62*bell(distance,.00475,.00240)
                head=(natural_depth(boundary,z)+(target.y-natural_target)*(1-smooth(q)))
                fade=smooth(distance/.0014)*(1-smooth((q-.70)/.30))
                corner=max(0.,c)**3*config['temple']*.001*bell(distance,.0044,.00215)
                z.y=head+fade*(tear+brow-lower-upper-corner)
                against=eye_hit(side,z)
                bias=None
                if against is not None and q<.69:
                    bias=max(0,z.y-against.y+.00042)
                return (z,bias)
            front_with_bias=[fore(q) for q in (.93,.80,.63,.47,.31,.19,.093)]
            front=[co for co,bias in front_with_bias]
            surface_bias.append([bias for co,bias in front_with_bias])
            interior=[]
            # The wet edge enters the actual globe at the contact line.
            for r,de in ((.00018,.00057),(.00038,.00136)):
                z=target-ray*r
                z.y=target.y+de
                interior.append(z)
            for y,clearance in ((target.y+.0049,.00071),(-.0369,.00102),(-.027,.00110),(-.0187,.00065)):
                rr=lens_centerline(side,ray,y)
                if rr is None:
                    # The last section has passed the posterior optical pole.
                    z=Vector((origin_xz.x,y,origin_xz.z)).lerp(back,.66)
                    z.y=y
                else:
                    z=origin_xz+ray*(rr+clearance)
                    z.y=y
                interior.append(z)
            row=[*front,target,*interior]
            assert len(row)==len(rings)
            for ring,co in zip(rings,row):
                ring.append(len(old_ids)+len(points))
                points.append(co)
        # Taper the ocular clearance across angle and depth. Ray misses do not
        # produce a step in the actual triangular skin surface.
        max_bias=config['bias']*.001
        for j in range(7):
            for col,idx in enumerate(rings[j]):
                neighbours=[]
                for du in range(-4,5):
                    for dv in (-1,0,1):
                        k=j+dv
                        if 0<=k<7:
                            v=surface_bias[(col+du)%count][k]
                            weight=exp(-.5*((du/2.25)**2+(dv/.70)**2))
                            neighbours.append((weight,clamp(v or 0,0,max_bias)))
                points[idx-len(old_ids)].y-=sum(v*w for w,v in neighbours)/sum(w for w,v in neighbours)
        authored=sorted(k for ring in rings for k in ring)
        for k in authored:
            co=points[k-len(old_ids)]
            near,_,poly,_=skin_tree[region_index].find_nearest(co)
            index=row_tris[region_index][poly]
            ia,ib,ic=tri[index]
            a0,b0,c0=[p[k] for k in (ia,ib,ic)]
            d1,d2,q=b0-a0,c0-a0,near-a0
            uu,vv,uv=d1.dot(d1),d2.dot(d2),d1.dot(d2)
            den=uu*vv-uv*uv
            b,c=(0,0) if den<1e-22 else ((vv*d1.dot(q)-uv*d2.dot(q))/den,(uu*d2.dot(q)-uv*d1.dot(q))/den)
            weights.append([index,[1-b-c,b,c]])
        loops=[[lookup[i] for i in outer],*rings,[lookup[i] for i in inner]]
        loop_phases=[op,*[phases]*len(rings),ip]
        start_face=len(fresh_faces)
        for a,b,pa,pb in zip(loops,loops[1:],loop_phases,loop_phases[1:]):fresh_faces.extend(bridge(a,b,pa,pb))
        parts[letter]={'frontier_old_vertices':[len(outer),len(inner)],'new_patch_faces':len(fresh_faces)-start_face,'rings':len(rings),'ring_vertex_count':count}
    return points,fresh_faces,weights,parts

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
configs=[{'name':'harmonic_seated_lids','width':.01293,'upper':.00527,'lower':.00471,'tilt':.00077,'roll':1.88,'temple':1.15,'bias':2.6},
         {'name':'harmonic_supported_eye','width':.01266,'upper':.00512,'lower':.00468,'tilt':.00067,'roll':1.70,'temple':1.92,'bias':3.05},
         {'name':'harmonic_high_lid','width':.01307,'upper':.00550,'lower':.00476,'tilt':.00062,'roll':1.99,'temple':1.36,'bias':2.7}]
result=[];choices=[]
frame={'min':[-.537,-.2685,0],'max':[.537,.2685,1.79],'center':[0,0,.895],'size':[1.074,.537,1.79]}
for config in configs:
    points,added,weights,parts=make_regions(config)
    scratch=assemble(points,added,weights)
    bm=bmesh.new()
    try:
        bm.from_mesh(scratch)
        bad=sum(not e.is_manifold for e in bm.edges)
        winding=sum(e.is_manifold and not e.is_contiguous for e in bm.edges)
        area=sum(f.calc_area()<5e-13 for f in bm.faces)
    finally:bm.free()
    P=[p[i] for i in old_ids]+points
    F=old_faces+added
    T=BVHTree.FromPolygons(P,F)
    sets=[set(f) for f in F]
    seen=optical_coverage(T)
    ratio={k:round(seen[k]/n,4) if n>0 else None for k,n in orig_visible.items()}
    overlaps=sorted({tuple(sorted((a,b))) for a,b in T.overlap(T) if a!=b and max(a,b)>=len(retained) and sets[a].isdisjoint(sets[b])})
    stats={'config':config,'parts':parts,'boundary_or_nonmanifold':bad,'bad_winding':winding,'degenerate_faces':area,'new_region_raw_overlap_pairs':overlaps,'optical_coverage':ratio}
    result.append(stats)
    # Render anatomically plausible tests to identify the useful shape direction, with these metrics reported separately.
    if not bad and not winding and not area and len(overlaps)<35 and all(.72<(v or 0)<1.32 for k,v in ratio.items() if not k.endswith('side')):
        choices.append((len(overlaps),stats,points,added,weights,scratch))
    else:bpy.data.meshes.remove(scratch)
try:
    for _,m,points,added,weights,scratch in sorted(choices,key=lambda v:v[0])[:2]:
        body.data=scratch
        bpy.context.view_layer.update()
        name=m['config']['name']
        for label in ('clay','lookdev'):
            tag=name if label=='clay' else name+'_material'
            m[label]=bt.render_standard_views(scene,diagnostic_render_dir,tag,views=['face_front','face_side','face_three_quarter'],res=(480,600),samples=8,
                  focus_boxes=focus,use_gpu=True,mode=label,verify_framing=True,comparison_bounds=frame)['renders']
        m['transfer']={'retained_source_vertex_ids':old_ids,'retained_source_polygon_ids':retained,
              'added_world_vertices_m':[list(v) for v in points],'added_mesh_faces':added,'nearest_source_triangulation_and_barycentric_weights':weights}
finally:
    body.data=old_mesh
    for _,_,_,_,_,m in choices:bpy.data.meshes.remove(m)
    bpy.context.view_layer.update()
with open(report_path,'x') as f:json.dump({'source_covered_eye_rays':orig_visible,'trials':result},f,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'rendered':sum('clay' in q for q in result)}))
