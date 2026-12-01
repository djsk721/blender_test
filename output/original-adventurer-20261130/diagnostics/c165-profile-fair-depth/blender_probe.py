from hashlib import sha256
from pathlib import Path
from statistics import quantiles

data=json.loads(Path(study).read_text())['ckpt_165']['form']['variants']
camera_data=bpy.data.cameras.new('Tarin locked diagnostic camera')
camera=bpy.data.objects.new('Tarin locked diagnostic camera',camera_data)
scene.collection.objects.link(camera)
width,height=672,624
render=scene.render
previous=(render.resolution_x,render.resolution_y,render.resolution_percentage)
render.resolution_x,render.resolution_y,render.resolution_percentage=width,height,100
camera_data.lens=83.
target=Vector((0.,-.084,1.640))
basis=body.data.shape_keys.reference_key
key=body.shape_key_add(name='Tarin alar ray proof (diagnostic)',from_mix=False)
key.relative_key=basis
key.value=1.
inv=body.matrix_world.to_3x3().inverted()

def sample_profile(candidate,side):
    camera.location=target+Vector((side*.312,-.012,.007))
    camera.rotation_euler=(target-camera.location).to_track_quat('-Z','Y').to_euler()
    bpy.context.view_layer.update()
    frame=camera_data.view_frame(scene=scene)
    x0,x1=min(v.x for v in frame),max(v.x for v in frame)
    y0,y1=min(v.y for v in frame),max(v.y for v in frame)
    matrix=camera.rotation_euler.to_matrix()
    results={}
    for base_pixel in range(389,448):
        x=base_pixel if side==1 else width-1-base_pixel
        for y in range(382,491):
            direction=(matrix@Vector((x0+(x1-x0)*(x+.5)/width,y1+(y0-y1)*(y+.5)/height,frame[0].z))).normalized()
            hit=candidate[-1].ray_cast(camera.location,direction)
            if hit[0] is None:
                continue
            point,normal,index,distance=hit
            next_ray=candidate[-1].ray_cast(point+direction*.000018,direction,1.)
            between=next_ray[3]+.000018 if next_ray[3] is not None else None
            second=candidate[2][next_ray[2]] if next_ray[2] is not None else None
            results[base_pixel,y]=(distance,*point,between,candidate[2][index],second,normal)
    return results

def summarize(points):
    folds=[(px,row) for px,row in points.items() if row[4] is not None and row[4]<.00275]
    jumps=[]
    for xy,first in points.items():
        for delta in ((0,1),(1,0)):
            next_xy=(xy[0]+delta[0],xy[1]+delta[1])
            second=points.get(next_xy)
            if second is None:
                continue
            mm=abs(second[0]-first[0])*1000
            jumps.append((mm,xy,next_xy,first[5],second[5]))
    jumps.sort(reverse=True)
    return {'rays':len(points),'second_body_hits_within_2_75_mm':len(folds),
            'pixels_with_abrupt_depth_steps_over_3_mm':sum(z[0]>3. for z in jumps),
            'maximum_adjacent_depth_step_mm':jumps[0][0],
            'strongest_steps':jumps[:10],
            'local_facing_cosine_patches':sorted((round(r[0]*1000,4),px,r[5],r[6],round(r[4]*1000,4))
                                                for px,r in folds)[:50]}
result=[]
try:
    for row in data:
        if 'offsets_world_um' not in row:
            continue
        offsets={int(i):Vector(d)*1e-6 for i,d in row['offsets_world_um'].items()}
        for meter,vertex in enumerate(basis.data):
            key.data[meter].co=vertex.co+inv@offsets.get(meter,Vector())
        body.update_tag(refresh={'DATA'})
        bpy.context.view_layer.update()
        candidate=mesh_eval(body)
        case={side:summarize(sample_profile(candidate,sign)) for side,sign in [('rightward_camera',1),('leftward_camera',-1)]}
        result.append({'label':row['label'],'views':case})
finally:
    body.shape_key_remove(key)
    bpy.data.objects.remove(camera,do_unlink=True)
    bpy.data.cameras.remove(camera_data)
    render.resolution_x,render.resolution_y,render.resolution_percentage=previous
with open(report_path,'x') as stream:
    json.dump({'source_trial_report_sha256':sha256(Path(study).read_bytes()).hexdigest(),'variants':result},stream,indent=2)
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'variants':len(result)}))
