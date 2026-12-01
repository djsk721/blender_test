from hashlib import sha256
import json
from pathlib import Path

base=Path('output/original-adventurer-20261130').resolve()
source=base/'production-02/checkpoints/151_face_candidate_139.blend'
preview_path=base/'face-native-c151-scar-and-dorsum-controls-preview.json'
study_path=base/'face-native-c151-combined-scar-and-dorsum-study.json'
checkpoint='ckpt_151'
preview=json.loads(preview_path.read_text())
study=json.loads(study_path.read_text())[checkpoint]
source_sha=sha256(source.read_bytes()).hexdigest()
assert preview['source_sha256']==study['sha256']==source_sha
r=study['form']['variants'][0]
assert r['offsets_world_um']==preview['SM_BaseBody']
assert r['scar_body_intersection_triangles']==0 and r['scar_offset_error_m']<7e-7 and r['body_offset_error_m']<7e-7
assert not r['edit_quality']['new_inverted'] and not r['edit_quality']['new_collapsed'] and not r['new_nonadjacent_triangle_overlaps']
assert len(r['fixed_renders'])==6 and not any(x['new_deep_mouth_openings'] for x in r['exact_mouth_lattice'].values())
keys={'SM_Brow_HealedCut_R':{'Tarin_SeatedHealedBrowScar':preview['SM_Brow_HealedCut_R']}}
if r['offsets_world_um']:
    keys['SM_BaseBody']={'Tarin_FairedNasalDorsumAndTip':r['offsets_world_um']}
control_path=base/'face-native-c151-scar-and-dorsum-controls.json'
with control_path.open('x') as f:
    json.dump({'checkpoint':checkpoint,'source_sha256':source_sha,'edits_by_mesh':keys},f,separators=(',',':'))
    f.write('\n')
hashes=preview['diagnostic_hashes'].copy()
for path in (preview_path,study_path,control_path):
    hashes[path.relative_to(base).as_posix()]=sha256(path.read_bytes()).hexdigest()
for name,want in hashes.items():
    assert sha256((base/name).read_bytes()).hexdigest()==want
selected_path=base/'face-native-c151-scar-and-dorsum-selection.json'
with selected_path.open('x') as f:
    json.dump({'source_checkpoint':checkpoint,'source_sha256':source_sha,'body_controls':r['body_controls'],
       'scar_controls':preview['scar_control_count'],'changed_scope':sorted(keys),'nose_variant':preview['nose_selection'],
       'scar_variant':preview['scar_selection'],'artifact_sha256':hashes,
       'matched_diagnostic_images':{Path(item['path']).relative_to(base).as_posix():sha256(Path(item['path']).read_bytes()).hexdigest() for item in r['fixed_renders']},
       'mouth_lattice':r['exact_mouth_lattice'],'eye_visibility_ratios':r['eye_visibility_ratios']},f,indent=2)
    f.write('\n')
order=base/'face-native-align-the-healed-brow-scar-and-fair-the-dorsum.md'
nose="Preserve the current nose and entire body mesh." if not r['body_controls'] else f"""Apply the independently selected nose edit `{preview['nose_selection']}` on `SM_BaseBody`. It preserves the broad alae, chin, lips, eye root and visibility of the original amber gaze. The native check measured no new body intersections or change to mouth closure in the six views."""
with order.open('x') as f:
    f.write(f"""# Align the right brow scar and check the face profile

Open editable `{checkpoint}` with SHA-256 `{source_sha}` through the native OpenCode character-artist, sculpting and retopology skills and Blender MCP. The selected original pale scar aligns with the existing brow gap and remains compact in the matched front and two oblique studies. The exact Blender fit clears all sampled scar triangle interiors and has no skin intersections. Preserve the separately validated eyebrow projection and both original globes.

{nose}

Verify SHA-256 `{sha256(control_path.read_bytes()).hexdigest()}` for `{control_path.name}` at `Path(bpy.data.filepath).resolve().parents[2]`. Read `doc['edits_by_mesh']` as one existing mesh name mapped to one editable relative key name and that key's dictionary of vertex IDs to signed world XYZ micrometre offsets. Apply each such key through the inverse current world 3×3 after converting to metres, with value 1 and the current Basis as the reference. Keep all previous key values, object inventory and transforms, native topology, UV layers, materials, weights, signed-in images, lights and cameras. Render the nine fixed face stage images for three independent GPT-6.2 Sol reports.
""")
print(sorted(keys),r['body_controls'],preview['scar_control_count'])
