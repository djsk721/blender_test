import json
from hashlib import sha256
from pathlib import Path
import sys

base=Path('output/original-adventurer-20261130').resolve()
source=base/'production-02/checkpoints/146_face_candidate_134.blend'
study=base/'face-native-c146-seated-orbit-visual-comparison-study.json'
seed='ckpt_146'
s=json.loads(study.read_text())[seed]
def digest(path):
    return sha256(path.read_bytes()).hexdigest()

assert digest(source)==s['sha256']
assert s['form']['original_eye_mesh_and_gaze_preserved']
r=next(v for v in s['form']['variants'] if v['label']==sys.argv[1])
assert not r['new_nonadjacent_triangle_overlaps']
assert not any(v['new_deep_mouth_openings'] for v in r['exact_mouth_lattice'].values())
assert not r['edit_quality']['new_collapsed'] and not r['edit_quality']['new_inverted']
assert len(r['fixed_renders'])==6
controls=base/'face-native-c146-seated-orbits-and-bridge-controls.json'
key='Tarin_SeatedOrbitsAndShallowNasalRoot'
with controls.open('x') as f:
    json.dump({'source_checkpoint':seed,'source_sha256':s['sha256'],
               'SM_BaseBody':{key:r['offsets_world_um']},
               'eye_world_matrices':r['new_eye_world_matrices'],'optical_translation_y_mm':r['optical_local_translation_mm']},f,separators=(',',':'))
    f.write('\n')
select=base/'face-native-c146-seated-orbits-and-bridge-selection.json'
with select.open('x') as f:
    inputs=(study,controls,base/'face-native-c146-rounded-medial-eye-junction-study.json',
            base/'face-native-c146-seated-orbits-and-medial-return-study.json',
            base/'face-native-c146-actual-eye-contour-and-square-chin-validation.json')
    json.dump({'source_checkpoint':seed,'source_sha256':s['sha256'],'body_controls':r['body_controls'],'selected_variant':r['label'],
              'artifact_sha256':{str(a.relative_to(base)):digest(a) for a in inputs},
              'matched_diagnostic_images':{str(Path(a['path']).relative_to(base)):digest(Path(a['path'])) for a in r['fixed_renders']},
              'eye_visibility_ratios':r['eye_visibility_ratios'],'mouth_validation':r['exact_mouth_lattice'],
              'measured_eyelid_section_mm':r['section_mm'],
              'nasal_root_forward_changes_mm':r['central_nasal_root_delta_mm'],
              'edited_triangle_quality':r['edit_quality'],
              'optical_translation_y_mm':r['optical_local_translation_mm']},f,indent=2)
    f.write('\n')
doc=base/'face-native-seat-the-optics-and-shape-the-medial-return.md'
with doc.open('x') as f:
    f.write(f"""# Seat Tarin’s amber globes and shape their medial lid returns

Use `{seed}` with SHA-256 `{s['sha256']}` and native OpenCode character-artist, sculpting, and retopology skills through Blender MCP. Apply only to `SM_BaseBody`, `SM_Eye_Seated_L` and `SM_Eye_Seated_R`. The combined socket edit moves the original eye pair {r['optical_local_translation_mm']:.2f} mm along WORLD +Y, retaining equal spacing, original gaze, geometry and the warm amber iris. The fitted visible skin moves with it, the orbital shoulder transitions through graded depth, and the original lips, ears and sharper square chin stay physically fixed. The center bridge-root support shallows the deep break without changing the broad alar outline.

Read `{controls.name}` under `Path(bpy.data.filepath).resolve().parents[2]` and verify SHA-256 `{digest(controls)}`. The only new editable body key is `{key}`. `doc['SM_BaseBody'][{key!r}]` contains {r['body_controls']} native vertex IDs mapped to signed world XYZ micrometre vectors. Copy the current Basis exactly, convert through the inverse world 3×3 after converting to metres, and set the key to 1. Apply the exact full world matrices in `doc['eye_world_matrices']` to the two existing optics. Preserve raw eye meshes, normals, UVs, modifiers, shape keys, scale and materials. The body and all other surfaces retain existing skin weights, UVs, topology, materials, and shape values. Keep all other meshes, lighting and cameras exact.

The wet margin was held {r['section_mm']['L']['contact_clearance_mm']:.3f} mm anterior to its shifted globe in the Blender study. The frontal visible globe ray count remains {r['eye_visibility_ratios']['L/face_front']*100:.1f} percent of the starting eye. The far three-quarter eye reads partly occluded and retained about {min(r['eye_visibility_ratios'][eye+'/face_far_three_quarter'] for eye in ('L','R'))*100:.1f} percent of its starting measurable area. The solved shape preserved mouth closure and had zero new intersections, collapsed or inverted triangles. Apply the exact verified data and obtain the nine fixed production renders and three independent GPT-6.2 Sol reviews.
""")
print(r['body_controls'])
