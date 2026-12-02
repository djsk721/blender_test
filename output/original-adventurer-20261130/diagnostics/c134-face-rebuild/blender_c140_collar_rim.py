from hashlib import sha256
from math import isfinite
from pathlib import Path

from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def front_rim_metrics(points, top, angles):
    images = project_rim(points,top,scene,focus)
    xy = images['face_front']
    chain = sorted((angles[c], columns[c][-1]) for c in columns if abs(angles[c])<68.)
    heights = [(angle,xy[index][0],xy[index][1]) for angle,index in chain]
    gradients = [(b[2]-a[2])/(b[1]-a[1]) for a,b in zip(heights,heights[1:]) if abs(b[1]-a[1])>1.]
    return {
        'front_rim_xy_by_angle':heights,
        'maximum_projected_vertical_step_px':max(abs(b[2]-a[2]) for a,b in zip(heights,heights[1:])),
        'maximum_projected_slope_change':max(abs(b-a) for a,b in zip(gradients,gradients[1:])),
        'all_camera_projections':images,
    }


body = scene.objects['SM_BaseBody']
stand = scene.objects['SM_Collar_Stand']
eyes = {side:scene.objects['SM_Eye_Seated_'+side] for side in orbits}
assert candidate_receipt()=={'geometry':expected_geometry,'optics':expected_optics}
assert collar_receipt(stand) == expected_stand
source = measure_mesh(body)
from_study = measure_mesh(stand)
points = collar_controls(stand)
basis = stand.data.shape_keys.reference_key
original = [stand.matrix_world @ v.co for v in basis.data]
assert len(points) == len(original) == 160
assert all((a - Vector(controls[i]['source_mm'])*.001).length<1e-6
           and (b - Vector(controls[i]['study_mm'])*.001).length<1e-6
           for i,(a,b) in enumerate(zip(original,points,strict=True)))
columns = {i:[i+32*r for r in range(5)] for i in range(32)}
top = [row[-1] for row in columns.values()]
assert set(top)==set(top_rim)
edges = {tuple(sorted(e.vertices)) for e in stand.data.edges}
assert all(tuple(sorted((a,b))) in edges for row in columns.values() for a,b in zip(row,row[1:]))
angles = {c:top_angles[row[-1]] for c,row in columns.items()}
allowed = {i for c,row in columns.items() if abs(angles[c]) <= 79. for i in row[2:]}
focus = bc.face_focus_boxes(scene)
detail = {name:MOUTH_DETAIL_CAMERAS[name] for name in ('muzzle_frontal','muzzle_profile')}
frame = {'min':[-.537,-.2685,0.],'max':[.537,.2685,1.79],'center':[0.,0.,.895],'size':[1.074,.537,1.79]}
sides = {name:measure_mesh(scene.objects[name]) for name in ('SM_Collar_Lapel_L','SM_Collar_Lapel_R')}
attachments = sides | {'SM_Top_WoolShirt':measure_mesh(scene.objects['SM_Top_WoolShirt'])}
baseline_contacts = {name:component_pairs(from_study,sample) for name,sample in attachments.items()}
baseline_body_contacts = component_pairs(source,from_study)
baseline_overlap = geometrical_overlap(from_study,range(len(from_study[0])))
prior_metrics = front_rim_metrics(points,top,angles)
prior_clearance = show_lower_face(source,from_study,sides)
assert abs(prior_clearance['chin_collar_gap_mm']-expected_study_clearance)<.002
raw, notes = plan_tarin_collar_rim(dict(enumerate(original)),dict(enumerate(points)),columns,angles,allowed,form_label)
moves = {i:Vector(v) for i,v in raw.items() if Vector(v).length>1e-8}
assert moves and set(moves)<=allowed
assert all(all(map(isfinite,v)) and v.x==v.y==0. and abs(v.z)<=.004001 for v in moves.values())
key = build_shape(stand,'Tarin Vey fair standing collar across the front rim',moves)
snapshot = None
try:
    bpy.context.view_layer.update()
    shaped = measure_mesh(stand)
    evaluated = collar_controls(stand)
    assert all(evaluated[i]==points[i] for i in range(len(points)) if i not in moves)
    assert max((evaluated[i]-points[i]-v).length for i,v in moves.items())<7e-7
    assert shaped[3]==from_study[3] and len(shaped[0])==len(from_study[0])
    actual_clearance = show_lower_face(source,shaped,sides)
    current_metrics = front_rim_metrics(evaluated,top,angles)
    new_neck = sorted(component_pairs(source,shaped)-baseline_body_contacts)
    new_attachments = {name:sorted(component_pairs(shaped,sample)-baseline_contacts[name])
                       for name,sample in attachments.items()}
    new_overlaps = sorted(geometrical_overlap(shaped,range(len(shaped[0])))-baseline_overlap)
    moved_evaluated = {i for i,(a,b) in enumerate(zip(shaped[0],from_study[0],strict=True)) if (a-b).length>1e-7}
    minimum_normal = normal_alignment(from_study[0],shaped[0],from_study[1],moved_evaluated)
    receipt = candidate_receipt()
    geometry = receipt['geometry']
    original_keys = expected_stand['shape_keys']
    collar = collar_receipt(stand)
    minimum_projected_gap = min(q['vertical_gap_px'] for q in actual_clearance['projected_gap']['face_three_quarter'].values())
    checks = {
        'preserved_head_globes_and_skin': all(value==geometry[key] for key,value in expected_geometry.items()
                                         if key!='other_meshes') and receipt['optics']==expected_optics,
        'all_other_geometry_exact': all(geometry['other_meshes'][name]==value
                                       for name,value in expected_geometry['other_meshes'].items() if name!=stand.name),
        'collar_has_same_solidify_and_existing_shapes': collar['solidify']==expected_stand['solidify']
                          and collar['shape_keys'][:-1]==original_keys,
        'no_new_neck_or_garment_intersections':not new_neck and not any(new_attachments.values())
                    and not actual_clearance['visible_chin_intersection_pairs'],
        'no_new_overlaps_or_folds':not new_overlaps and minimum_normal>.5,
    }
    outcome = {
        'label':form_label,'technical_pass':all(checks.values()),'checks':checks,
        'witnesses':actual_clearance,'front_rim_before':prior_metrics,'front_rim':current_metrics,
        'minimum_3q_clearance_px':minimum_projected_gap,'new_neck_contacts':new_neck,
        'new_garment_contacts':new_attachments,'new_self_overlaps':new_overlaps,'minimum_normal_dot':minimum_normal,
        'stand_offsets_mm':{i:list(v*1000.) for i,v in moves.items()},'native_diagnostics':notes,
    }
    if selection:
        assert outcome['technical_pass'] and all(selection[k]==v for k,v in json.loads(json.dumps(outcome)).items())
        assert not Path(save_path).exists()
        snapshot = receipt | {'collar_editability':collar}
        bpy.ops.wm.save_as_mainfile(filepath=save_path,copy=True,compress=True)
    elif outcome['technical_pass']:
        outcome['renders'] = render_finish(form_label)
finally:
    stand.shape_key_remove(key)
    stand.update_tag(refresh={'DATA'})
    bpy.context.view_layer.update()
assert candidate_receipt()=={'geometry':expected_geometry,'optics':expected_optics}
assert collar_receipt(stand)==expected_stand
with open(report_path,'x') as stream:
    json.dump({'source_restored':True,'variants':[outcome],'candidate_snapshot':snapshot},stream)
print('__ORCH_JSON__:'+json.dumps({'source_restored':True,'technical_pass':outcome['technical_pass']}))
