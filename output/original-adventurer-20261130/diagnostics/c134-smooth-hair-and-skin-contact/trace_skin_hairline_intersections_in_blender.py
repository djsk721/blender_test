from collections import Counter,defaultdict
from itertools import product
from statistics import median
from pathlib import Path

camdata=bpy.data.cameras.new('Hair_Seat_Ray_Diagnostic')
cam=bpy.data.objects.new(camdata.name,camdata)
scene.collection.objects.link(cam)
width,height=480,600
scene.render.resolution_x=width
scene.render.resolution_y=height
scene.render.resolution_percentage=100
tops={o.name:mesh_eval(o) for o in scene.objects if o.type=='MESH' and o.name.startswith('SM_Hair_') and not o.hide_render}
mesh_names={'SM_BaseBody':(p,tri,tri_ids,faces,origin)}|tops
frame=bc.face_focus_boxes(scene)
def scan(view,bounds):
    target=Vector(frame[view]['target'])
    offset=Vector(frame[view]['offset'])
    cam.location=target+offset
    cam.rotation_euler=(-offset).to_track_quat('-Z','Y').to_euler()
    camdata.lens=frame[view]['lens']
    bpy.context.view_layer.update()
    quad=camdata.view_frame(scene=scene)
    x0,x1=min(v.x for v in quad),max(v.x for v in quad)
    y0,y1=min(v.y for v in quad),max(v.y for v in quad)
    rot=cam.matrix_world.to_3x3()
    position=cam.matrix_world.translation
    left,right,low,high=bounds
    rays={}
    for x,y in product(range(left,right),range(low,high)):
        d=(rot@Vector((x0+(x+.5)*(x1-x0)/width,y0+(y+.5)*(y1-y0)/height,quad[0].z))).normalized()
        locs=[]
        for name,(vs,ts,ids,fs,tree) in mesh_names.items():
            pt,n,rank,dep=tree.ray_cast(position,d,1.4)
            if pt is not None:locs.append((dep,name,pt,ids[rank]))
        rays[x,y]=sorted(locs,key=lambda row:row[0])
    surface=Counter(r[0][1] for r in rays.values() if r)
    open_pockets=[]
    hair_interior={}
    for (x,y),hit in rays.items():
        if len(hit)<2 or hit[0][1]!='SM_BaseBody' or not any(n.startswith('SM_Hair_') for d,n,q,i in hit[1:]):continue
        near=[rays.get((x+i,y+j),[]) for i,j in product((-2,-1,0,1,2),repeat=2)
             if (i or j) and i*i+j*j<=5]
        count=sum(bool(a and a[0][1].startswith('SM_Hair_')) for a in near)
        if count<6:continue
        front=hit[0]
        skin_to_cap_mm=1000*(hit[1][0]-front[0])
        row={'pixel':[x,y],'near_visible_hair_pixels':count,'skin_to_cover_depth_mm':skin_to_cap_mm,
             'head_world_mm':list(front[2]*1000),'head_face':front[3],'cover_mesh':hit[1][1],'cover_face':hit[1][3]}
        if count>11:open_pockets.append(row)
        else:hair_interior[x,y]=row
    examples={}
    for x,y in product((201,207,291,294,297,300,351,354,357,360), (366,370,374,378,382,386,390)):
        if view!='face_side':continue
        pack=rays.get((x,y),[])
        if not pack:continue
        examples[f'{x},{y}']=[{'mesh':n,'world_mm':list(q*1000),'face':i} for a,n,q,i in pack]
    return {'captured_surfaces':dict(surface),'head_reaches_outside_the_hair':sorted(open_pockets,key=lambda e:(e['near_visible_hair_pixels'],e['skin_to_cover_depth_mm']),reverse=True),
            'transitional_pixels':len(hair_interior),'named_pixel_witnesses':examples}

try:
    result={'profile':scan('face_side',(169,383,341,419)),
            'near_three_quarter':scan('face_three_quarter',(216,398,340,430)),
            'front':scan('face_front',(71,413,363,446))}
    with open(report_path,'x') as f:json.dump(result,f,separators=(',',':'))
finally:
    bpy.data.objects.remove(cam,do_unlink=True)
    bpy.data.cameras.remove(camdata)
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'hair_pieces':len(tops)}))
