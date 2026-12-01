from hashlib import sha256
import json
from pathlib import Path

base=Path('output/original-adventurer-20261130').resolve()
checkpoint='ckpt_150'
source=base/'production-02/checkpoints/150_face_candidate_138.blend'
preview=base/'face-native-c150-merged-face-controls-preview.json'
study=base/'face-native-c150-merged-brow-face-study.json'
payload=json.loads(preview.read_text())
evidence=json.loads(study.read_text())[checkpoint]

def digest(path):
    return sha256(path.read_bytes()).hexdigest()

assert digest(source)==payload['source_sha256']==evidence['sha256']
assert evidence['form']['original_eye_transform_mesh_and_gaze_preserved']
assert len(evidence['form']['variants'])==1
r=evidence['form']['variants'][0]
assert not r['edit_quality']['new_collapsed'] and not r['edit_quality']['new_inverted']
assert not r['new_nonadjacent_triangle_overlaps']
assert not any(r['new_deep_mouth_openings'] for r in r['exact_mouth_lattice'].values())
assert payload['offsets_world_um']==r['offsets_world_um']
assert r['max_transfer_error_m']<7e-7
assert len(r['fixed_renders'])==6 and len(r['detail_renders'])==8
brow_path=base/'face-native-c150-reproject-brows-study.json'
brow_review_path=base/'diagnostics/c150-reproject-brows/comparison/independent-brow-comparison.json'
brow=json.loads(brow_path.read_text())[checkpoint]
independent=json.loads(brow_review_path.read_text())
answer=json.loads(independent['provider']['text'])
assert independent['failure'] is None and independent['source_sha256']==brow['sha256']==evidence['sha256']
preferred=answer['preferred_candidate']
assert answer['meaningfully_improved'] and independent['variants'][preferred]=='brow_projection_registered_to_saved_face'
for panels in independent['comparison_images'].values():
    sample=next(d for d in panels if d['panel']==preferred)
    assert digest(base/sample['path'])==sample['sha256']
uv=brow['form']
assert r['expected_uv_corners_changed']==uv['edited_corners']==len(uv['new_uv_values'])
assert r['brow_uv_layer']==uv['uv_layer']=='AnteriorBrowProjection'
native_name='Tarin_ClarifiedLipAndMuzzlePlanes'
controls=base/'face-native-c150-selected-face-planes-controls.json'
with controls.open('x') as f:
    json.dump({'source_checkpoint':checkpoint,'source_sha256':evidence['sha256'],
               'SM_BaseBody':{native_name:r['offsets_world_um']},
               'brow_uv':{'layer':uv['uv_layer'],'loop_indices':uv['new_uv_values']}},f,separators=(',',':'))
    f.write('\n')
selector=base/'face-native-c150-selected-face-planes-selection.json'
raw_inputs=(preview,study,controls,brow_path,brow_review_path,base/'face-native-c150-orbital-section-census.json',
            base/'face-native-c150-orbital-closeup-study.json',base/'face-native-c150-neutral-face-baseline-study.json')
hashes={p.relative_to(base).as_posix():digest(p) for p in raw_inputs}
for name,hash_value in payload['source_files_sha256'].items():
    assert digest(base/name)==hash_value,name
    hashes[name]=hash_value
images={Path(v['path']).relative_to(base).as_posix():digest(Path(v['path'])) for v in r['fixed_renders']+r['detail_renders']}
with selector.open('x') as f:
    json.dump({'source_checkpoint':checkpoint,'source_sha256':evidence['sha256'],'body_controls':r['body_controls'],
               'selected_variants':payload['selected_variants'],'diagnostic_decisions':payload['diagnostic_decisions'],
               'brow_uv_layer':uv['uv_layer'],'brow_loop_control_count':uv['edited_corners'],'brow_reviewer_session_id':independent['provider']['session_id'],
               'artifact_sha256':hashes,'matched_diagnostic_images':images,'measured_eye_visibility_ratios':r['eye_visibility_ratios'],
               'mouth_validation':r['exact_mouth_lattice'],'native_body_triangle_quality':r['edit_quality'],
               'max_combined_native_transfer_error_m':r['max_transfer_error_m']},f,indent=2)
    f.write('\n')
order=base/'face-native-seat-the-lower-lid-and-clarify-facial-planes.md'
names=', '.join(payload['selected_variants'].values())
with order.open('x') as f:
    f.write(f"""# Refine Tarin’s audited lower-face anatomy

Load `{checkpoint}` with SHA-256 `{evidence['sha256']}` in native OpenCode using the character-artist, sculpting and retopology skills and Blender MCP. Independent diagnostic sessions selected the following modeled changes from the matched renders: {names}. The combined native test confirmed the transfer and no loss of mouth closure. Leave both eye meshes and their pose, iris colors and gaze untouched. Preserve the original square taper, broad nose, scar, and full character silhouette.

Verify SHA-256 `{digest(controls)}` for `{controls.name}` in `Path(bpy.data.filepath).resolve().parents[2]`. Add a single editable relative key `{native_name}` on `SM_BaseBody`. Read `doc['SM_BaseBody'][{native_name!r}]` as {r['body_controls']} native vertex IDs mapped to signed world XYZ micrometre vectors. Copy the current Basis, apply the exact offsets after converting to metres and through the inverse world 3×3, and set the key value to 1. Preserve connected topology, transforms, shape keys, all other UV layers, original materials, cameras, lighting and all other meshes.

On the same scoped body mesh, apply the independently preferred brow registration. The mapping `doc['brow_uv']['loop_indices']` has {uv['edited_corners']} exact native loop indices and two-float UV coordinates for the existing layer `{uv['uv_layer']}`. Apply only those UV coordinates. Keep the main UV atlas, underpaint layer, texture data, materials, and physical scar exact. The brow reprojection was visibly cleaner in matched front and both oblique Blender views. Keep the original aperture trajectory and protect the visible iris in side and oblique views.

The native Blender mesh checks found zero new non-adjacent intersections, inverted or degenerate triangles, and zero new deep mouth openings in all six diagnostic angles. Apply the measured controls and capture all nine fixed production views for the mandatory three independent GPT-6.2 Sol reviewers.
""")
print(r['body_controls'],names)
