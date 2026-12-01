import json
from hashlib import sha256
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt

root=Path.cwd()
base=root/'output/original-adventurer-20261130'
probe=base/'face-native-c134-c170-registered-surface-mapped-study.json'
comparison=base/'diagnostics/c171-full-head-foundation-comparison'
report=json.loads((comparison/'independent-comparison.json').read_text())
assert json.loads(report['results']['text'])['preferred_candidate']=='B'
assert report['panels']['B'][0]=='ckpt_134'
out=base/'diagnostics/c171-foundation-reintegration-author'
out.mkdir(exist_ok=True)
source=json.loads((base/'production-review-continuation-118.json').read_text())['latest_reviewed_face']
assert source['checkpoint_id']=='ckpt_171'
views=('face_face_front','face_face_side','face_face_three_quarter','face_material_face_front','face_material_face_three_quarter')
images=[comparison/(label+'.png') for label in views]+[root/'references/zelda/zelda_face_hair.png']
prompt=(
    'First load the native character-artist, sculpting and retopology skills. Author the actual Blender sculpt of the original Tarin Vey. '
    'B is the independently preferred full-head foundation C134. C171 (panel C) already carries exactly C134’s same eyelid rails and globe positions, '
    'but it still has C170’s strongly projected nasal bridge and flatter cheek and side-jaw flow, with better ears and a measured mouth seal. '
    'Carry B’s actual recorded brow, root, nose, zygoma, cheek-to-muzzle and side-jaw relationships back onto C171 as one coherent registered field. '
    'Do not draw eyelid rim outlines or copy the quality reference at the end. Preserve the current skull silhouette, ears, brows and scar attachment, pose, '
    'working mouth closure, gaze and all eye object transforms. Preserve all eye contact rows. Keep the central base of the broad nose, cheek appearance, '
    'closed lip shape and broad chin recognizable. Target depth separation across the fixed full-head views rather than small rim changes. '
    'Examples from the reopened Blender rays, at X=0 and Z=1656 C134 Y≈-73.8 mm versus C171 ≈-83.6 mm; at X=0 and 1642 C134 -85.1 versus -89.6; '
    'at X=40 and Z=1626 donor -62.3 versus -58.9; at X=40 and 1582 donor -49.3 versus -43.6. The broader observed crease and cheek-to-jaw continuity '
    'favor the same donor. Preserve the body p values at all protected vertices and retain the midlife original character design, young adult, not a new likeness. '
    'The source is the exact editable 13,102 vertex C171 surface. registered[int] is the signed world metre Vector offset to the corresponding actual C134 surface, '
    'keyed by the C171 native ID, verified from the earlier retopology map. Not all old C171 points have donor coordinates. orbital_rows maps side to 64 lists of 13 stable IDs. '
    'locked includes the current exact orbit rows 4–12, fixed contact vertices maintaining the oral seam, and exterior brow scar supports. source_skin[int] is a record with '
    'front_gap_mm and front_normal for native exterior samples. Use recorded donor deltas while respecting locked. Handle sparse mapped points through a metric, '
    'connected smooth membrane or bounded interpolation only where specifically needed. Preserve original local volume flow rather than zero at isolated front-gap sampling holes. '
    'Limit to a smoothly feathered anterior region with |X|<64 mm, 1.542<Z<1.682 m, excluding ears, scalp, forearm, neck, and lower lip contact. '
    'Use two strengths 1.0 and .68 of the same coherent solution. Move at most 12 mm and fade smoothly, keeping the real eyelid and posterior wall fixed. '
    'Return strict JSON with operation_code, anatomy_targets, what_to_preserve and visual_disproof. Code must define plan_foundation(points, adjacency, registered, '
    'source_skin, orbital_rows, locked, scale), return (edits, labels), and be clear standalone Python of about 120 lines or fewer. '
    'edits keys are actual native ints, values WORLD METRE OFFSET vectors, not new absolute positions. labels maps each edited int to its anatomical region. '
    'No Blender mutations inside the planning function, no file or network access, no camera/material/lighting changes. Actual Blender MCP will apply the exported vectors '
    'and verify stable optics, skin topology and closed lips. A visual preference for a whole face must hold across head-scale clay and material histograms plus close-ups.'
)
model='openai/gpt-6.2-sol'
skills=('character-artist','sculpting','retopology')
reply=invoke_opencode_gpt(model,prompt,files=images,skill_root=root/'.opencode/skills',skill_ids=skills,
                          producer_variant='high',timeout_sec=360,title='Tarin Vey registered brow root zygoma and jaw restoration')
failure=response_failure(reply,model)
hash_file=lambda p:sha256(p.read_bytes()).hexdigest()
with (out/'native-author-response.json').open('x') as f:
    json.dump({'checkpoint':'ckpt_171','source_sha256':source['sha256'],'registered_donor':'ckpt_134',
               'registered_surface_sha256':hash_file(probe),'prior_comparison_session':report['results']['session_id'],
               'failure':failure,'prompt':prompt,'response':reply,
               'attachments':{str(p.relative_to(root)):hash_file(p) for p in images}},f,indent=2)
    f.write('\n')
if failure:
    raise RuntimeError(failure)
print(reply['session_id'])
