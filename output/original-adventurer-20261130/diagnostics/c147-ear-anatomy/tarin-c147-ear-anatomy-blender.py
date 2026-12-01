from math import exp

EAR_PATCH_MIN_X_MM=58.
EAR_PATCH_MAX_X_MM=81.

def gaussian(value,center,falloff):
    return exp(-.5*((value-center)/falloff)**2)

def smooth(value):
    v=max(0.,min(1.,value))
    return v*v*(3.-2.*v)

def draft(relief,lobe):
    moves={}
    for i,point in enumerate(p):
        x,y,z=point*1000
        w=abs(x)
        if not(EAR_PATCH_MIN_X_MM<w<EAR_PATCH_MAX_X_MM and 12<y<44 and 1618<z<1671):continue
        edge=smooth((w-EAR_PATCH_MIN_X_MM)/9.3)*smooth((y-12)/4)*smooth((44-y)/4)*smooth((z-1618)/5)*smooth((1671-z)/6)
        if edge<.002:continue
        sign=1 if x>0 else -1
        split=31.1+.018*(z-1649)**2+.058*(z-1649)
        antihelix=1.97*gaussian(y,split,2.25)*gaussian(z,1648.5,7.0)
        upper_branch=.62*gaussian(y,27.1-(z-1655)*.27,2.4)*gaussian(z,1657.2,3.7)
        tragus=1.28*gaussian(y,19.9,2.55)*gaussian(z,1640.8,3.01)
        concha=-1.02*gaussian(y,26.35,3.4)*gaussian(z,1644.7,5.1)
        lobe_weight=gaussian(y,22.7,4.25)*gaussian(z,1627.5,3.85)
        relief_x=edge*(relief*(antihelix+upper_branch+tragus+concha)-lobe*lobe_weight)
        lerp_z=edge*lobe*lobe_weight*.32
        rounded=(round(1000*sign*relief_x),0,round(1000*lerp_z))
        if any(rounded):moves[i]=Vector(rounded)*1e-6
    return moves

def triangle_quality(new,indices):
    picked={tuple(f) for f in tri if set(f)&indices}
    ratios=[]
    dots=[]
    collapsed=inverted=0
    for i,j,k in sorted(picked):
        a=(p[j]-p[i]).cross(p[k]-p[i])
        b=(new[j]-new[i]).cross(new[k]-new[i])
        if a.length<2e-12:continue
        ratios.append(b.length/a.length)
        if b.length<2e-12:
            collapsed+=1
        else:
            v=a.normalized().dot(b.normalized())
            dots.append(v)
            inverted+=int(v<=0.)
    return {'minimum_area_ratio':min(ratios),'minimum_normal_dot':min(dots),'new_collapsed':collapsed,'new_inverted':inverted,'sample_count':len(ratios)}

def relax_marginal_triangles(moves):
    regions=[(i,j,k) for i,j,k in tri if {i,j,k}&moves.keys()]
    base_normals=[(p[j]-p[i]).cross(p[k]-p[i]) for i,j,k in regions]
    affected=set()
    steps=[]
    for attempt in range(24):
        bad=set()
        for (i,j,k),a in zip(regions,base_normals):
            if a.length<2e-12:continue
            v,w,x=(p[n]+moves.get(n,Vector()) for n in (i,j,k))
            b=(w-v).cross(x-v)
            if b.length<a.length*.18 or a.normalized().dot(b.normalized())<.16:
                bad.update(n for n in (i,j,k) if n in moves)
        if not bad:break
        steps.append(len(bad))
        affected.update(bad)
        for i in bad:
            q=Vector([round(a*.72e6)*1e-6 for a in moves[i]])
            if q.length:moves[i]=q
            else:del moves[i]
    return {'damped_vertices':len(affected),'affected_per_step':steps}

before_fset=[set(f) for f in faces]
def intersections(q):
    v,t,i,f,T=q
    return {tuple(sorted((i[a],i[b]))) for a,b in T.overlap(T) if i[a]!=i[b] and before_fset[i[a]].isdisjoint(before_fset[i[b]])}
base_cross=intersections((p,tri,tri_ids,faces,origin))
focus=bc.face_focus_boxes(scene)
for name,sign in (('left_ear_detail',1),('right_ear_detail',-1)):
    focus[name]={'target':[sign*.063,.025,1.649], 'offset':[sign*.24,-.012,.012], 'lens':67.}
def samples(tree):
    out={}
    for name,s in (('L',1),('R',-1)):
        for y,z in ((22.7,1627.5),(19.9,1640.8),(26.35,1644.7),(31.1,1649),(27.1,1657.2)):
            point=Vector((s*.20,y*.001,z*.001))
            hit=tree.ray_cast(point,Vector((-s,0,0)),.20)[0]
            if hit is not None:out[name+':'+str(y)+'/'+str(z)]=hit.x*s*1000
    return out
source=samples(origin)
basis=body.data.shape_keys.reference_key
key=body.shape_key_add(name='TMP_Tarin_EarAntihelixLobe',from_mix=False)
key.relative_key=basis
key.value=1.
inv=body.matrix_world.to_3x3().inverted()
frame={'min':[-.537,-.2685,0],'max':[.537,.2685,1.79],'center':[0,0,.895],'size':[1.074,.537,1.79]}
trials=[]
try:
    for tag,relief,lobe in (('current_ear_relief',0.,0.),('soft_antihelix_and_lobe',.82,1.12),('defined_tragus_and_rounded_lobe',1.32,1.58)):
        moves=draft(relief,lobe) if relief else {}
        conditioning=relax_marginal_triangles(moves) if moves else {'damped_vertices':0}
        for i,q in enumerate(basis.data):
            key.data[i].co=q.co+inv@moves.get(i,Vector())
        body.update_tag(refresh={'DATA'})
        bpy.context.view_layer.update()
        q=mesh_eval(body)
        crosses=sorted(intersections(q)-base_cross)
        quality=triangle_quality(q[0],set(moves)) if moves else {'new_collapsed':0,'new_inverted':0}
        observed=samples(q[-1])
        row={'label':tag,'relaxation':conditioning,'edit_quality':quality,
             'new_nonadjacent_triangle_overlaps':crosses,'body_controls':len(moves),
             'ear_section_surface_outward_changed_mm':{name:depth-source[name] for name,depth in observed.items() if name in source},
             'all_changed_vertices_above_1618mm_and_lateral_to_58mm':all(p[i].z>.001*1618 and abs(p[i].x)>.058 for i in moves)}
        if not crosses and not quality['new_inverted'] and not quality['new_collapsed']:
            images=bt.render_standard_views(scene,diagnostic_render_dir,tag,
                 views=['face_side','face_three_quarter','left_ear_detail','right_ear_detail'],res=(480,600),samples=8,focus_boxes=focus,
                 use_gpu=True,mode='clay',verify_framing=True,comparison_bounds=frame)['renders']
            row['fixed_renders']=images
            row['offsets_world_um']={i:[round(a*1e6) for a in v] for i,v in moves.items()}
        trials.append(row)
    with open(report_path,'x') as f:
        json.dump({'source_ear_sections_mm':source,'variants':trials},f,separators=(',',':'))
finally:
    body.shape_key_remove(key)
    bpy.context.view_layer.update()
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'variants':len(trials)}))
