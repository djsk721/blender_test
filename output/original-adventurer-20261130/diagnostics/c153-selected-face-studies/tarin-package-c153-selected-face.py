from hashlib import sha256
import json
from pathlib import Path

base=Path('output/original-adventurer-20261130').resolve()
checkpoint='ckpt_153'
source=base/'production-02/checkpoints/153_face_candidate_141.blend'
preview=base/'face-native-c153-face-controls-preview.json'
study=base/'face-native-c153-selected-face-studies-study.json'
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
native_name='Tarin_LowerLidWrapAndCorners'
controls=base/'face-native-c153-selected-face-planes-controls.json'
with controls.open('x') as f:
    json.dump({'source_checkpoint':checkpoint,'source_sha256':evidence['sha256'],
               'SM_BaseBody':{native_name:r['offsets_world_um']}},f,separators=(',',':'))
    f.write('\n')
selector=base/'face-native-c153-selected-face-planes-selection.json'
raw_inputs=(preview,study,controls,base/'face-native-c153-orbital-closeup-study.json',
            base/'face-native-c153-lip-cheek-planes-study.json')
hashes={p.relative_to(base).as_posix():digest(p) for p in raw_inputs}
for name,hash_value in payload['source_files_sha256'].items():
    assert digest(base/name)==hash_value,name
    hashes[name]=hash_value
images={Path(v['path']).relative_to(base).as_posix():digest(Path(v['path'])) for v in r['fixed_renders']+r['detail_renders']}
with selector.open('x') as f:
    json.dump({'source_checkpoint':checkpoint,'source_sha256':evidence['sha256'],'body_controls':r['body_controls'],
               'selected_variants':payload['selected_variants'],'diagnostic_decisions':payload['diagnostic_decisions'],
               'artifact_sha256':hashes,'matched_diagnostic_images':images,'measured_eye_visibility_ratios':r['eye_visibility_ratios'],
               'mouth_validation':r['exact_mouth_lattice'],'native_body_triangle_quality':r['edit_quality'],
               'max_combined_native_transfer_error_m':r['max_transfer_error_m']},f,indent=2)
    f.write('\n')
order=base/'face-native-reconstruct-the-lower-lid-wrap.md'
names=', '.join(payload['selected_variants'].values())
with order.open('x') as f:
    f.write(f"""# Reconstruct Tarin’s lower-lid wrap

Load `{checkpoint}` with SHA-256 `{evidence['sha256']}` in native OpenCode using the character-artist, sculpting and retopology skills and Blender MCP. The independent matched-view diagnostics selected `{names}`. The combined native test confirmed the transfer and no loss of mouth closure. Leave both eye meshes and their pose, iris colors and gaze untouched. Preserve the original square taper, broad nose, scar, and full character silhouette.

Verify SHA-256 `{digest(controls)}` for `{controls.name}` in `Path(bpy.data.filepath).resolve().parents[2]`. Add a single editable relative key `{native_name}` on `SM_BaseBody`. Read `doc['SM_BaseBody'][{native_name!r}]` as {r['body_controls']} native vertex IDs mapped to signed world XYZ micrometre vectors. Copy the current Basis, apply the exact offsets after converting to metres and through the inverse world 3×3, and set the key value to 1. Preserve connected topology, transforms, shape keys, UVs, original materials, cameras, lighting and all other meshes. Apply the chosen lower-lid arc and tapered corner junctions. Preserve the visible iris in side and oblique views.

The native Blender mesh checks found zero new non-adjacent intersections, inverted or degenerate triangles, and zero new deep mouth openings in all six diagnostic angles. Apply the measured controls and capture all nine fixed production views for the mandatory three independent GPT-6.2 Sol reviewers.
""")
print(r['body_controls'],names)
