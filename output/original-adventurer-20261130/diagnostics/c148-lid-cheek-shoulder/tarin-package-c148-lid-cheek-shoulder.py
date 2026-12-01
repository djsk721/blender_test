import json
from hashlib import sha256
from pathlib import Path

base=Path('output/original-adventurer-20261130').resolve()
seed='ckpt_148'
source=base/'production-02/checkpoints/148_face_candidate_136.blend'
study=base/'face-native-c148-lid-cheek-shoulder-study.json'
comparison=base/'diagnostics/c148-lid-cheek-shoulder-comparison/comparative-lid-cheek-shoulder-receipt.json'

def read(path):
    return json.loads(path.read_text())

def digest(path):
    return sha256(path.read_bytes()).hexdigest()

s=read(study)[seed]
assert digest(source)==s['sha256']
assert s['form']['original_eye_transform_mesh_and_gaze_preserved']
external=read(comparison)
assert external['failure'] is None
preferred=json.loads(external['provider']['text'])['preferred_candidate']
variant=external['variants'][preferred]
if variant in ('ckpt_134',seed):
    raise RuntimeError(f'The diagnostic reviewer preferred retaining {variant}. No new production transfer was created.')
r=next(v for v in s['form']['variants'] if v['label']==variant)
assert not r['new_nonadjacent_triangle_overlaps']
assert not any(v['new_deep_mouth_openings'] for v in r['exact_mouth_lattice'].values())
assert not r['edit_quality']['new_collapsed'] and not r['edit_quality']['new_inverted']
assert len(r['fixed_renders'])==6
images={str(Path(im['path']).relative_to(base)):digest(Path(im['path'])) for im in r['fixed_renders']}
for grid in external['source_renders'].values():
    row=next(q for q in grid if q['panel']==preferred)
    assert row['path'] in images and images[row['path']]==row['sha256']
controls=base/'face-native-c148-lid-cheek-shoulder-controls.json'
name='Tarin_FairedLowerLidAndCheekShoulder'
with controls.open('x') as f:
    json.dump({'source_checkpoint':seed,'source_sha256':s['sha256'],'SM_BaseBody':{name:r['offsets_world_um']}},f,separators=(',',':'))
    f.write('\n')
select=base/'face-native-c148-lid-cheek-shoulder-selection.json'
with select.open('x') as f:
    inputs=(study,controls,comparison,base/'face-native-c148-profile-and-corners-study.json',
        base/'face-native-c148-neutral-face-baselines-study.json',base/'face-native-c148-sagittal-profiles.json',
        base/'face-native-c147-ear-anatomy-study.json')
    json.dump({'source_checkpoint':seed,'source_sha256':s['sha256'],'body_controls':r['body_controls'],
              'selected_variant':r['label'],'artifact_sha256':{str(p.relative_to(base)):digest(p) for p in inputs},
              'matched_diagnostic_images':images,'eye_visibility_ratios':r['eye_visibility_ratios'],
              'mouth_validation':r['exact_mouth_lattice'],
              'planned_lower_lid_section_mm':r['designed_section_before_local_triangle_relaxation_mm'],
              'edited_triangle_quality':r['edit_quality']},f,indent=2)
    f.write('\n')
doc=base/'face-native-fair-the-lower-lid-into-the-cheek.md'
with doc.open('x') as f:
    front=r['eye_visibility_ratios']['L/face_front']*100
    far=r['eye_visibility_ratios']['L/face_far_three_quarter']*100
    quarter=r['eye_visibility_ratios']['L/face_three_quarter']*100
    f.write(f"""# Fair Tarin’s lower eyelid into the cheek

Use `{seed}` with SHA-256 `{s['sha256']}` and native OpenCode character-artist, sculpting, and retopology skills through Blender MCP. Use the independent matched-view selection `{variant}`. This sculpts the existing connected skin rails into the lower malar plane and relieves the raised dry roll at the corners. The tearline, globe contact, nose, mouth, jaw, ears, eyebrow scar, and other 42 meshes remain in place. The measured visible globe area is {front:.1f}% from the front, {far:.1f}% for the far three-quarter eye, and {quarter:.1f}% for the near three-quarter eye, relative to the exact seed aperture.

Read `{controls.name}` from `Path(bpy.data.filepath).resolve().parents[2]` and verify SHA-256 `{digest(controls)}`. Add the single editable relative body key `{name}`. Read `doc['SM_BaseBody'][{name!r}]` as {r['body_controls']} native vertex IDs mapped to signed world XYZ micrometres. Copy the existing Basis, apply only those coordinates through the inverse world 3×3 after converting to metres, and set the key value to 1. Preserve connected topology, transforms, UVs, weights, original controls, cameras and lighting.

The native Blender study found zero new mouth openings in six angles, zero newly inverted or degenerate triangles, and zero new non-adjacent triangle intersections. Apply the exact matched controls and produce nine fixed renders for three independent GPT-6.2 Sol reviews.
""")
print(variant,r['body_controls'])
