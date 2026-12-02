from collections import deque
from hashlib import sha256
from math import hypot, isfinite
from pathlib import Path

from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import barycentric_transform


def chin_world_samples(mesh):
    points, triangles, _, _, _ = mesh
    samples = []
    subset = set()
    for index, face in enumerate(triangles):
        a,b,c = (points[i] for i in face)
        midpoint = (a+b+c)/3.
        if -.047 <= midpoint.y or not 1.541 <= midpoint.z <= 1.575 or abs(midpoint.x) >= .056:
            continue
        subset.add(index)
        samples.extend((a,b,c,(a+b)*.5,(b+c)*.5,(a+c)*.5,midpoint))
    return samples, subset


def build_shape(obj, name, moves):
    basis = obj.data.shape_keys.reference_key if obj.data.shape_keys else obj.shape_key_add(name='Basis')
    key = obj.shape_key_add(name=name, from_mix=False)
    key.relative_key = basis
    key.value = 1.
    inv = obj.matrix_world.to_3x3().inverted()
    zero = Vector()
    for i,v in enumerate(key.data):
        v.co = basis.data[i].co + inv @ moves.get(i,zero)
    obj.update_tag(refresh={'DATA'})
    return key


def collar_controls(obj):
    active = [modifier for modifier in obj.modifiers if modifier.show_viewport]
    assert all(modifier.type == 'SOLIDIFY' for modifier in active), [(m.name,m.type) for m in active]
    try:
        for modifier in active:
            modifier.show_viewport = False
        bpy.context.view_layer.update()
        native = measure_mesh(obj)[0]
        assert len(native) == len(obj.data.vertices)
        return native
    finally:
        for modifier in active:
            modifier.show_viewport = True
        bpy.context.view_layer.update()


def collar_receipt(obj):
    return {
        'shape_keys':shape_key_fingerprint(obj),
        'solidify': [{'name':m.name,'enabled':m.show_viewport,'thickness':m.thickness,'offset':m.offset}
                     for m in obj.modifiers if m.type=='SOLIDIFY'],
        'native_vertex_count':len(obj.data.vertices),
    }


def show_lower_face(body_mesh, collar_mesh, sides):
    chin, region = chin_world_samples(body_mesh)
    edge = [p for p in collar_mesh[0] if p.y<-.027 and abs(p.x)<.086 and p.z>1.493]
    for sample in sides.values():
        edge.extend(p for p in sample[0] if p.y<-.027 and abs(p.x)<.086 and p.z>1.493)
    closest = min(collar_mesh[-1].find_nearest(q)[3] for q in chin)*1000.
    intersections = {(body_mesh[2][h],collar_mesh[2][g]) for h,g in body_mesh[-1].overlap(collar_mesh[-1]) if h in region}
    profiles = profile_depths(body_mesh[-1])
    slope = {}
    for x in (0,-8,8):
        values = profiles[x]
        slope[x] = max(abs(values[z]['y_mm']-values[z-1]['y_mm']) for z in range(1570,1576))
    return {'profile':profiles,'steepest_step_mm_per_mm':slope,
            'projected_gap':projected_clearance(chin,edge,scene,focus),
            'chin_collar_gap_mm':closest,'visible_chin_intersection_pairs':sorted(intersections),
            'front_collar_highest_z_mm':max(p.z*1000. for p in edge)}


body = scene.objects['SM_BaseBody']
stand = scene.objects['SM_Collar_Stand']
eyes = {side: scene.objects['SM_Eye_Seated_' + side] for side in orbits}
assert candidate_receipt() == {'geometry':expected_geometry,'optics':expected_optics}
source = measure_mesh(body)
stand_source = measure_mesh(stand)
stand_controls = collar_controls(stand)
points,triangles,_,faces,tree = source
garment_points,garment_triangles,_,garment_faces,_ = stand_source
focus = bc.face_focus_boxes(scene)
detail = {name:MOUTH_DETAIL_CAMERAS[name] for name in ('muzzle_frontal','muzzle_profile')}
frame = {'min':[-.537,-.2685,0.],'max':[.537,.2685,1.79],'center':[0.,0.,.895],'size':[1.074,.537,1.79]}
guard_key = body.data.shape_keys.key_blocks['Tarin Vey neutral lip contact']
guard = {i for i,v in enumerate(guard_key.data) if (v.co-guard_key.relative_key.data[i].co).length>3e-7}
assert len(guard)==15
allowed_skin = {i for i,(x,y,z) in enumerate(points)
                if abs(x)<.024 and y<-.059 and 1.563<z<1.5806 and i not in guard}
allowed_stand = {i for i,(x,y,z) in enumerate(stand_controls) if y<-.006 and abs(x)<.064 and z>1.507}
source_eyes = {side:measure_mesh(obj) for side,obj in eyes.items()}
eye_uv = {side:triangle_texture_coordinates(obj, source_eyes[side][1]) for side,obj in eyes.items()}
sides = {n:measure_mesh(scene.objects[n]) for n in ('SM_Collar_Lapel_L','SM_Collar_Lapel_R')}
attachments = sides | {'SM_Top_WoolShirt':measure_mesh(scene.objects['SM_Top_WoolShirt'])}
old_contacts = {name:component_pairs(stand_source,sample) for name,sample in attachments.items()}
sm_body = component_pairs(source,stand_source)
all_shape_keys = shape_key_fingerprint(stand)
old_body_overlaps = geometrical_overlap(source,range(len(points)))
old_stand_overlaps = geometrical_overlap(stand_source,range(len(garment_points)))
old_eyes = sight(tree,source_eyes)
old_eyes_dense = sight(tree,source_eyes,profile_scale=3,profile_only=True)
old_oral = oral_counts(tree)
old_metrics = show_lower_face(source,stand_source,sides)
assert abs(old_metrics['chin_collar_gap_mm']-expected_chin_gap_mm)<.002
snapshot = None

if form_label == 'source':
    outcome = {'label':'source','technical_pass':True,'witnesses':old_metrics,'visibility':old_eyes,
               'dense_profile':old_eyes_dense,'renders':render_finish('source')}
else:
    strength = {'moderate':.70,'full':1.}[form_label]
    raw_skin,raw_stand,notes = plan_tarin_chin_collar(dict(enumerate(points)),dict(enumerate(stand_controls)),
                                                     allowed_skin,allowed_stand,strength)
    body_moves = {i:Vector(v) for i,v in raw_skin.items() if Vector(v).length>1e-8}
    stand_moves = {i:Vector(v) for i,v in raw_stand.items() if Vector(v).length>1e-8}
    assert body_moves and set(body_moves)<=allowed_skin
    assert stand_moves and set(stand_moves)<=allowed_stand
    assert all(all(map(isfinite,v)) and v.length<=.002801 and hypot(v.x,v.z)<=.000801 for v in body_moves.values())
    assert all(all(map(isfinite,v)) and -.006001<=v.z<0. and v.x==v.y==0. for v in stand_moves.values())
    body_key = build_shape(body,'Tarin Vey softened lower lip return',body_moves)
    collar_key = build_shape(stand,'Tarin Vey open the front collar at the jaw',stand_moves)
    try:
        bpy.context.view_layer.update()
        shaped_body,shaped_stand = measure_mesh(body),measure_mesh(stand)
        assert shaped_body[3]==faces and shaped_stand[3]==garment_faces
        for before,after,moves in ((points,shaped_body[0],body_moves),(stand_controls,collar_controls(stand),stand_moves)):
            assert all(before[i]==after[i] for i in range(len(before)) if i not in moves)
            assert max((after[i]-before[i]-v).length for i,v in moves.items())<7e-7
        mouth = oral_counts(shaped_body[-1])
        visible = sight(shaped_body[-1],source_eyes)
        dense = sight(shaped_body[-1],source_eyes,profile_scale=3,profile_only=True)
        new_attach = {name:sorted(component_pairs(shaped_stand,sample)-old_contacts[name])
                      for name,sample in attachments.items()}
        new_neck = sorted(component_pairs(shaped_body,shaped_stand)-sm_body)
        new_body_overlaps = sorted(geometrical_overlap(shaped_body,range(len(points)))-old_body_overlaps)
        new_stand_overlaps = sorted(geometrical_overlap(shaped_stand,range(len(garment_points)))-old_stand_overlaps)
        bounds = show_lower_face(shaped_body,shaped_stand,sides)
        adjacency_minimum = {
            'skin': normal_alignment(points,shaped_body[0],triangles,body_moves.keys()),
            'stand': normal_alignment(garment_points,shaped_stand[0],garment_triangles,
                                      {i for i,(a,b) in enumerate(zip(garment_points,shaped_stand[0],strict=True))
                                       if (a-b).length>1e-7}),
        }
        receipt = candidate_receipt()
        geom = receipt['geometry']
        checks = {
            'same_mouth_and_optics':mouth==old_oral and visible==old_eyes and dense==old_eyes_dense,
            'no_new_self_overlaps_or_folds':not new_body_overlaps and not new_stand_overlaps
                and min(adjacency_minimum.values())>.5,
            'no_new_garment_or_skin_intersections':not any(new_attach.values()) and not new_neck,
            'no_visible_chin_contacts':not bounds['visible_chin_intersection_pairs'],
            'same_existing_skin_identity':geom['shape_keys'][:-1]==expected_geometry['shape_keys']
              and geom['skin_finish']==expected_skin and receipt['optics']==expected_optics
              and geom['temple_uv']['uv_layer_sha256']==expected_uv['uv_layer_sha256']
              and geom['temple_uv']['packed_image_sha256']==expected_uv['packed_image_sha256'],
            'other_objects_exact':all(geom['other_meshes'][name]==value
                                      for name,value in expected_geometry['other_meshes'].items() if name!=stand.name),
        }
        outcome = {'label':form_label,'strength':strength,'technical_pass':all(checks.values()),'checks':checks,
                   'witnesses':bounds,'mouth_aperture':mouth,'visibility':visible,'dense_profile':dense,
                   'minimum_normal_dot':adjacency_minimum,'new_garment_contacts':new_attach,'new_neck_contacts':new_neck,
                   'new_body_overlaps':new_body_overlaps,'new_stand_overlaps':new_stand_overlaps,
                   'body_offsets_mm':{i:list(v*1000.) for i,v in body_moves.items()},
                   'stand_offsets_mm':{i:list(v*1000.) for i,v in stand_moves.items()},'native_diagnostics':notes}
        if selection:
            assert outcome['technical_pass'] and all(selection[k]==v for k,v in json.loads(json.dumps(outcome)).items())
            assert not Path(save_path).exists()
            snapshot = receipt | {'collar_editability':collar_receipt(stand)}
            bpy.ops.wm.save_as_mainfile(filepath=save_path,copy=True,compress=True)
        elif outcome['technical_pass']:
            outcome['renders'] = render_finish(form_label)
    finally:
        body.shape_key_remove(body_key)
        stand.shape_key_remove(collar_key)
        if not all_shape_keys:
            stand.shape_key_clear()
        body.update_tag(refresh={'DATA'})
        stand.update_tag(refresh={'DATA'})
        bpy.context.view_layer.update()
assert candidate_receipt()=={'geometry':expected_geometry,'optics':expected_optics}
assert shape_key_fingerprint(stand)==all_shape_keys
with open(report_path,'x') as stream:
    json.dump({'source_restored':True,'variants':[outcome],'candidate_snapshot':snapshot},stream)
print('__ORCH_JSON__:'+json.dumps({'source_restored':True,'technical_pass':outcome['technical_pass']}))
