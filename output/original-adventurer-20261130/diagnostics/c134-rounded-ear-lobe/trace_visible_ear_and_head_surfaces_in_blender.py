from collections import Counter,defaultdict
from itertools import product
from statistics import median
from bpy_extras.object_utils import world_to_camera_view

ears={side:scene.objects['SM_Ear_ConchaHelix_'+side] for side in ('L','R')}
covers={o.name:mesh_eval(o) for o in scene.objects if o.type=='MESH' and not o.hide_render and
        (o.name.startswith(('SM_Ear_','SM_Hair_','SM_Brow')) or o==body)}
data=bpy.data.cameras.new('Face_Contact_Diagnostic')
cam=bpy.data.objects.new('Face_Contact_Diagnostic',data)
scene.collection.objects.link(cam)
data.type='PERSP'
focus=bc.face_focus_boxes(scene)
w,h=960,1200
scene.render.resolution_x=w
scene.render.resolution_y=h
scene.render.resolution_percentage=100
scene.render.pixel_aspect_x=scene.render.pixel_aspect_y=1.
names=list(covers)
def classify(view,side,offset_override=None):
    ear_name=ears[side].name
    ear=covers[ear_name]
    detail=focus[view]
    offset=Vector(detail['offset'])
    if offset_override:
        offset.x=abs(offset.x)*(1 if side=='L' else -1)
    cam.location=Vector(detail['target'])+offset
    cam.rotation_euler=(-offset).to_track_quat('-Z','Y').to_euler()
    data.lens=float(detail['lens'])
    bpy.context.view_layer.update()
    frame=data.view_frame(scene=scene)
    x0,x1=min(a.x for a in frame),max(a.x for a in frame)
    y0,y1=min(a.y for a in frame),max(a.y for a in frame)
    bounds=[(min(q[i] for q in ear[0]),max(q[i] for q in ear[0])) for i in range(3)]
    coords=[world_to_camera_view(scene,cam,Vector(q)) for q in product(*bounds)]
    minx=max(0,int(min(v.x for v in coords)*w)-14);maxx=min(w-1,int(max(v.x for v in coords)*w)+14)
    miny=max(0,int(min(v.y for v in coords)*h)-14);maxy=min(h-1,int(max(v.y for v in coords)*h)+14)
    rot=cam.matrix_world.to_3x3()
    start=cam.matrix_world.translation
    ray_info={}
    for u,v in product(range(minx,maxx+1),range(miny,maxy+1)):
        d=(rot@Vector((x0+(u+.5)*(x1-x0)/w,y0+(v+.5)*(y1-y0)/h,frame[0].z))).normalized()
        q,n,idx,depth=ear[-1].ray_cast(start,d,1.4)
        if q is None:continue
        seen=[(depth,ear_name,q,idx)]
        for name,(pp,tt,ids,ff,bvh) in covers.items():
            if name==ear_name:continue
            probe,_,j,t=bvh.ray_cast(start,d,1.4)
            if probe is not None:seen.append((t,name,probe,j))
        hit=min(seen,key=lambda row:row[0])
        ray_info[(u,v)]=(seen[0],hit)
    outer=set(ray_info)
    vis={k for k,(ear,hit) in ray_info.items() if ear[1]==hit[1]}
    def boundary(region):
        return {k for k in region if any((k[0]+i,k[1]+j) not in region for i,j in ((1,0),(-1,0),(0,1),(0,-1)))}
    front=boundary(vis)
    outside=boundary(outer)
    vertices=defaultdict(set)
    boxes=defaultdict(list)
    counts=Counter()
    edge_examples=defaultdict(list)
    lower_front=defaultdict(list)
    for pix,(q,hit) in ray_info.items():
        d0,name0,p0,fi0=q
        d1,name1,p1,fi1=hit
        zregion='lower' if p0.z<1.64 else 'upper'
        counts[zregion+'/'+name1]+=1
        if pix in front and pix not in outside and p0.z<1.646:
            lower_front[round(p0.z*1000,1)].append((list(pix),fi0))
        if name1==name0:continue
        if p0.z<1.648:
            vertices[name1].update(covers[name1][3][covers[name1][2][fi1]])
        boxes[zregion+'/'+name1].append([round(x*1000,3) for x in p0]+[round((d0-d1)*1000,3)])
        if pix in outside or any((pix[0]+i,pix[1]+j) in front for i,j in ((1,0),(-1,0),(0,1),(0,-1))):
            edge_examples[zregion+'/'+name1].append({'pixel':list(pix),'ear_world_mm':[round(x*1000,3) for x in p0],
                'blocking_world_mm':[round(x*1000,3) for x in p1],'depth_mm':round((d0-d1)*1000,3),'face':covers[name1][2][fi1]})
    return {'pixel_resolution':[w,h],'object_counts':dict(counts),'lower_occluding_mesh_vertices':{k:sorted(v) for k,v in vertices.items()},
        'occluder_ranges_mm':{k:[[min(r[i] for r in v),max(r[i] for r in v),round(median(r[i] for r in v),3)] for i in range(4)] for k,v in boxes.items()},
        'occlusion_edge_examples':{n:sorted(v,key=lambda q:q['depth_mm'],reverse=True)[:12] for n,v in edge_examples.items()},
        'lower_visible_boundary_count':sum(len(t) for t in lower_front.values()),'ear_pixel_count':len(outer),'visible_ear_pixels':len(vis)}
def distribution(side):
    o=ears[side];pts=covers[o.name][0]
    assert len(pts)==770
    return [{'ring':i,'world_xyz_mm':[[round(fn(v[j] for v in pts[i*64:i*64+64])*1000,3) for fn in (min,median,max)] for j in range(3)]} for i in range(12)]
try:
    result={side:{'profile':classify('face_side',side,True),'three_quarter':classify('face_three_quarter',side,True),
                  'ear_loft_world_coordinates_mm':distribution(side)} for side in ears}
    result['meshes']={n:{'vertex_count':len(q[0]),'polygon_count':len(q[3])} for n,q in covers.items()}
    with open(report_path,'x') as f:json.dump(result,f,indent=2)
finally:
    bpy.data.objects.remove(cam,do_unlink=True)
    bpy.data.cameras.remove(data)
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'ears':len(ears)}))
