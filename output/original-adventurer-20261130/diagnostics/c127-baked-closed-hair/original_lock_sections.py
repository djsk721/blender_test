from math import sin,cos,pi
from statistics import median

def normalized_axis(points):
    mean=sum(points,Vector())/len(points)
    centred=[p-mean for p in points]
    axis=Vector((.33,.51,.84)).normalized()
    for _ in range(72):
        axis=sum((q*axis.dot(q) for q in centred),Vector()).normalized()
    if axis.z<0:axis=-axis
    cross=Vector((0,0,1)) if abs(axis.z)<.92 else Vector((0,1,0))
    u=axis.cross(cross).normalized()
    v=axis.cross(u).normalized()
    return mean,axis,u,v

names=('SM_Hair_CrownRoll','SM_Hair_BrowRoll','SM_Hair_NapeRoll')
answer={}
for name in names:
    ob=scene.objects[name]
    coords,tris,ids,faces,tree=mesh_eval(ob)
    mean,axis,u,v=normalized_axis(coords)
    progress=[axis.dot(q-mean) for q in coords]
    low,high=min(progress),max(progress)
    ru=[u.dot(q-mean) for q in coords]
    rv=[v.dot(q-mean) for q in coords]
    rows=[]
    for k in range(1,40):
        t=k/40
        offset=low+(high-low)*t
        knot=[]
        for face in tris:
            if min(progress[i] for i in face)>=offset or max(progress[i] for i in face)<=offset:continue
            for a,b in zip(face,face[1:]+face[:1]):
                x,z=progress[a],progress[b]
                if min(x,z)<offset<max(x,z):
                    fac=(offset-x)/(z-x)
                    hit=coords[a].lerp(coords[b],fac)
                    knot.append((u.dot(hit-mean),v.dot(hit-mean)))
        assert knot,(name,t)
        ux=median(q[0] for q in knot);vx=median(q[1] for q in knot)
        center=mean+axis*offset+u*ux+v*vx
        radii=[]
        for i in range(144):
            pos=2*pi*i/144
            direction=(u*cos(pos)+v*sin(pos)).normalized()
            hit,normal,face,depth=tree.ray_cast(center+direction*.14,-direction,.17)
            width=(hit-center).dot(direction) if hit is not None else None
            radii.append(width*1000 if width is not None else None)
        rows.append({'fraction':t,'axis_offset_m':offset,'center_world_m':list(center),
                     'two_dimensional_center_relative_m':[ux,vx],'outer_radii_mm':radii,
                     'outer_ray_miss_count':sum(r is None or r<=0 for r in radii),
                     'triangle_plane_intersections':len(knot)})
    extrema={k:list((max if extreme else min)(coords,key=lambda a:a[i])) for k,i,extreme in
          (('low_x',0,False),('high_x',0,True),('front',1,False),('rear',1,True),('base',2,False),('crown',2,True))}
    answer[name]={'stored_point_count':len(coords),'stored_polygon_count':len(faces),'axis_origin_world_m':list(mean),'orthogonal_axes':[list(axis),list(u),list(v)],
                  'axis_extent_m':[low,high],'boundary_extremal_points_world_m':extrema,'cross_section_samples':rows,
                  'source_native_mesh_data':ob.data.name,'material_names':[m.name for m in ob.data.materials if m],
                  'primary_uv_name':ob.data.uv_layers.active.name if ob.data.uv_layers.active else None}
with open(report_path,'x') as f:json.dump(answer,f,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'profile_meshes':len(answer)}))
