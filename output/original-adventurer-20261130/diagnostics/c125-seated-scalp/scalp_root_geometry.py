from collections import Counter
from math import sin,cos,pi,exp
from statistics import median
from mathutils.kdtree import KDTree

crop=scene.objects['SM_Hair_CroppedScalp']
original_data=crop.data
old=mesh_eval(crop)
old_tree=old[-1]
ear_names=('SM_Ear_ConchaHelix_L','SM_Ear_ConchaHelix_R')
ear=[mesh_eval(scene.objects[n])[-1] for n in ear_names]
peaks=sorted(p,key=lambda v:v.z,reverse=True)[:20]
peak=sum(peaks,Vector())/len(peaks)
max_z=max(q.z for q in p)
min_out_z=sum(sorted(v.z for v in peaks)[3:-3])/14
assert 1.71<max_z<1.785,(max_z,peak)
N=96
rings=31
angles=[2*pi*i/N for i in range(N)]
directions=[Vector((sin(t),-cos(t),0)) for t in angles]
def blend(x,a,b):
    t=max(0.,min(1.,(x-a)/(b-a)))
    return t*t*(3-2*t)
def w(x,a,b,c,d):
    return blend(x,a,b)*(1-blend(x,c,d))
def medsum(rows):
    return sum(rows)/len(rows)
def ray_y(z,v):
    start=Vector((0,0,z))+v*.21
    return origin.ray_cast(start,-v,.42)[0]
means=[]
for z in (1.693,1.704,1.715,1.726):
    front=ray_y(z,Vector((0,-1,0)))
    back=ray_y(z,Vector((0,1,0)))
    if front is not None and back is not None:means.append(.5*(front.y+back.y))
assert means
base_cy=median(means)
def center(z):
    upper=blend(z,1.700,max_z-.001)
    return Vector((peak.x*upper,(1-upper)*base_cy+upper*peak.y,z))
def radial(tree,z,d):
    c=center(z)
    loc,n,f,dist=tree.ray_cast(c+d*.210,-d,.215)
    return (loc-c).dot(d) if loc is not None else None

formula=[]
source_gap=[]
for i,d in enumerate(directions):
    marks=[]
    times=[1.611+.00135*j for j in range(100)]
    for z in times:
        hair=radial(old_tree,z,d)
        head=radial(origin,z,d)
        marks.append(hair is not None and head is not None and hair>head+.00075)
    found=next((times[j] for j in range(len(marks)-7) if sum(marks[j:j+8])>=7 and marks[j]),None)
    alpha=min(angles[i],2*pi-angles[i])
    fallback=1.700-.081*blend(alpha,.30,pi)
    raw=found if found is not None else fallback
    around_ear=exp(-.5*((alpha-1.74)/.31)**2)
    skip=1.678+.003*around_ear
    found=max(raw,skip) if around_ear>.71 else raw
    formula.append(max(1.613,min(1.730,found)))
    source_gap.append(raw)
for _ in range(6):
    formula=[.19*formula[(i-1)%N]+.62*formula[i]+.19*formula[(i+1)%N] for i in range(N)]

hard_top=min(max(old[0],key=lambda q:q.z).z+.0010,max_z+.0044)
assert hard_top>=max_z+.0017,(hard_top,max_z)
shoulder_z=max_z-.0062
shoulder=[]
for i,d in enumerate(directions):
    rr=radial(origin,shoulder_z,d)
    if rr is None:rr=radial(origin,shoulder_z-.005,d)
    assert rr is not None and rr>0
    shoulder.append(rr)
# We use the same radial sectors for both sheets. The inner radius is strictly
# less than the outer radius at every shared height, with welded closed poles.
def planned(variant):
    shell_thickness,front,ear_bias,detail=variant
    points=[]
    cuts=[]
    for i,t in enumerate(angles):
        alpha=min(t,2*pi-t)
        helix=exp(-.5*((alpha-1.72)/.30)**2)
        cuts.append(min(1.729,formula[i]+front*exp(-.5*(alpha/.39)**2)+ear_bias*helix))
    for side in ('exterior','interior'):
        for r in range(rings):
            frac=r/rings
            for i,d in enumerate(directions):
                z=cuts[i]+(hard_top-cuts[i])*frac
                if z<shoulder_z:
                    near=[radial(origin,z,directions[(i+k)%N]) for k in (-1,0,1)]
                    near=[n for n in near if n is not None and n>0]
                    radius=median(near) if near else shoulder[i]
                    exact_skull=radial(origin,z,d)
                    if exact_skull is not None and exact_skull>0:
                        radius=max(radius,exact_skull)
                    over=radial(old_tree,z,d)
                    lift=shell_thickness*(.8+.28*blend(z,1.677,1.733))
                    if over is not None and z>1.717:lift=max(.00155,min(lift,over-radius+.00125))
                    cut_clearance=.00064
                    fine=detail*(.52*sin(24*angles[i]+57*(z-1.670))+.48*cos(39*angles[i]+88*(z-1.670)))
                    radius+=cut_clearance+(lift-cut_clearance)*blend(z,cuts[i],cuts[i]+.0075)+fine*w(z,cuts[i],cuts[i]+.006,shoulder_z-.010,shoulder_z)
                else:
                    t=(z-shoulder_z)/(hard_top-shoulder_z)
                    radius=(shoulder[i]+shell_thickness*.94)*max(.0000005,1-t*t)**.53
                if side=='interior':radius=max(radius*.63,radius-.0043)
                points.append(center(z)+d*radius)
    outer_pole=len(points);points.append(center(hard_top))
    inner_pole=len(points)
    minimum_step=min((hard_top-z)/rings for z in cuts)
    inner_tip=hard_top-min(.00135,minimum_step*.52)
    points.append(center(inner_tip))
    def idx(inner,r,i):
        return (int(inner)*N*rings)+r*N+(i%N)
    quads=[];uvs=[]
    mark=[(0.,.630),(.663,.981)]
    def uv_strip(inner,i,r):
        a,b=mark[int(inner)]
        return a+(b-a)*(i/N),.040+.82*(r/rings)
    def quad(ids,uv,flip=False):
        quads.append(tuple(reversed(ids)) if flip else tuple(ids))
        uvs.append(tuple(reversed(uv)) if flip else tuple(uv))
    for inner,pole in ((False,outer_pole),(True,inner_pole)):
        for r in range(rings-1):
            for i in range(N):
                coords=[(i,r),(i+1,r),(i+1,r+1),(i,r+1)]
                quad([idx(inner,iy,ix) for ix,iy in coords],[uv_strip(inner,ix,iy) for ix,iy in coords],inner)
        for i in range(N):
            r=rings-1
            base=[uv_strip(inner,i,r),uv_strip(inner,i+1,r)]
            top_u=sum(u for u,v in base)/2
            quad([idx(inner,r,i),idx(inner,r,i+1),pole],base+[(top_u,.89)],inner)
    for i in range(N):
        u0=i/N;u1=(i+1)/N
        quad([idx(False,0,i+1),idx(False,0,i),idx(True,0,i),idx(True,0,i+1)],
             [(u1,.915),(u0,.915),(u0,.963),(u1,.963)])
    return (points,quads,uvs,cuts)

def setup_data(name,world,loops,uvs):
    inverse=crop.matrix_world.inverted()
    rows=[inverse@q for q in world]
    mesh=bpy.data.meshes.new(name)
    mesh.from_pydata(rows,[],loops)
    mesh.update()
    assert not mesh.validate(),name
    for m in original_data.materials:mesh.materials.append(m)
    bm=bmesh.new()
    try:
        bm.from_mesh(mesh)
        assert not any(not e.is_manifold for e in bm.edges)
        bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
        assert bm.calc_volume(signed=True)>0
        bm.to_mesh(mesh)
    finally:bm.free()
    mesh.update()
    layer=mesh.uv_layers.new(name=original_data.uv_layers.active.name if original_data.uv_layers.active else 'UV_CroppedScalp')
    mapping={tuple(sorted(f)):dict(zip(f,uv)) for f,uv in zip(loops,uvs)}
    for f in mesh.polygons:
        f.use_smooth=True
        route=mapping[tuple(sorted(f.vertices))]
        for i,v in zip(f.loop_indices,f.vertices):layer.data[i].uv=route[v]
    return mesh

def self_overlaps(mesh_row):
    pts,tri,ids,polys,tree=mesh_row
    sets=[set(f) for f in polys]
    return {tuple(sorted((ids[i],ids[j]))) for i,j in tree.overlap(tree)
            if ids[i]!=ids[j] and sets[ids[i]].isdisjoint(sets[ids[j]])}
def map_visibility(T):
    exposed={}
    ear_visibility={}
    for side,E in zip((1,-1),ear):
        points=0; crop_rays=0
        d=Vector((-side,0,0))
        for y in range(-46,85):
            for z in range(1619,1723):
                start=Vector((side*.178,y*.001,z*.001))
                h=origin.ray_cast(start,d,.2)[3]
                c=T.ray_cast(start,d,.2)[3]
                e=E.ray_cast(start,d,.2)[3]
                if (h is not None and c is not None and c+.00012<h):
                    crop_rays+=1
                if e is not None and (h is None or e+.000030<h) and (c is None or e+.000030<c):
                    points+=1
        exposed[str(side)]=crop_rays
        ear_visibility[str(side)]=points
    return {'profile_coverage_rays':exposed,'visible_isolated_ear_rays':ear_visibility}

options={
  'trimmed_crown_and_temple':(.00255,.000,.0020,.000093),
  'seated_clean_cropped_hair':(.00267,.00030,.00225,.000080),
}
initial=map_visibility(old_tree)
out={}
trial_mesh=None
frame={'min':[-.537,-.2685,0],'max':[.537,.2685,1.79],'center':[0,0,.895],'size':[1.074,.537,1.79]}
try:
    old_totals=len(self_overlaps(old))
    for name,conf in options.items():
        points,loops,uv,cuts=planned(conf)
        trial_mesh=setup_data('TMP_'+name,points,loops,uv)
        crop.data=trial_mesh
        bpy.context.view_layer.update()
        actual=mesh_eval(crop)
        crossings=len(self_overlaps(actual))
        seen=map_visibility(actual[-1])
        geometry={'vertex_count':len(points),'polygon_count':len(loops),'new_nonadjacent_self_pairs':crossings,'profile_survey':seen,
          'cut_radii_z_mm':[z*1000 for z in cuts],'native_top_mm':1000*max(q.z for q in actual[0])}
        if not crossings:
            geometry['clay']=bt.render_standard_views(scene,diagnostic_render_dir,name,views=['face_front','face_side','face_three_quarter'],
                    res=(480,600),samples=8,focus_boxes=bc.face_focus_boxes(scene),use_gpu=True,mode='clay',verify_framing=True,
                    comparison_bounds=frame)['renders']
            geometry['material']=bt.render_standard_views(scene,diagnostic_render_dir,name+'_material',
                    views=['face_side','face_three_quarter'],res=(480,600),samples=8,focus_boxes=bc.face_focus_boxes(scene),
                    use_gpu=True,mode='lookdev',verify_framing=True,comparison_bounds=frame)['renders']
            geometry['vertices_local_m']=[[round(x,8) for x in v.co] for v in trial_mesh.vertices]
            geometry['polygons']=[list(q.vertices) for q in trial_mesh.polygons]
            geometry['loop_uv']=[list(v.uv) for v in trial_mesh.uv_layers.active.data]
            kdt=KDTree(len(old[0]))
            for i,v in enumerate(old[0]):kdt.insert(v,i)
            kdt.balance()
            geometry['nearest_previous_vertices']=[kdt.find(v)[1] for v in actual[0]]
        out[name]=geometry
        crop.data=original_data
        bpy.data.meshes.remove(trial_mesh)
        trial_mesh=None
    with open(report_path,'x') as f:
        json.dump({'baseline_profile':initial,'baseline_raw_self_pairs':old_totals,'source_hairline_z_mm':[z*1000 for z in source_gap],
                   'source_crown_z_mm':max(q.z for q in old[0])*1000,'trials':out},f,separators=(',',':'))
finally:
    crop.data=original_data
    bpy.context.view_layer.update()
    if trial_mesh is not None and trial_mesh.users==0:bpy.data.meshes.remove(trial_mesh)
print('__ORCH_JSON__:'+json.dumps({'vertices':len(old[0]),'faces':len(old[3]),'rendered':sum('clay' in r for r in out.values())}))
