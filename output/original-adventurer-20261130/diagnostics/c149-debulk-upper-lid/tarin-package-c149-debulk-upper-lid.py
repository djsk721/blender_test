import json
from hashlib import sha256
from pathlib import Path

base=Path('output/original-adventurer-20261130').resolve()
seed='ckpt_149'
source=base/'production-02/checkpoints/149_face_candidate_137.blend'
study=base/'face-native-c149-debulk-upper-lid-study.json'
comparison=base/'diagnostics/c149-debulk-upper-lid-comparison/independent-upper-lid-comparison.json'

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
if variant=='baseline':
    raise RuntimeError(f'The diagnostic reviewer preferred retaining {variant}. No new production transfer was created.')
r=next(v for v in s['form']['variants'] if v['label']==variant)
assert not r['new_nonadjacent_triangle_overlaps']
assert not any(v['new_deep_mouth_openings'] for v in r['exact_mouth_lattice'].values())
assert not r['edit_quality']['new_collapsed'] and not r['edit_quality']['new_inverted']
assert len(r['fixed_renders'])==6
images={str(Path(im['path']).relative_to(base)):digest(Path(im['path'])) for im in r['fixed_renders']+r['detail_renders']}
for grid in external['source_renders'].values():
    row=next(q for q in grid if q['panel']==preferred)
    assert row['path'] in images and images[row['path']]==row['sha256']
controls=base/'face-native-c149-debulk-upper-lid-controls.json'
name='Tarin_TaperedUpperSkinShoulder'
with controls.open('x') as f:
    json.dump({'source_checkpoint':seed,'source_sha256':s['sha256'],'SM_BaseBody':{name:r['offsets_world_um']}},f,separators=(',',':'))
    f.write('\n')
select=base/'face-native-c149-debulk-upper-lid-selection.json'
with select.open('x') as f:
    inputs=(study,controls,comparison,base/'face-native-c149-orbital-closeup-study.json',
        base/'face-native-c149-facial-crease-attribution-study.json',
        base/'diagnostics/c149-orbital-closeup/independent-enlarged-orbital-diagnosis.json')
    json.dump({'source_checkpoint':seed,'source_sha256':s['sha256'],'body_controls':r['body_controls'],
              'selected_variant':r['label'],'artifact_sha256':{str(p.relative_to(base)):digest(p) for p in inputs},
              'matched_diagnostic_images':images,'eye_visibility_ratios':r['eye_visibility_ratios'],
              'mouth_validation':r['exact_mouth_lattice'],
              'planned_upper_and_lower_skin_relief_mm':r['designed_section_before_local_triangle_relaxation_mm'],
              'edited_triangle_quality':r['edit_quality']},f,indent=2)
    f.write('\n')
doc=base/'face-native-soften-the-upper-lid-shelf.md'
with doc.open('x') as f:
    far=r['eye_visibility_ratios']['L/face_far_three_quarter']*100
    f.write(f"""# Soften the skin-side shelf above Tarin’s upper lid

Use `{seed}` with SHA-256 `{s['sha256']}` and native OpenCode character-artist, sculpting, and retopology skills through Blender MCP. The independent matched-view diagnosis preferred `{variant}` for softening the upper shelf. Hold the wet margin, globe pose and aperture shape fixed. Reduce only the native upper skin-side relief and the small companion lower shoulder adjustment measured in the study. Target a lighter upper contour. The far three-quarter ray count is {far:.1f}% of that of the source. Preserve the nose, mouth, ears, scar, wardrobe and all 42 other meshes.

Read `{controls.name}` from `Path(bpy.data.filepath).resolve().parents[2]` and validate SHA-256 `{digest(controls)}`. Add one editable relative body shape key `{name}`. The mapping `doc['SM_BaseBody'][{name!r}]` contains {r['body_controls']} native vertex IDs mapped to signed world XYZ micrometre vectors. Duplicate the current Basis exactly, apply the checked world offsets through the inverse world 3×3 after converting to metres, and set the key value to 1. Preserve mesh topology, material nodes, normals, transforms, UVs, skin groups, previous keys, lighting and the saved cameras.

The Blender study found zero new mouth openings in six angles, zero newly inverted or degenerate triangles and zero new non-adjacent triangle intersections. Apply the verified matched controls and capture the nine fixed production renders for three independent GPT-6.2 Sol reviewers.
""")
print(variant,r['body_controls'])
