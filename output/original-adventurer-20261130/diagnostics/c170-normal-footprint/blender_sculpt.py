from bpy_extras.object_utils import world_to_camera_view
from math import cos, radians
from pathlib import Path

candidates=json.loads(Path(midface_report).read_text())['ckpt_170']['form']['variants']
if not all('offsets_world_um' in q for q in candidates):
    raise ValueError('Expected existing geometry-verified variants')

def image_camera():
    data=bpy.data.cameras.new('Tarin_Head_Normal_Footprint_Camera')
    obj=bpy.data.objects.new('Tarin_Head_Normal_Footprint_Camera',data)
    scene.collection.objects.link(obj)
    data.clip_start=.01
    return data,obj

def membership(pt):
    if pt is None:return None
    x,y,z=pt
    if .014<abs(x)<.060 and -.078<y<-.035 and 1.641<z<1.668:
        return 'eyes'
    if abs(x)<.027 and -.097<y<-.053 and 1.566<z<1.599:
        return 'mouth'
    if .027<abs(x)<.067 and -.071<y<-.025 and 1.590<z<1.637:
        return 'cheek'
    return None

def bounds_at_camera(camera, resolution):
    points=[]
    for x in (-.067,.067):
        for y in (-.101,-.025):
            for z in (1.560,1.672):
                a=world_to_camera_view(scene,camera,Vector((x,y,z)))
                points.append(a)
    width,height=resolution
    return (max(0,int(min(p.x for p in points)*width)-2),min(width,int(max(p.x for p in points)*width)+3),
            max(0,int(min(p.y for p in points)*height)-2),min(height,int(max(p.y for p in points)*height)+3))

focus=bc.face_focus_boxes(scene)
eye_trees=[mesh_eval(scene.objects['SM_Eye_Seated_'+q])[-1] for q in ('L','R')]
basis=body.data.shape_keys.reference_key
working=body.shape_key_add(name='Tarin normal footprint diagnostic',from_mix=False)
working.relative_key=basis
inv=body.matrix_world.to_3x3().inverted()
data,camera=image_camera()
render=scene.render
resolution_before=(render.resolution_x,render.resolution_y,render.resolution_percentage)
report={}

def iris_first(origin,ray,max_depth):
    return any(eye.ray_cast(origin,ray,max_depth-1e-7)[3] is not None for eye in eye_trees)

def measurements(frame, candidate, resolution):
    width,height=resolution
    render.resolution_x=width
    render.resolution_y=height
    render.resolution_percentage=100
    rayframe=data.view_frame(scene=scene)
    u0,u1=min(v.x for v in rayframe),max(v.x for v in rayframe)
    v0,v1=min(v.y for v in rayframe),max(v.y for v in rayframe)
    area=bounds_at_camera(camera,resolution)
    rw=camera.rotation_euler.to_matrix()
    verify={kind:{'visible_baseline_pixels':0,'angle_delta_5deg':0,'angle_delta_10deg':0,
                  'angle_delta_20deg':0,'vertical_run_10deg_by_x':{},'visible_depth_shift_over_1mm':0}
            for kind in ('eyes','mouth','cheek')}
    for i in range(area[0],area[1]):
        for j in range(area[2],area[3]):
            local=Vector((u0+(u1-u0)*(i+.5)/width,v0+(v1-v0)*(j+.5)/height,rayframe[0].z))
            ray=(rw@local).normalized()
            point,normal,_,distance=origin.ray_cast(camera.location,ray,.9)
            zone=membership(point)
            if not zone or zone=='eyes' and iris_first(camera.location,ray,distance):
                continue
            c,n,_,d=candidate.ray_cast(camera.location,ray,.9)
            if c is None or zone=='eyes' and iris_first(camera.location,ray,d):
                continue
            row=verify[zone]
            row['visible_baseline_pixels']+=1
            level=normal.dot(n)
            for angle in (5,10,20):
                if level<cos(radians(angle)):
                    row[f'angle_delta_{angle}deg']+=1
            if level<cos(radians(10)):
                row['vertical_run_10deg_by_x'].setdefault(i,[]).append(j)
            row['visible_depth_shift_over_1mm']+=abs(distance-d)>.001
    for row in verify.values():
        def longest(values):
            run=peak=0
            prev=-1000
            for index in values:
                run=run+1 if index==prev+1 else 1
                prev=index
                peak=max(peak,run)
            return peak
        columns=row.pop('vertical_run_10deg_by_x')
        row['maximum_contiguous_vertical_10deg_run_px']=max((longest(v) for v in columns.values()),default=0)
        row['columns_with_10deg_run_2px_or_longer']=sum(longest(v)>=2 for v in columns.values())
    return verify

try:
    for candidate in candidates[1:]:
        control={int(i):Vector(v)*1e-6 for i,v in candidate['offsets_world_um'].items()}
        for i,point in enumerate(basis.data):
            working.data[i].co=point.co+inv@control.get(i,Vector())
        working.value=1.
        body.update_tag(refresh={'DATA'})
        bpy.context.view_layer.update()
        target=mesh_eval(body)[-1]
        measurements_by_view={}
        for view in ('face_front','face_three_quarter','face_side'):
            framing=focus[view]
            look=Vector(framing['target'])
            camera.location=look+Vector(framing['offset'])
            camera.rotation_euler=(look-camera.location).to_track_quat('-Z','Y').to_euler()
            data.lens=framing['lens']
            bpy.context.view_layer.update()
            view_report=measurements(framing,target,(480,600))
            measurements_by_view[view]={'coordinate_camera':{'location':list(camera.location),
                'rotation':list(camera.rotation_euler),'lens':data.lens},
                'resolution':[480,600],'masked_visible_body_normal_difference':view_report}
        report[candidate['label']]=measurements_by_view
finally:
    body.shape_key_remove(working)
    bpy.data.objects.remove(camera,do_unlink=True)
    bpy.data.cameras.remove(data)
    render.resolution_x,render.resolution_y,render.resolution_percentage=resolution_before
with open(report_path,'x') as handle:
    json.dump({'source_geometry_counts':[len(p),len(faces)],'variants':report},handle,indent=2)
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'candidates':len(report)}))
