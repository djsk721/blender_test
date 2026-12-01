from collections import defaultdict
from hashlib import sha256
from struct import pack

incident=defaultdict(list)
for polygon, vertices in enumerate(faces):
    for u,v in zip(vertices, (*vertices[1:],vertices[0])):
        incident[tuple(sorted((u,v)))].append(polygon)
width,height=672,624
render=scene.render
prior=(render.resolution_x,render.resolution_y,render.resolution_percentage)
render.resolution_x,render.resolution_y,render.resolution_percentage=width,height,100
data=bpy.data.cameras.new('Tarin diagnostic pixel projection')
camera=bpy.data.objects.new('Tarin diagnostic pixel projection',data)
scene.collection.objects.link(camera)
probes={
 'near_eye_profile': {'target':(0.,-.084,1.640),'offset':(.312,-.012,.007),'lens':83.,
                  'patches':{'visible_upper_lid_shelf':(512,183,559,219),'lower_orbital_contour':(532,244,565,267)}},
 'opposite_eye_profile': {'target':(0.,-.084,1.640),'offset':(-.312,-.012,.007),'lens':83.,
                  'patches':{'opposite_upper_lid_shelf':(112,183,159,219),'opposite_lower_orbital_contour':(106,244,139,267)}},
}
layout=json.load(open(orbital_transfer))['mesh']
prior_ids=json.load(open(ear_transfer))['ckpt_134']['form']['mesh']['retained_source_vertex_ids']
remap={old:i for i,old in enumerate(prior_ids)}
old_start=len(layout['retained_source_vertex_ids'])
rails={remap[old_start+832*side+13*col+rail]:[side,col,rail] for side in range(2) for col in range(64) for rail in range(13)}
def coordinate_record(point):
    return [round(v*1000,5) for v in point]

def sample(x,y):
    q=Vector((left+(right-left)*(x+.5)/width,top+(bottom-top)*(y+.5)/height,depth))
    direction=(camera.rotation_euler.to_matrix()@q).normalized()
    first=origin.ray_cast(camera.location,direction,2.0)
    if first[2] is None:
        return None
    point,normal,index,distance=first
    next_point=origin.ray_cast(point+direction*.000018,direction,2.0)
    ids=tri[index]
    outline=[]
    for u,v in zip(ids,(ids[1],ids[2],ids[0])):
        owners=incident[tuple(sorted((u,v)))]
        if owners:
            outline.append([list(sorted((u,v))),owners])
    return {'pixel':[x,y],'world_mm':coordinate_record(point),'distance_mm':round(distance*1000,4),
            'orbital_sources':[rails.get(index) for index in ids],'normal':list(normal),'face':tri_ids[index],'triangle':list(ids),'real_mesh_edges':outline,
            'distance_to_next_body_surface_mm':None if next_point[2] is None else round((next_point[3]+.000018)*1000,4)}

checks={}
try:
    for name, record in probes.items():
        data.lens=record['lens']
        camera.location=Vector(record['target'])+Vector(record['offset'])
        camera.rotation_euler=(Vector(record['target'])-camera.location).to_track_quat('-Z','Y').to_euler()
        bpy.context.view_layer.update()
        q=data.view_frame(scene=scene)
        left,right=min(v.x for v in q),max(v.x for v in q)
        bottom,top=min(v.y for v in q),max(v.y for v in q)
        depth=q[0].z
        patches={}
        for label, (x0,y0,x1,y1) in record['patches'].items():
            samples={(x,y):sample(x,y) for x in range(x0,x1+1) for y in range(y0,y1+1)}
            discontinuities=[]
            evidence=set()
            for (x,y),a in samples.items():
                if a is None:
                    continue
                for offset in ((0,1),(1,0)):
                    b=samples.get((x+offset[0],y+offset[1]))
                    if b is None or a['face']==b['face']:
                        continue
                    angle_change=Vector(a['normal']).dot(Vector(b['normal']))
                    jump=abs(b['distance_mm']-a['distance_mm'])
                    if jump<.50 and angle_change>.72:
                        continue
                    face_key=tuple(sorted((a['face'],b['face'])))
                    jumps={
                        'depth_jump_mm':round(jump,4),
                        'normal_dot':round(angle_change,5),
                        'first':a,'second':b,
                        'shared_vertices':sorted(set(a['triangle'])&set(b['triangle'])),
                    }
                    evidence.add(face_key)
                    discontinuities.append(jumps)
            # Group the strongest representatives by actual face pair.
            strongest={}
            for row in sorted(discontinuities,key=lambda a:a['depth_jump_mm']+1-a['normal_dot'],reverse=True):
                strongest.setdefault(tuple(sorted((row['first']['face'],row['second']['face']))),row)
            candidates=sorted({i for row in strongest.values() for hit in (row['first'],row['second']) for i in hit['triangle']})
            extensive_edges=sorted({edge for i in candidates for edge in incident if edge[0]==i or edge[1]==i})
            selected_columns={}
            for y in range(y0,y1+1,3):
                selected_columns[str(y)]=[samples[x,y] for x in range(x0,x1+1,2) if samples[x,y] is not None]
            patches[label]={'raw_grid_columns':selected_columns,
                'orbital_rail_cover': {i:rails.get(i) for i in candidates},
                'source_pixels_inclusive':(x0,y0,x1,y1),'hit_count':sum(v is not None for v in samples.values()),
                'unique_discontinuous_face_pairs':len(strongest),'strongest_hits':list(strongest.values())[:33],
                'candidate_world_positions_mm':{i:coordinate_record(p[i]) for i in candidates},
                'candidate_incident_edges':[[edge,incident[edge]] for edge in extensive_edges]}
        checks[name]={'camera_location_mm':coordinate_record(camera.location),'camera_lens':data.lens,
                      'source_view_frame':[list(v) for v in q],'patches':patches}
finally:
    bpy.data.objects.remove(camera,do_unlink=True)
    bpy.data.cameras.remove(data)
    render.resolution_x,render.resolution_y,render.resolution_percentage=prior
with open(report_path,'x') as stream:
    json.dump({'body_vertex_count':len(p),'body_polygon_count':len(faces),'diagnostic_views':checks},stream,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'probe_views':len(checks)}))
