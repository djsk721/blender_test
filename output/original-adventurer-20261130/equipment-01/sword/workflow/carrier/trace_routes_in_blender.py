from math import sin,pi
from mathutils import Vector,Matrix

old=json.load(open(previous_measurements))['ckpt_128']['form']
M=Matrix(old['root_matrix_world'])
MI=M.inverted()
stock={n:mesh_eval(scene.objects[n])[-1] for n in old['tested_obstacles']}
blade=mesh_eval(scene.objects[old['blade_named_object']])[-1]
strap=stock['SM_Belt_CrossbodyHarness']
cameras=[Vector((0,.726,1.221)),Vector((.34,.666,1.271)),Vector((-.32,.676,1.258))]

def hit_at(x,z,tr):
    return tr.ray_cast(Vector((x,.47,z)),Vector((0,-1,0)),.46)

def seen(p,cam):
    d=cam-p
    span=d.length
    return all(tree.ray_cast(cam,-d/span,span-.001)[0] is None for tree in (blade,*stock.values()))

def path_is_clear(path,w):
    for i,p in enumerate(path):
        t=(path[min(i+1,len(path)-1)]-path[max(0,i-1)]).normalized()
        vv=(w-t*t.dot(w)).normalized()
        nn=t.cross(vv).normalized()
        for j in (-1,0,1):
            for k in (-1,1):
                uh=p+vv*(j*.0058)+nn*(k*.0013)
                if i>1 and any(((q:=hit_at(uh.x,uh.z,tr)[0]) is not None and uh.y<q.y+.0010) for tr in stock.values()):return False
                if i<len(path)-1 and blade.find_nearest(uh,.0030)[0] is not None:return False
    return True

def search(row,side):
    s=row['z_station_in_blade_local_m']
    (x0,x1),(y0,y1)=row['engagement_band_union_local_bounds_m']
    cx=(x0+x1)/2
    cache=[]
    for a in range(-45,42):
        for b in range(-45,42):
            sx=row['strap_measured_center_m'][0]+a*.0017
            sz=row['strap_measured_center_m'][2]+b*.0017
            p,n,_,_=hit_at(sx,sz,strap)
            if p is None or n.y<.63:continue
            if not all((q:=hit_at(sx+dx,sz+dz,strap)[0]) is not None and abs(p.y-q.y)<.0047 for dx,dz in ((-.0056,0),(.0056,0),(0,-.0056),(0,.0056))):continue
            face=p+n*.0033
            glimpses=[sum(seen(face+Vector((dx,0,dz)),cam) for dx,dz in ((0,0),(-.004,0),(.004,0),(0,-.004),(0,.004))) for cam in cameras]
            if max(glimpses)<5 or sum(glimpses)<8:continue
            cache.append((p,n,glimpses))
    routes=[]
    seat_options=[]
    for sideX in ((0,1) if side=='upper_rest' else (1,0)):
        X=(x0,x1)[sideX]
        sign=(-1,1)[sideX]
        for inset in (0,.005,.010,.016,.024):
            localx=X-sign*inset
            tip=M@Vector((localx,y0-.00302,s))
            seat_options.append((sign,inset,tip))
    for p,n,glimpses in cache:
        for sign,inset,tip in seat_options:
            d=tip-p
            if not .024<d.length<.115:continue
            w=Vector((d.z,0,-d.x)).normalized()
            route=[]
            for i in range(13):
                t=i/12
                v=p.lerp(tip,t)
                base=p.y*(1-t)+tip.y*t+.00225*sin(pi*t)
                top=max((q.y for tr in stock.values() for edge in (-.006,0,.006) if (q:=hit_at(v.x+w.x*edge,v.z+w.z*edge,tr)[0]) is not None),default=0.)
                v.y=max(base,top+.00355) if 0<i<12 else (p.y+.00215 if i==0 else tip.y)
                route.append(v)
            if max((v-u).length for u,v in zip(route,route[1:]))>d.length*.15:continue
            visible=[sum(seen(q+Vector((0,.0023,0)),camera) for q in route) for camera in cameras]
            if sum(visible)<14 or max(visible)<7:continue
            if not path_is_clear(route,w):continue
            if any(MI.__matmul__(q).y>y0-.00190 for q in route[:-1]):continue
            score=(3*sum(glimpses)+2*sum(visible)+2*max(visible)-100*d.length-60*inset)
            out={'score':score,'visibility_samples_landing':glimpses,'visible_web_centerline_samples':visible,'distance_m':d.length,
                  'lateral_side':sign,'cuff_return_inset_m':inset,'harness_landing_world_m':list(p),'harness_surface_normal':list(n),
                  'cuff_web_join_world_m':list(tip),'web_centerline_world_m':[list(q) for q in route],'web_width_guide_world':list(w)}
            routes.append(out)
    routes.sort(key=lambda r:r['score'],reverse=True)
    pick=[]
    for r in routes:
        p=Vector(r['harness_landing_world_m'])
        if all((p-Vector(q['harness_landing_world_m'])).length>.008 for q in pick):pick.append(r)
        if len(pick)==5:break
    return {'surveyed_landings_with_good_visibility':len(cache),'valid_routes':len(routes),'best_routes':pick}

result={n:search(row,n) for n,row in old['rest_geometry'].items()}
with open(report_path,'x') as out:json.dump(result,out,indent=2)
print('__ORCH_JSON__:'+json.dumps({k:v['valid_routes'] for k,v in result.items()}))
