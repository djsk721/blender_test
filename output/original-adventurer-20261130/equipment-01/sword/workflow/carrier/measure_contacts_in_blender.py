from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree
from math import sin,cos,pi

spec=json.load(open(handoff_path))
approved=json.load(open(approved_path))
assert approved['standalone_visual_gate']=='PASS' and spec['neutral_pose_clearance']=='PASS'
with bpy.data.libraries.load(sword_path,link=False) as (src,dst):
    assert 'COL_Tarin_HookedSword' in src.collections
    dst.collections=['COL_Tarin_HookedSword']
asset=dst.collections[0]
scene.collection.children['COL_Export'].children.link(asset)
root=next(o for o in asset.all_objects if o.type=='EMPTY' and o.parent is None)
main=next(o for o in asset.all_objects if o.type=='MESH' and o.name=='SM_Acc_Tarin_HookedSword')
root.matrix_world=Matrix(spec['sword_root_matrix_world'])
bpy.context.view_layer.update()
blade=[]
tri_mesh=mesh_eval(main)
blade=[root.matrix_world.inverted()@v for v in tri_mesh[0]]
tris=tri_mesh[1]
bz=[v.z for v in blade]
obstacles=['SM_BaseBody','SM_Top_SplitWeatherCoat','SM_Belt_CrossbodyHarness','SM_Belt_WaistAnchor']
obstacles+=sorted(o.name for o in scene.objects if o.type=='MESH' and any(k in o.name for k in ('Satchel','Lame','Pauldron')))
stock={n:mesh_eval(scene.objects[n])[-1] for n in sorted(set(obstacles))}
harness=stock['SM_Belt_CrossbodyHarness']
coat=stock['SM_Top_SplitWeatherCoat']
M=root.matrix_world
def ext_at(station):
    points=[]
    for tri in tris:
        for i,j in zip(tri,tri[1:]+tri[:1]):
            a,b=blade[i],blade[j]
            if min(a.z,b.z)<=station<max(a.z,b.z):
                q=a.lerp(b,(station-a.z)/(b.z-a.z))
                points.append(q)
    assert points,station
    return [[min(p[i] for p in points),max(p[i] for p in points)] for i in (0,1)]

def floor_at(x,z,allowed):
    start=Vector((x,.55,z))
    seen={}
    for name in allowed:
        p,n,idx,d=stock[name].ray_cast(start,Vector((0,-1,0)),.95)
        if p is not None:
            seen[name]={'point_m':list(p),'normal':list(n),'depth_m':d}
    return min(seen,key=lambda k:seen[k]['depth_m']) if seen else None,seen

entries={}
for row in spec['prospective_two_point_carrier_anchors']:
    name=row['name']
    s=row['blade_axis_station_mm']*.001
    sections={str(round(d*1000)):[round(x,7) for r in ext_at(s+d) for x in r] for d in (-.012,-.008,-.004,0,.004,.008,.012)}
    try_band=[ext_at(s+d) for d in (-.007,-.003,0,.003,.007)]
    bx0=min(r[0][0] for r in try_band);bx1=max(r[0][1] for r in try_band)
    by0=min(r[1][0] for r in try_band);by1=max(r[1][1] for r in try_band)
    cx=.5*(bx0+bx1)
    seat=M@Vector((cx,by0-.0035,s))
    raw=Vector(row['harness_nearest_attachment_world_mm'])*.001
    # Measure nearby points on the actual rear strap, aiming for its interior.
    seats=[]
    for i in range(-9,10):
        for j in range(-9,10):
            x=raw.x+i*.0015;z=raw.z+j*.0015
            hh=harness.ray_cast(Vector((x,.55,z)),Vector((0,-1,0)),.60)
            if hh[0] is None or hh[0].y<.04:continue
            p,n,_,_=hh
            if n.y<.38:continue
            dist=(seat-p).length
            score=dist+.75*(1-n.y)*.014
            allowed=True
            for dx,dz in ((.004,0),(-.004,0),(0,-.004),(0,.004)):
                hit=harness.ray_cast(Vector((x+dx,.55,z+dz)),Vector((0,-1,0)),.60)[0]
                if hit is None or hit.y<.04:allowed=False;break
            if allowed:
                seats.append((score,p,n))
    assert seats,name
    _,pin,n=min(seats,key=lambda w:w[0])
    planar=Vector((seat.x-pin.x,0,seat.z-pin.z))
    transverse=Vector((planar.z,0,-planar.x)).normalized()
    route=[]
    for i in range(13):
        t=i/12
        center=pin.lerp(seat,t)
        ceiling=[]
        for w in (-.006,0,.006):
            q=center+transverse*w
            hit,d=floor_at(q.x,q.z,stock.keys())
            if hit is not None:
                ceiling.append(d[hit]['point_m'][1])
        top=max(ceiling,default=.0)
        default=pin.y*(1-t)+seat.y*t+.004*sin(pi*t)
        center.y=max(default,top+.0036) if 0<i<12 else (pin.y+.0016 if i==0 else seat.y)
        route.append([round(j,7) for j in center])
    entries[name]={'z_station_in_blade_local_m':s,'cross_sections_at_offsets_mm':sections,
        'engagement_band_union_local_bounds_m':[[bx0,bx1],[by0,by1]],
        'strap_measured_center_m':list(pin),'strap_surface_normal':list(n),'belt_to_blade_centerline_world_m':route,
        'belt_bridge_width_direction_world':list(transverse),
        'collar_attach_back_world_m':list(seat),'strap_to_collar_distance_m':(pin-seat).length}
with open(report_path,'x') as out:
    json.dump({'source_character_checkpoint':source_checkpoint,'blade_named_object':main.name,'tested_obstacles':list(stock),
        'root_matrix_world':spec['sword_root_matrix_world'],'blade_bounds_z_m':[min(bz),max(bz)],'rest_geometry':entries},out,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(blade),'faces':len(tris),'measured_rests':len(entries)}))
