import bmesh
from array import array
from collections import Counter, defaultdict, deque
from hashlib import sha256
from math import ceil, floor, hypot, isfinite, pi
from pathlib import Path

from mathutils import Vector
from mathutils.geometry import barycentric_transform


def stations_for_shader(orbits, controls, points):
    stations = {}
    for side, rows in orbits.items():
        rim = [points[row[7]] for row in rows]
        outer = max(range(64),key=lambda i:abs(rim[i].x))
        adjacent_is_upper = rim[(outer+16)%64].z > rim[(outer-16)%64].z
        direction = 1 if adjacent_is_upper else -1
        stations[side] = [
            {
                'angle':direction*2*pi*((c-outer)%64)/64,
                'ids':{f'rail_{r}':rows[c][r] for r in range(2,10)} | controls[side][c],
            } for c in range(64)
        ]
    return stations


def rasterize(mesh, world, stable_ids, authored, material_index, width, height):
    layer = mesh.uv_layers['AnteriorBrowProjection']
    mesh.calc_loop_triangles()
    pixel_owners = {}
    tinted_polygons = set()
    interpolation = {}
    for tri in mesh.loop_triangles:
        face = mesh.polygons[tri.polygon_index]
        if face.material_index!=material_index:
            continue
        rgba = [authored.get(stable_ids[i], (0.,0.,0.,0.)) for i in tri.vertices]
        if not any(p[3]>1e-6 for p in rgba):
            continue
        tinted_polygons.add(face.index)
        yu = [world[i].y for i in tri.vertices]
        coords = [(layer.data[i].uv.x*width-.5,layer.data[i].uv.y*height-.5) for i in tri.loops]
        (ax,ay),(bx,by),(cx,cy) = coords
        det = (by-cy)*(ax-cx)+(cx-bx)*(ay-cy)
        if abs(det)<1e-9:
            continue
        premult = [(*[v*p[3] for v in p[:3]],p[3]) for p in rgba]
        x_bounds = range(max(0,ceil(min(ax,bx,cx))),min(width-1,floor(max(ax,bx,cx)))+1)
        y_bounds = range(max(0,ceil(min(ay,by,cy))),min(height-1,floor(max(ay,by,cy)))+1)
        for y in y_bounds:
            for x in x_bounds:
                u = ((by-cy)*(x-cx)+(cx-bx)*(y-cy))/det
                v = ((cy-ay)*(x-cx)+(ax-cx)*(y-cy))/det
                w = 1.-u-v
                if min(u,v,w) < -1e-7:
                    continue
                pixel = y*width+x
                depth = sum(weight*value for weight,value in zip((u,v,w),yu,strict=True))
                if pixel in pixel_owners and depth >= pixel_owners[pixel]:
                    continue
                pixel_owners[pixel] = depth
                values = [sum(weight*p[channel] for weight,p in zip((u,v,w),premult,strict=True))
                          for channel in range(4)]
                opacity = values[3]
                interpolation[pixel] = (tuple(q/opacity for q in values[:3]),opacity) if opacity>1e-6 else ((0.,0.,0.),0.)
    return interpolation,tinted_polygons


def srgb(value):
    return value*12.92 if value <= .0031308 else 1.055*value**(1./2.4)-.055


def export_texture(name, texture_path, old, formatted, width, height, color_space):
    pixels = array('f',old)
    changed = set()
    for pixel,(color,opacity) in formatted.items():
        start = pixel*4
        if old[start+3]>0. or opacity<.008:
            continue
        pixels[start:start+4] = array('f',(*[srgb(u) for u in color],opacity))
        changed.add(pixel)
    assert len(changed) >= 160
    preview = bpy.data.images.new(name,width=width,height=height,alpha=True)
    preview.colorspace_settings.name = color_space
    preview.pixels.foreach_set(pixels)
    preview.update()
    assert not texture_path.exists()
    preview.filepath_raw = str(texture_path)
    preview.file_format = 'PNG'
    preview.save()
    bpy.data.images.remove(preview)
    image = bpy.data.images.load(str(texture_path),check_existing=False)
    image.colorspace_settings.name = color_space
    image.pack()
    disk = array('f',[0.])*len(image.pixels)
    image.pixels.foreach_get(disk)
    assert bytes(image.packed_file.data) == texture_path.read_bytes()
    for start in range(0,len(old),4):
        if start//4 not in changed:
            assert disk[start:start+4] == old[start:start+4], start
    assert all(disk[4*i+3]>0. and not old[4*i+3] for i in changed)
    return image,changed


def render_finish(label):
    images = []
    for mode in ('clay','lookdev'):
        images.extend(bt.render_standard_views(
            scene,render_dir,label+'_'+mode,views=list(focus),res=(480,600),samples=16,mode=mode,focus_boxes=focus,
            use_gpu=True,verify_framing=True,comparison_bounds=frame)['renders'])
        images.extend(bt.render_standard_views(
            scene,render_dir,label+'_detail_'+mode,views=list(detail),res=(672,624),samples=16,mode=mode,focus_boxes=detail,
            use_gpu=True,verify_framing=True,comparison_bounds=frame)['renders'])
    return [r | {'sha256':sha256(Path(r['path']).read_bytes()).hexdigest()} for r in images]


body = scene.objects['SM_BaseBody']
original = body.data
baseline = ear_foundation_snapshot(scene)
assert baseline==expected_geometry and temple_uv_snapshot(scene)==expected_uv
assert skin_finish_snapshot(scene,expected_skin)==expected_skin
source_sample = measure_mesh(body)
points,triangles,owners,polygons,tree = source_sample
source_state = vertex_state(original)
shape_keys = shape_key_fingerprint(body)
shape_meta = [{k:v for k,v in row.items() if k!='coordinates_sha256'} for row in shape_keys]
active_id = original.polygons[257].material_index
original_skin = original.materials[active_id]
old_image = original_skin.node_tree.nodes['Image Texture'].image
old_sha = sha256(old_image.packed_file.data).hexdigest()
assert old_sha==expected_uv['packed_image_sha256']
base_color = tuple(original_skin.node_tree.nodes['Mix (Legacy)'].inputs[1].default_value)[:3]
width,height = tuple(old_image.size)
assert 320<=width<=2048 and 256<=height<=2048
old = array('f',[0.])*len(old_image.pixels)
old_image.pixels.foreach_get(old)

parents = {int(i):tuple(row) for i,row in profile_study['midpoint_parents'].items()}
loops = profile_study['control_loops']
affected,old_polys,old_tris,untouched = replacement_plan(original,parents,(triangles,owners))
clone,ids = update_mesh_with_support(original,affected,parents,old_polys,old_tris,shape_meta)
assert ids==profile_study['source_vertex_ids']
assert verify_clone(clone,ids,source_state,parents,untouched)==profile_study['closed_loop_edges_verified']
clone.name = 'Tarin eye shell with localized skin finish'
stations = stations_for_shader(orbits,loops,points)
allowed = {i for rows in stations.values() for row in rows for i in row['ids'].values()}
shade_neighborhood = allowed | {i for rows in orbits.values() for row in rows for i in (row[1], row[10])}
focus = bc.face_focus_boxes(scene)
frame = {'min':[-.537,-.2685,0.], 'max':[.537,.2685,1.79], 'center':[0.,0.,.895], 'size':[1.074,.537,1.79]}
detail = {
    'eye_corners':{'target':[0.,-.054,1.654],'offset':[0.,-.253,.007],'lens':82.},
    'eyes_three_quarter':{'target':[0.,-.054,1.655],'offset':[.145,-.265,.012],'lens':78.},
    'eyes_far_quarter':{'target':[0.,-.053,1.655],'offset':[-.178,-.231,.008],'lens':78.},
    'orbital_profile':{'target':[.033,-.055,1.657],'offset':[.32,-.028,.01],'lens':77.},
}
eyes = {side:scene.objects['SM_Eye_Seated_'+side] for side in orbits}
source_eyes = {side:measure_mesh(obj) for side,obj in eyes.items()}
eye_uv = {side:triangle_texture_coordinates(obj,source_eyes[side][1]) for side,obj in eyes.items()}
results = []
temporary = []
skin = None
try:
    body.data = clone
    bpy.context.view_layer.update()
    neutral = measure_mesh(body)[0]
    assert all(p==points[old_id] for p,old_id in zip(neutral,ids,strict=True) if old_id<len(points))
    basis = body.data.shape_keys.reference_key
    key = body.shape_key_add(name='Tarin Vey fitted upper and lower eyelid shell',from_mix=False)
    key.relative_key = basis
    key.value = 1.
    inverse = body.matrix_world.to_3x3().inverted()
    moves = {int(i):Vector(v)/1000. for i,v in profile_trial['offsets_mm'].items()}
    fitted = apply_moves(body,key,basis,inverse,ids,moves)
    world = fitted[0]
    assert max((p-n-moves.get(i,Vector())).length for p,n,i in zip(world,neutral,ids,strict=True))<7e-7
    expected_sight = sight(fitted[-1],source_eyes)
    assert expected_sight==profile_trial['visibility']
    assert oral_counts(fitted[-1])==baseline['mouth_aperture']
    assert clone.polygons[257].material_index == active_id
    skin = original_skin.copy()
    skin.name = 'Tarin Umber with fitted eyelid tones'
    clone.materials.append(skin)
    new_index = len(clone.materials)-1
    texture_node = skin.node_tree.nodes['Image Texture']
    fit_geometry = bc.evaluated_mesh_fingerprint(body)
    texture_dir = Path(appearance_dir)
    texture_dir.mkdir(parents=True,exist_ok=True)
    for label,strength in (('moderate',.72),('full',1.)):
        authored,diagnostics = plan_tarin_lid_finish(stations,base_color,strength)
        assert set(authored)<=allowed and all(len(p)==4 and all(isfinite(v) for v in p)
                                              and all(0.<=v<=1. for v in p[:3]) and 0.<=p[3]<=.800001
                                              for p in authored.values())
        projected,face_ids = rasterize(clone,world,ids,authored,active_id,width,height)
        assert face_ids and all(set(ids[i] for i in clone.polygons[f].vertices)<=shade_neighborhood for f in face_ids)
        texture_path = texture_dir/f'Tarin_Eyelid_Skin_{label}.png'
        image,changed = export_texture(f'Tarin eyelid skin {label}',texture_path,old,projected,width,height,
                                       old_image.colorspace_settings.name)
        temporary.append(image)
        texture_node.image = image
        for face in face_ids:
            clone.polygons[face].material_index = new_index
        bpy.context.view_layer.update()
        assert bc.evaluated_mesh_fingerprint(body)==fit_geometry
        assert all(bc.evaluated_mesh_fingerprint(scene.objects[n])==value for n,value in baseline['other_meshes'].items())
        assert clone.polygons[257].material_index==active_id and original_skin.node_tree.nodes['Image Texture'].image==old_image
        # Compare material slots and UV signatures outside the touched orbital faces.
        signatures = Counter(polygon_signature(source_face_data(clone,poly),ids) for poly in clone.polygons
                             if poly.index not in face_ids)
        missing = untouched-signatures
        assert not any(key[0][0] not in shade_neighborhood for key in missing)
        result = {'label':label,'strength':strength,'technical_pass':True,'authored_vertex_count':len(authored),
                  'painted_faces':len(face_ids),'changed_texels':len(changed),
                  'preserved_texels':width*height-len(changed),'protected_brow_and_scar_sha256':old_sha,
                  'packed_texture':str(texture_path),'texture_sha256':sha256(image.packed_file.data).hexdigest(),
                  'fitted_geometry_sha256':fit_geometry,'geometry_visibility':expected_sight,'native_diagnostics':diagnostics,
                  'renders':render_finish(label)}
        results.append(result)
        for face in face_ids:
            clone.polygons[face].material_index = active_id
finally:
    body.data = original
    bpy.context.view_layer.update()
    bpy.data.meshes.remove(clone)
    if skin is not None:
        bpy.data.materials.remove(skin)
    for image in temporary:
        bpy.data.images.remove(image)
assert shape_key_fingerprint(body)==shape_keys and measure_mesh(body)[0]==points
assert temple_uv_snapshot(scene)==expected_uv and skin_finish_snapshot(scene,expected_skin)==expected_skin
results.insert(0,{'label':'source','technical_pass':True,'renders':render_finish('source')})
with open(report_path,'x') as stream:
    json.dump({'source_restored':True,'bound_geometry_witness':'moderate','source_base_color':base_color,
               'texture_dimensions':[width,height],'variants':results},stream)
print('__ORCH_JSON__:'+json.dumps({'source_restored':True,'passing_variants':[v['label'] for v in results]}))
