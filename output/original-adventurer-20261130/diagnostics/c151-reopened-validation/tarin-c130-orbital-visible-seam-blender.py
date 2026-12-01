from array import array
from collections import Counter
from itertools import product
from math import hypot
from statistics import median
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

eyes={side:scene.objects['SM_Eye_Seated_'+side] for side in ('L','R')}
optics={side:mesh_eval(o) for side,o in eyes.items()}
cover={o.name:mesh_eval(o)[-1] for o in scene.objects if o.type=='MESH' and not o.hide_render and o.name.startswith(('SM_Brow','SM_Lash','SM_Ear','SM_Hair'))}
camdata=bpy.data.cameras.new('TMP_Orbital_Evidence_Rays')
cam=bpy.data.objects.new('TMP_Orbital_Evidence_Rays',camdata)
scene.collection.objects.link(cam)
camdata.type='PERSP'
focus=bc.face_focus_boxes(scene)
mesh_sets={'SM_BaseBody':origin}|{o.name:optics[side][-1] for side,o in eyes.items()}|cover
abbreviations={'SM_BaseBody':'skin',**{o.name:'globe_'+side for side,o in eyes.items()}}

def ray_evidence(view,path):
    src=bpy.data.images.load(path,check_existing=False)
    w,h=src.size[:]
    pix=array('f',[0])*(w*h*4)
    src.pixels.foreach_get(pix)
    fb=focus[view]
    center=Vector(fb['target'])
    offset=Vector(fb['offset'])
    cam.location=center+offset
    cam.rotation_euler=(-offset).to_track_quat('-Z','Y').to_euler()
    camdata.lens=float(fb['lens'])
    scene.render.resolution_x=w
    scene.render.resolution_y=h
    scene.render.resolution_percentage=100
    bpy.context.view_layer.update()
    fr=camdata.view_frame(scene=scene)
    assert max(v.z for v in fr)-min(v.z for v in fr)<1e-8
    xlo,xhi=min(v.x for v in fr),max(v.x for v in fr)
    ylo,yhi=min(v.y for v in fr),max(v.y for v in fr)
    zr=fr[0].z
    rotation=cam.matrix_world.to_3x3()
    start=cam.matrix_world.translation
    result={}
    for side,(coords,_,_,_,eye) in optics.items():
        def limits(i):return min(v[i] for v in coords),max(v[i] for v in coords)
        xyz=[limits(i) for i in range(3)]
        pts=[world_to_camera_view(scene,cam,Vector(c)) for c in product(*xyz)]
        xx=(max(0,int(min(v.x for v in pts)*w)-10),min(w-1,int(max(v.x for v in pts)*w)+10))
        yy=(max(0,int(min(v.y for v in pts)*h)-10),min(h-1,int(max(v.y for v in pts)*h)+10))
        rows={}
        vis=set()
        for x,y in product(range(xx[0],xx[1]+1),range(yy[0],yy[1]+1)):
            j=4*(y*w+x)
            lum=.2126*pix[j]+.7152*pix[j+1]+.0722*pix[j+2]
            local=Vector((xlo+(x+.5)*(xhi-xlo)/w,ylo+(y+.5)*(yhi-ylo)/h,zr))
            r=(rotation@local).normalized()
            a,n,idx,d=eye.ray_cast(start,r,1.4)
            seen=[]
            for name,t in mesh_sets.items():
                loc,norm,fi,dep=t.ray_cast(start,r,1.4)
                if loc is not None:seen.append((dep,name,loc,norm,fi))
            seen.sort(key=lambda row:row[0])
            first=seen[0] if seen else None
            if first is not None and first[1]==eyes[side].name:vis.add((x,y))
            rows[x,y]=(lum,pix[j+3],first,d,r)
        if not vis:
            result[side]={'visible_globe_pixels':0,'message':'Scene geometry occludes the globe in this camera.'}
            continue
        frontier=set()
        for x,y in vis:
            if any((x+i,y+j) not in vis for i,j in ((-1,0),(1,0),(0,-1),(0,1))):frontier.add((x,y))
        neighborhood=set()
        for x,y in frontier:
            neighborhood.update((x+i,y+j) for i,j in product(range(-2,3),repeat=2) if i*i+j*j<=5 and (x+i,y+j) in rows)
        eye_lum=median(rows[k][0] for k in vis)
        upper_skin=[rows[k][0] for k in rows if k not in neighborhood and rows[k][2] and rows[k][2][1]=='SM_BaseBody' and rows[k][1]>.95]
        skin_lum=median(upper_skin) if upper_skin else eye_lum
        multiple=[]
        for x,y in neighborhood:
            value,alpha,maybe,d,r=rows[x,y]
            if maybe is None:
                multiple.append({'xy_lower_left':[x,y],'surface':'background','lum':value,'alpha':alpha})
                continue
            dist,name,loc,norm,face=maybe
            multiple.append({'xy_lower_left':[x,y],'surface':abbreviations.get(name,name),'lum':round(value,5),'alpha':round(alpha,5),
                             'depth_relative_to_same_globe_mm':round((dist-d)*1000,4) if d is not None else None,
                             'hit_world_m':list(loc),'face':face,'normal_against_ray':round(-norm.dot(r),5)})
        threshold=.67*min(skin_lum,eye_lum)
        dark=[row for row in multiple if row['lum']<threshold]
        result[side]={'visible_globe_pixels':len(vis),'projected_bounds':[xx,yy],'perimeter_pixels':len(frontier),
                      'seam_neighborhood_pixels':len(neighborhood),'median_visible_globe_luminance':eye_lum,'median_adjacent_skin_luminance':skin_lum,
                      'dark_threshold':threshold,'dark_seam_surfaces':dict(Counter(q['surface'] for q in dark)),
                      'dark_seam_pixels':sorted(dark,key=lambda row:row['lum'])}
    bpy.data.images.remove(src)
    return result
try:
    report={view:ray_evidence(view,path) for view,path in exact_render_paths.items()}
finally:
    bpy.data.objects.remove(cam,do_unlink=True)
    bpy.data.cameras.remove(camdata)
with open(report_path,'x') as f:json.dump(report,f,indent=2)
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'views':len(report)}))
