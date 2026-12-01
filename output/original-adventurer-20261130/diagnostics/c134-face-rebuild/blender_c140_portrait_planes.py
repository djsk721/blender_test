from collections import defaultdict, deque
from hashlib import sha256
from math import hypot, isfinite
from pathlib import Path

from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import barycentric_transform


body = scene.objects['SM_BaseBody']
eyes = {side: scene.objects['SM_Eye_Seated_' + side] for side in orbits}
assert candidate_receipt() == {'geometry': expected_geometry, 'optics': expected_optics}
source = measure_mesh(body)
points, triangles, _, faces, surface = source
ids = range(len(points))
assert len(points) == 13099 and len(faces) == 14398
adjacency = defaultdict(set)
for face in faces:
    for a,b in zip(face, face[1:]+face[:1], strict=True):
        adjacency[a].add(b)
        adjacency[b].add(a)

ordered = {}
for side, rows in orbits.items():
    reverse = points[rows[16][7]].z < points[rows[48][7]].z
    columns = [rows[(-c if reverse else c)%64] for c in range(64)]
    ordered[side] = [row if row[0] is not None else [row[1], *row[1:]] for row in columns]
wet = {i for rows in ordered.values() for row in rows for i in row[7:]}
dry = {row[r]: side for side,rows in ordered.items() for row in rows for r in range(2,7)}
mouth_guard = set(oral_landmarks)
assert len(mouth_guard) == 15
for i,xyz in oral_landmarks.items():
    assert (points[i]*1000.-Vector(xyz)).length < .0001
parts = {name: measure_mesh(scene.objects[name]) for name in original_mesh_names
         if name.startswith(('SM_Brow_', 'SM_Hair_', 'SM_Ear_', 'SM_Collar_', 'SM_Top_Wool'))}
old_part_contacts = {name: component_pairs(source, part) for name,part in parts.items()}
attached = {i for name,pairs in old_part_contacts.items()
            if name.startswith(('SM_Brow_', 'SM_Hair_', 'SM_Ear_')) for f,_ in pairs for i in faces[f]}
front_seam = {i for i,(x,y,z) in enumerate(points)
              if abs(x)<.017 and y<-.065 and 1.5807<z<1.58415}
nose_tip = {i for i,(x,y,z) in enumerate(points) if abs(x)<.0185 and y<-.077 and 1.613<z<1.631}
pinned = wet | attached | mouth_guard | front_seam | nose_tip
facial = {i for i,(x,y,z) in enumerate(points)
          if abs(x)<.075 and -.116<y<.008 and 1.541<z<1.686}
allowed = facial - pinned
assert len(allowed) > 1000 and not (allowed & pinned)
source_overlaps = geometrical_overlap(source, ids)
source_oral = oral_counts(surface)
assert source_oral == expected_geometry['mouth_aperture']
source_eyes = {side: measure_mesh(obj) for side,obj in eyes.items()}
source_eye_pairs = {side: component_pairs(source,sample) for side,sample in source_eyes.items()}
eye_uv = {side: triangle_texture_coordinates(obj, source_eyes[side][1]) for side,obj in eyes.items()}
clearance = {i: signed_clearance(source_eyes[side][-1], points[i])[0] for i,side in dry.items()}
focus = bc.face_focus_boxes(scene)
detail = {
    'malar_oblique': MALAR_JAW_CAMERAS['malar_oblique'],
    'malar_other_quarter': MALAR_JAW_CAMERAS['malar_other_quarter'],
    'muzzle_frontal': MOUTH_DETAIL_CAMERAS['muzzle_frontal'],
    'muzzle_profile': MOUTH_DETAIL_CAMERAS['muzzle_profile'],
}
frame = {'min':[-.537,-.2685,0.], 'max':[.537,.2685,1.79], 'center':[0.,0.,.895], 'size':[1.074,.537,1.79]}
visibility = sight(surface, source_eyes)
dense = sight(surface, source_eyes, profile_scale=3, profile_only=True)
witnesses = portrait_witnesses(surface)
assert witnesses == expected_witnesses
source_receipt = {'label': 'source','technical_pass': True,'witnesses': witnesses,
                  'visibility': visibility, 'dense_profile': dense}
snapshot = None

if form_label == 'source':
    source_receipt['renders'] = render_finish('source')
    outcome = source_receipt
else:
    strength = {'moderate': .70, 'full': 1.}[form_label]
    offsets, notes = plan_tarin_portrait_planes(dict(enumerate(points)), ordered, dict(adjacency), allowed, pinned, strength)
    moves = {i:Vector(v) for i,v in offsets.items() if Vector(v).length > 1e-8}
    assert moves and set(moves) <= allowed
    assert all(all(map(isfinite, v)) and v.length <= .007001 and hypot(v.x,v.z) <= .004301 for v in moves.values())
    basis = body.data.shape_keys.reference_key
    key = body.shape_key_add(name='Tarin Vey connected orbital cheek and jaw planes', from_mix=False)
    key.relative_key = basis
    key.value = 1.
    inv = body.matrix_world.to_3x3().inverted()
    try:
        zero = Vector()
        for i,vertex in enumerate(key.data):
            vertex.co = basis.data[i].co + inv @ moves.get(i,zero)
        body.update_tag(refresh={'DATA'})
        bpy.context.view_layer.update()
        updated = measure_mesh(body)
        actual, _, _, polygons, new_surface = updated
        assert all(actual[i] == points[i] for i in set(ids)-moves.keys())
        assert max((actual[i]-points[i]-move).length for i,move in moves.items()) < 7e-7
        oral = oral_counts(new_surface)
        new_visibility = sight(new_surface, source_eyes)
        new_dense = sight(new_surface, source_eyes, profile_scale=3, profile_only=True)
        new_witnesses = portrait_witnesses(new_surface)
        attachment_warnings = {}
        for name,part in parts.items():
            now = component_pairs(updated,part)
            gained = sorted(now-old_part_contacts[name])
            detached = sorted(old_part_contacts[name]-now) if name.startswith(('SM_Brow_', 'SM_Hair_', 'SM_Ear_')) else []
            if gained or detached:
                attachment_warnings[name] = {'gained':gained,'detached':detached}
        dry_penetrations = {}
        for i in moves.keys() & dry.keys():
            q = signed_clearance(source_eyes[dry[i]][-1], actual[i])[0]
            if q < min(-.00005,clearance[i]-.000075):
                dry_penetrations[i] = [clearance[i]*1000.,q*1000.]
        new_eye_pairs = {side: sorted((p,t) for p,t in component_pairs(updated,sample)-source_eye_pairs[side]
                                      if set(faces[p]).intersection(moves))
                         for side,sample in source_eyes.items()}
        overlap = sorted(geometrical_overlap(updated,ids)-source_overlaps)
        minimum = normal_alignment(points,actual,triangles,moves.keys())
        receipt = candidate_receipt()
        geom = receipt['geometry']
        checks = {
            'same_topology_and_protected_regions': polygons==faces and all(actual[i]==points[i] for i in pinned),
            'no_new_skin_overlaps_or_inverted_surfaces': not overlap and minimum>.50,
            'preserved_skin_attachments': not attachment_warnings,
            'same_closed_mouth': all(row['area_mm2']<=source_oral[k]['area_mm2']+.0251 for k,row in oral.items()),
            'no_new_globe_penetration': not dry_penetrations and not any(new_eye_pairs.values()),
            'preserved_readable_iris': all(
                .94*row['iris'] <= new_visibility[k]['iris']
                and (.80 if portrait_profile and k.endswith('/side') else .88)*row['samples']
                    <= new_visibility[k]['samples'] <= 1.14*row['samples']+3
                and max(new_visibility[k]['components'][1:],default=0)<=3 for k,row in visibility.items())
                and all(row['iris']>=.94*dense[k]['iris'] and max(row['components'][1:],default=0)<=4
                        for k,row in new_dense.items()),
            'same_preexisting_shape_keys_and_other_meshes':
                geom['shape_keys'][:-1]==expected_geometry['shape_keys']
                and geom['other_meshes']==expected_geometry['other_meshes'],
            'same_skin_uv_scar_texture_and_optics':
                geom['skin_finish']==expected_skin
                and geom['temple_uv']['uv_layer_sha256']==expected_uv['uv_layer_sha256']
                and geom['temple_uv']['packed_image_sha256']==expected_uv['packed_image_sha256']
                and receipt['optics']==expected_optics,
        }
        outcome = {
            'label':form_label,'strength':strength,'technical_pass':all(checks.values()),'checks':checks,
            'witnesses':new_witnesses,'mouth_aperture':oral,'visibility':new_visibility,'dense_profile':new_dense,
            'affected_vertices':len(moves),'native_diagnostics':notes,'minimum_normal_dot':minimum,
            'moves_mm':{i:list(v*1000.) for i,v in moves.items()},'new_overlap':overlap,
            'new_eye_pairs':new_eye_pairs,'dry_penetrations':dry_penetrations,'attachment_warnings':attachment_warnings,
        }
        if selection:
            assert outcome['technical_pass']
            assert all(selection[k]==v for k,v in json.loads(json.dumps(outcome)).items())
            assert not Path(save_path).exists()
            snapshot = receipt
            bpy.ops.wm.save_as_mainfile(filepath=save_path, copy=True, compress=True)
        elif outcome['technical_pass']:
            outcome['renders'] = render_finish(form_label)
    finally:
        body.shape_key_remove(key)
        body.update_tag(refresh={'DATA'})
        bpy.context.view_layer.update()
assert candidate_receipt() == {'geometry': expected_geometry, 'optics': expected_optics}
with open(report_path,'x') as stream:
    json.dump({'source_restored':True,'variants':[outcome],'candidate_snapshot':snapshot},stream)
print('__ORCH_JSON__:'+json.dumps({'source_restored':True,'technical_pass':outcome['technical_pass']}))
