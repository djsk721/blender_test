from collections import Counter, defaultdict
from pathlib import Path

assert len(p)==13102 and len(faces)==14398
specs={
 'eyes_three_quarter':{'target':(0,-.054,1.655),'offset':(.145,-.265,.012),'lens':78.,
                      'points':{'opposite_scar':(166,203),'near_brow_step':(411,224),'near_outer_cheek_mark':(544,391)}},
 'eyes_far_quarter':{'target':(0,-.053,1.655),'offset':(-.178,-.231,.008),'lens':78.,
                     'points':{'scar_control':(245,191),'outer_orbit_mark':(64,284),'nasal_cheek_mark':(333,368)}},
}
materials={}
neighbors=defaultdict(set)
native=body.data
for obj in scene.objects:
    if obj.type=='MESH':
        materials[obj.name]=[m.name if m else None for m in obj.data.materials]
for i,loop in enumerate(faces):
    for v in loop:
        neighbors[v].add(i)
normals=[]
for face in faces:
    facesides=list(face)
    n=Vector()
    for i in range(1,len(facesides)-1):
        n+=(p[facesides[i]]-p[facesides[0]]).cross(p[facesides[i+1]]-p[facesides[0]])
    normals.append(n.normalized() if n.length else n)
face_sets=[set(f) for f in faces]
contacts=defaultdict(set)
for a,b in origin.overlap(origin):
    i,j=tri_ids[a],tri_ids[b]
    if i!=j and face_sets[i].isdisjoint(face_sets[j]):
        contacts[i].add(j)
        contacts[j].add(i)
h,w=624,672
scene.render.resolution_x=w
scene.render.resolution_y=h
scene.render.resolution_percentage=100
report={}
for name,q in specs.items():
    center=Vector(q['target'])
    offset=Vector(q['offset'])
    data=bpy.data.cameras.new('TMP portrait mark rays')
    camera=bpy.data.objects.new('TMP portrait mark rays',data)
    scene.collection.objects.link(camera)
    camera.location=center+offset
    camera.rotation_euler=(-offset).to_track_quat('-Z','Y').to_euler()
    data.type='PERSP'
    data.lens=q['lens']
    bpy.context.view_layer.update()
    frame=data.view_frame(scene=scene)
    xmin,xmax=min(v.x for v in frame),max(v.x for v in frame)
    ymin,ymax=min(v.y for v in frame),max(v.y for v in frame)
    rot=camera.matrix_world.to_3x3()
    cam=camera.matrix_world.translation
    depsgraph=bpy.context.evaluated_depsgraph_get()
    try:
        found={}
        for label,(cx,cy) in q['points'].items():
            pixels=[]
            for y in range(cy-9,cy+10):
                for x in range(cx-9,cx+10):
                    view_dir=Vector((xmin+(x+.5)*(xmax-xmin)/w,ymin+(h-y-.5)*(ymax-ymin)/h,frame[0].z))
                    ray=(rot@view_dir).normalized()
                    ok,point,n,face,obj,_=scene.ray_cast(depsgraph,cam,ray,distance=1.2)
                    m,normal,triangle,depth=origin.ray_cast(cam,ray,1.2)
                    if m is None:
                        continue
                    pixels.append({'pixel':[x,y],'mesh':obj.name if ok else None,
                                   'front_materials':materials.get(obj.name) if ok else None,
                                   'body_polygon':tri_ids[triangle],'body_hit_mm':list(m*1000),
                                   'surface_normal':list(normal),'body_distance_mm':depth*1000})
            counts=Counter(q['body_polygon'] for q in pixels)
            faces_hit={}
            for idx,total in counts.most_common():
                linked={f for v in faces[idx] for f in neighbors[v]}-{idx}
                faces_hit[idx]={'samples':total,'vertices':faces[idx],'coordinates_mm':[list(p[i]*1000) for i in faces[idx]],
                                'contacts_with_nonadjacent_faces':sorted(contacts[idx]),
                                'maximum_neighbor_normal_angle_degrees':max((math.degrees(normals[idx].angle(normals[j],0.)) for j in linked),default=0.)}
            center_hit=min(pixels,key=lambda t:(t['pixel'][0]-cx)**2+(t['pixel'][1]-cy)**2)
            found[label]={'camera_center_px':[cx,cy],'center_sample':center_hit,'first_visible_objects':dict(Counter(k['mesh'] or 'none' for k in pixels)),
                          'supported_body_polygon_faces':faces_hit,'ray_sample_count':len(pixels)}
        report[name]=found
    finally:
        bpy.data.objects.remove(camera,do_unlink=True)
        bpy.data.cameras.remove(data)
with open(report_path,'x') as dst:
    json.dump({'records':report,'clay_reference_image_digests':image_hashes,'resolution':[w,h]},dst,indent=2)
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'views':len(report)}))
