from hashlib import sha256
import json
from pathlib import Path

base=Path('output/original-adventurer-20261130').resolve()
seed='ckpt_152'
source=base/'production-02/checkpoints/152_face_candidate_140.blend'
study_file=base/'face-native-c152-scar-even-clearance-study.json'
study=json.loads(study_file.read_text())[seed]
source_sha=sha256(source.read_bytes()).hexdigest()
assert study['sha256']==source_sha
native=study['form']
assert native['status']=='PASS' and native['body_scar_collision_triangles_before_and_after']==[0,0]
assert not native['result_surface_contact_clearance']['interior_sample_points_below_skin'] and len(native['verified_offsets_world_um'])==192
assert not native['inverted_triangles'] and min(native['result_surface_contact_clearance']['min_mm'],native['result_surface_contact_clearance']['max_mm'])>.075
parent=base/'production-review-continuation-99.json'
prior=json.loads(parent.read_text())
assert prior['latest_reviewed_face']['checkpoint_id']==seed
assert prior['production_scope_mismatch']['requested_but_missing']==['SM_Brow_HealedCut_R']
mesh='SM_Brow_HealedCut_R'
key='Tarin_SeatedHealedBrowScar'
controls=base/'face-native-c152-reregister-original-scar-controls.json'
with controls.open('x') as f:
    json.dump({'checkpoint':seed,'source_sha256':source_sha,'edits_by_mesh':{mesh:{key:native['verified_offsets_world_um']}}},f,separators=(',',':'))
    f.write('\n')
selection=base/'face-native-c152-reregister-original-scar-selection.json'
with selection.open('x') as f:
    artifacts=[study_file,controls,parent,base/'diagnostics/c150-seat-scar/comparison/independent-scar-comparison.json']
    json.dump({'source_checkpoint':seed,'source_sha256':source_sha,'body_controls':0,'scar_controls':192,
       'changed_scope':[mesh],'artifact_sha256':{p.relative_to(base).as_posix():sha256(p.read_bytes()).hexdigest() for p in artifacts},
       'matched_diagnostic_images':{Path(v['path']).relative_to(base).as_posix():sha256(Path(v['path']).read_bytes()).hexdigest() for v in native['rendered']},
       'new_clearance_mm':native['result_surface_contact_clearance']},f,indent=2)
    f.write('\n')
order=base/'face-native-apply-the-verified-right-brow-scar.md'
sha=sha256(controls.read_bytes()).hexdigest()
with order.open('x') as f:
    f.write(f"""# Apply the verified healed scar through Tarin’s right brow

Start with saved `{seed}` and SHA-256 `{source_sha}`. This repair has precisely one object. Apply the verified edit to `{mesh}`. Keep the nose, head, amber globes and both brow materials in their saved state. Use the native OpenCode character-artist, sculpting and retopology skills and Blender MCP.

Read the file `{controls.name}` in `Path(bpy.data.filepath).resolve().parents[2]` and verify SHA-256 `{sha}`. Read exactly `doc['edits_by_mesh']['{mesh}']['{key}']`, which maps the existing 192 scar vertex indices to signed world XYZ micrometre offsets. Add the editable relative key `{key}` to `{mesh}`, use the current Basis, apply the offsets through the inverse world 3×3 after converting to metres and set the key value to 1. Preserve the scar's existing keys, UVs, material, faces and transform.

Before returning, verify directly in Blender that `scene.objects['{mesh}'].data.shape_keys.key_blocks['{key}']` exists with value 1 and that all 192 evaluated world-space control displacements match the input. The separate Blender verification found no skin crossings and no new inverted scar triangles. Capture nine fixed views for the three independent GPT-6.2 Sol reviewers.
""")
print(mesh,192)
