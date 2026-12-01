import json
from hashlib import sha256
from pathlib import Path
import sys

base=Path('output/original-adventurer-20261130').resolve()
source=base/'production-02/checkpoints/147_face_candidate_135.blend'
study=base/'face-native-c147-stable-lid-roll-study.json'
seed='ckpt_147'
s=json.loads(study.read_text())[seed]

def digest(path):
    return sha256(path.read_bytes()).hexdigest()

assert digest(source)==s['sha256']
assert s['form']['original_eye_transform_mesh_and_gaze_preserved']
r=next(v for v in s['form']['variants'] if v['label']==sys.argv[1])
assert not r['new_nonadjacent_triangle_overlaps']
assert not any(v['new_deep_mouth_openings'] for v in r['exact_mouth_lattice'].values())
assert not r['edit_quality']['new_collapsed'] and not r['edit_quality']['new_inverted']
assert len(r['fixed_renders'])==6
comp=base/'diagnostics/c147-stable-lid-roll-matched-comparison/comparative-lid-roll-receipt.json'
comparison=json.loads(comp.read_text())
picked=json.loads(comparison['provider']['text'])['preferred_candidate']
assert comparison['failure'] is None and comparison['variants'][picked]==r['label']
r_paths={str(Path(im['path']).relative_to(base)) for im in r['fixed_renders']}
for rows in comparison['source_renders'].values():
    pick=next(q for q in rows if q['panel']==picked)
    assert pick['path'] in r_paths and digest(base/pick['path'])==pick['sha256']
controls=base/'face-native-c147-stable-lid-roll-controls.json'
key='Tarin_ContinuousOrbitalRollAndMidface'
with controls.open('x') as f:
    json.dump({'source_checkpoint':seed,'source_sha256':s['sha256'],'SM_BaseBody':{key:r['offsets_world_um']}},f,separators=(',',':'))
    f.write('\n')
select=base/'face-native-c147-stable-lid-roll-selection.json'
with select.open('x') as f:
    inputs=(study,controls,base/'face-native-c147-defined-eye-and-midface-study.json',
            base/'face-native-c147-orbital-section-census.json',base/'face-native-c146-sculpted-lip-arch-study.json',
            base/'face-native-c147-stable-lid-roll-matched-baseline-study.json',
            base/'diagnostics/c147-stable-lid-roll-matched-comparison/comparative-lid-roll-receipt.json')
    json.dump({'source_checkpoint':seed,'source_sha256':s['sha256'],'body_controls':r['body_controls'],'selected_variant':r['label'],
              'artifact_sha256':{str(a.relative_to(base)):digest(a) for a in inputs},
              'matched_diagnostic_images':{str(Path(a['path']).relative_to(base)):digest(Path(a['path'])) for a in r['fixed_renders']},
              'eye_visibility_ratios':r['eye_visibility_ratios'],'mouth_validation':r['exact_mouth_lattice'],
              'measured_eyelid_section_mm':r['section_mm'],'nasal_profile_depth_change_mm':r['central_nasal_root_delta_mm'],
              'edited_triangle_quality':r['edit_quality'],'local_triangle_guard':r['relaxation']},f,indent=2)
    f.write('\n')
doc=base/'face-native-rebuild-the-tarsal-roll-and-balance-the-midface.md'
with doc.open('x') as f:
    section=r['section_mm']['L']
    f.write(f"""# Rebuild Tarin’s tarsal roll and balance the midface

Use `{seed}` with SHA-256 `{s['sha256']}` and native OpenCode character-artist, sculpting, and retopology skills through Blender MCP. The independent diagnostic comparison selected `{r['label']}` from the fixed clay and material views. The new visible lid roll projects {section['upper_near_lid_forward_of_seam_mm']:.2f} mm anterior to the central upper tearline and {section['lower_near_lid_forward_of_seam_mm']:.2f} mm anterior to the central lower tearline on the left eye. All permanent offsets belong to the connected body surface. The wet margin, inner tunnel and held attachment rails keep their exact shape. Leave both eyes and the other 40 meshes untouched.

Read `{controls.name}` under `Path(bpy.data.filepath).resolve().parents[2]` and verify SHA-256 `{digest(controls)}`. The only new editable body key is `{key}`. The mapping `doc['SM_BaseBody'][{key!r}]` contains {r['body_controls']} native vertex IDs mapped to signed world XYZ micrometre vectors. Copy the current Basis exactly, convert offsets through the inverse world 3×3 after converting to metres, and set the key to 1. Preserve raw mesh, normals, UVs, modifier stack, shape controls, materials, camera, and lighting. Preserve the approved body silhouette and the physical closure of the mouth.

The attached Blender measurements verify the first local shape edit had overturned triangles and the corrected shape has zero new intersections, collapsed triangles or overturned triangles. Open all nine fixed production renders for three independent GPT-6.2 Sol reviews.
""")
print(r['body_controls'])
