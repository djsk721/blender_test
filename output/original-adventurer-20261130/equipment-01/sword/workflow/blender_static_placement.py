from itertools import product
from math import radians,sin,cos
from mathutils.bvhtree import BVHTree

obstacles=['SM_BaseBody','SM_Top_SplitWeatherCoat','SM_Belt_CrossbodyHarness','SM_Belt_WaistAnchor']
obstacles += [o.name for o in scene.objects if o.type=='MESH' and any(token in o.name for token in ('Satchel','Pauldron','Lame'))]
assert len(obstacles)>=7,obstacles
obstacles=sorted(set(obstacles))
def full_mesh(obj):
    ev=obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    m=ev.to_mesh()
    try:
        m.calc_loop_triangles()
        return ([ev.matrix_world@v.co for v in m.vertices],[tuple(f.vertices) for f in m.loop_triangles])
    finally:ev.to_mesh_clear()
def tree_of(row):
    return BVHTree.FromPolygons(*row,all_triangles=True)
stock={name:tree_of(full_mesh(scene.objects[name])) for name in obstacles}
points=[];faces=[]
for name in obstacles:
    pts,ts=full_mesh(scene.objects[name])
    base=len(points);points.extend(pts);faces.extend(tuple(base+i for i in t) for t in ts)
target=tree_of((points,faces))

keep={o.name for o in scene.objects}
with bpy.data.libraries.load(sword_source,link=False) as (old,new):
    assert 'COL_Tarin_HookedSword' in old.collections
    new.collections=['COL_Tarin_HookedSword']
prop=new.collections[0]
scene.collection.children['COL_Export'].children.link(prop)
meshes=sorted((o for o in prop.all_objects if o.type=='MESH'),key=lambda x:x.name)
pivot=next(o for o in prop.all_objects if o.type=='EMPTY' and o.parent is None)
assert len(meshes)>=5 and not any(o.name in keep for o in meshes)
bpy.context.view_layer.update()
source_bounds={o.name:full_mesh(o) for o in meshes}
local=[v for vs,_ in source_bounds.values() for v in vs]
# Keep all source vertices and all triangle centres for the decisive check.
probes=local+[sum((pts[i] for i in tr),Vector((0,0,0)))/3 for pts,ts in source_bounds.values() for tr in ts]
sample=probes[::max(1,len(probes)//4400)]
out_axis=Vector((0,-1,0))
clearance=.006

def lean(angle,splay):
    angle=radians(angle)
    zz=Vector((sin(angle),splay,-cos(angle))).normalized()
    yy=(Vector((0,1,0))-zz*zz.y).normalized()
    xx=yy.cross(zz).normalized()
    return Matrix((xx,yy,zz)).transposed()
ray_cache={}
def cast(x,z):
    k=(round(x,6),round(z,6))
    if k not in ray_cache:
        q=target.ray_cast(Vector((x,.62,z)),out_axis,1.18)[0]
        ray_cache[k]=q.y if q is not None else None
    return ray_cache[k]
def posterior_need(rot,x,z,items):
    needs=[]
    for src in items:
        q=rot@src;wx=x+q.x;wz=z+q.z
        y=cast(wx,wz)
        if y is not None:needs.append(y+clearance-q.y)
    return max(needs,default=.115)

options=[]
for angle,x,z,splay in product((29,35,41,47),(-.175,-.156,-.137),(1.397,1.435,1.472),(-.025,.055)):
    rot=lean(angle,splay)
    y=posterior_need(rot,x,z,sample)
    point=Vector((x,y,z))
    rest=[]
    for ah in (.126,.324):
        q=rot@Vector((0,-.005,ah))+point
        skin=cast(q.x,q.z)
        rest.append((q.y-skin) if skin is not None else .15)
    score=y+.31*sum(rest)+.04*abs(angle-37)/10
    options.append((score,angle,x,z,splay,y,rest))
options.sort()
result=None
for _,angle,x,z,splay,estimate,rests in options[:12]:
    rot=lean(angle,splay)
    full_y=posterior_need(rot,x,z,probes)
    point=Vector((x,full_y,z))
    pivot.matrix_world=Matrix.Translation(point)@rot.to_4x4()
    bpy.context.view_layer.update()
    moved=[(o.name,tree_of(full_mesh(o))) for o in meshes]
    overlaps={item:sum(len(B.overlap(tree)) for _,B in moved) for item,tree in stock.items()}
    if any(overlaps.values()):continue
    local_geometry={o.name:full_mesh(o)[0] for o in meshes}
    min_dist={}
    for name,tree in stock.items():
        values=[d for points in local_geometry.values() for v in points if (d:=tree.find_nearest(v,.37)[3]) is not None]
        min_dist[name]=min(values)*1000 if values else None
    rests=[]
    for label,t in (('upper_rest',.126),('lower_rest',.324)):
        weapon=rot@Vector((0,-.005,t))+point
        coat_q=stock['SM_Top_SplitWeatherCoat'].ray_cast(Vector((weapon.x,.62,weapon.z)),out_axis,1.18)[0]
        contact=stock['SM_Belt_CrossbodyHarness'].find_nearest(weapon,.27)[0]
        rests.append({'name':label,'world_blade_anchor_mm':list(weapon*1000),'direct_rear_coat_gap_mm':1000*(weapon.y-coat_q.y) if coat_q is not None else None,
            'harness_nearest_attachment_world_mm':list(contact*1000) if contact is not None else None,
            'harness_centroid_to_blade_mm':(1000*(weapon-contact).length if contact is not None else None)})
    tip=rot@max(local,key=lambda q:q.z)+point
    result={'sword_root_matrix':[list(r) for r in pivot.matrix_world], 'hilt_mm':list(point*1000),'tip_mm':list(tip*1000),
         'back_diagonal_angle_deg':angle,'tested_placement_count':len(options),'surface_control_ray_count':len(probes),
         'clearance_sampled_axis_mm':clearance*1000,'obstacles':obstacles,'minimum_sample_distances_mm':min_dist,
         'intersecting_bvh_triangle_pairs':overlaps,'prospective_carrier_rest_anchors':rests,
         'scope':'fixed neutral pose of current character checkpoint','animated_motion_verified':False}
    break
assert result is not None
bounds={'min':[-.537,-.2685,0],'max':[.537,.2685,1.79],'center':[0,0,.895],'size':[1.074,.537,1.79]}
frames=bt.render_standard_views(scene,diagnostic_render_dir,'mounted_preview',views=['rear','side','three_quarter'],
    res=(560,720),samples=12,use_gpu=True,mode='lookdev',verify_framing=True,comparison_bounds=bounds)['renders']
result['preview_renders']=frames
with open(report_path,'x') as f:json.dump(result,f,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(probes),'faces':sum(len(t) for _,t in source_bounds.values()),'static_fit':True}))
