from hashlib import sha256
import json
from pathlib import Path

base=Path('output/original-adventurer-20261130').resolve()
seed='ckpt_154'
checkpoint=base/'production-02/checkpoints/154_face_candidate_142.blend'
projection_path=base/'face-native-c154-portrait-controls-preview.json'
study_path=base/'face-native-c154-portrait-preview-study.json'
plans=json.loads(projection_path.read_text())
measure=json.loads(study_path.read_text())[seed]
source_sha=sha256(checkpoint.read_bytes()).hexdigest()
assert source_sha==plans['source_sha256']==measure['sha256']
r=measure['form']['variants'][0]
assert plans['body_offsets_world_um']==r['offsets_world_um']
assert r['max_native_body_transfer_error_m']<7e-7 and not r['new_nonadjacent_triangle_overlaps']
assert not r['edit_quality']['new_collapsed'] and not r['edit_quality']['new_inverted']
assert not any(v['new_deep_mouth_openings'] for v in r['exact_mouth_lattice'].values())
assert len(r['fixed_renders'])==6 and len(r['detail_renders'])==8
mesh='SM_BaseBody'
key='Tarin_RefinedCheekAndOrbitalFoundation'
eye=plans['eye_world_matrices']
scope=sorted([mesh,*eye])
confirm=base/'diagnostics/c154-seated-optic-depth-comparison/source-identified-comparison.json'
if eye:
    record=json.loads(confirm.read_text())
    reply=json.loads(record['provider']['text'])
    assert record['failure'] is None and record['source_panel']=='B' and record['candidate_panel']=='C'
    assert reply['preferred_candidate']=='C' and reply['far_iris_still_readable']
for obj,matrix in eye.items():
    observed=r['optical_world_matrices'][obj[-1]]
    assert max(abs(a-b) for x,y in zip(matrix,observed) for a,b in zip(x,y))<1e-7
controls=base/'face-native-c154-portrait-production-controls.json'
with controls.open('x') as f:
    json.dump({'source_checkpoint':seed,'source_sha256':source_sha,mesh:{key:r['offsets_world_um']},
        'eye_world_matrices':eye,'optical_translation_y_mm':plans['optical_depth_mm']},f,separators=(',',':'))
    f.write('\n')
hashes=plans['artifact_sha256'].copy()
extra=(confirm,) if eye else ()
for a in (projection_path,study_path,controls,base/'face-native-c154-orbital-closeup-study.json',*extra):
    hashes[a.relative_to(base).as_posix()]=sha256(a.read_bytes()).hexdigest()
for n,v in hashes.items():assert sha256((base/n).read_bytes()).hexdigest()==v
out=base/'face-native-c154-portrait-production-selection.json'
with out.open('x') as f:
    json.dump({'source_checkpoint':seed,'source_sha256':source_sha,'native_scope':scope,
      'body_controls':r['body_controls'],'optical_depth_mm':plans['optical_depth_mm'],'selected_variants':plans['choices'],
      'artifact_sha256':hashes,'matched_diagnostic_images':{Path(item['path']).relative_to(base).as_posix():sha256(Path(item['path']).read_bytes()).hexdigest()
                              for item in r['fixed_renders']+r['detail_renders']},
      'diagnostic_sessions':plans['diagnostic_sessions'],'mouth_validation':r['exact_mouth_lattice'],
      'measured_eye_visibility_ratios':r['eye_visibility_ratios']},f,indent=2)
    f.write('\n')
plan=base/'face-native-build-the-verified-cheek-and-orbital-forms.md'
eye_order=('Both eye meshes remain fixed.' if not eye else
           f"Also apply the two full world matrices from `doc['eye_world_matrices']` to the two listed optics. The actual change is {plans['optical_depth_mm']:.2f} mm along +Y with the original rotation, scale, X position, Z position, iris and UVs. Verify both exact matrices before returning.")
scoped=', '.join(scope)
with plan.open('x') as f:
    f.write(f"""# Apply the verified facial geometry

Open `{seed}` with SHA-256 `{source_sha}` in native OpenCode with the character-artist, sculpting and retopology skills and Blender MCP. The approved scope for this iteration is `{scoped}`. Use the Blender-tested geometry selected by the independent matched-view diagnostics.

Verify SHA-256 `{hashes[controls.name]}` for `{controls.name}` found in `Path(bpy.data.filepath).resolve().parents[2]`. In `doc['SM_BaseBody'][{key!r}]`, read the {r['body_controls']} native vertex identifiers with their exact signed world XYZ micrometre offsets. Add one editable relative key named `{key}`, adjust the existing Basis coordinates through the inverse world 3×3 after converting to metres and set the key value to 1. Verify that the modified mesh, key and displacements match the selected record.

{eye_order}

Preserve topology, UVs, materials, all other meshes, prior keys and transforms, the original mouth seal, skin weights and fixed scene presentation. Capture nine Blender render views for three independent GPT-6.2 Sol reviews.
""")
print(scope,r['body_controls'],plans['optical_depth_mm'])
