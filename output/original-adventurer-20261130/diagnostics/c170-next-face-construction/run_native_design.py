from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt

root=Path.cwd()
base=root/'output/original-adventurer-20261130'
out=base/'diagnostics/c170-next-face-construction'
out.mkdir(exist_ok=True)
diagnostic=base/'diagnostics/c170-anatomical-face-assembly'
views=[diagnostic/f'saved_checkpoint_170_face_material_{view}.png' for view in ('face_front','face_three_quarter','face_side')]
views.extend(diagnostic/f'saved_checkpoint_170_face_detail_clay_{view}.png'
             for view in ('eyes_three_quarter','eyes_far_quarter','muzzle_profile'))
attachments=[*views,root/'references/zelda/zelda_face_hair.png']
recent=[]
for name in ('anatomical-face-assembly','nasal-transition-regularization','elliptic-lid-loop'):
    packet=json.loads((base/f'diagnostics/c170-{name}-comparison/independent-comparison.json').read_text())
    verdict=json.loads(packet['results']['text'])
    recent.append({'attempt':name,'remaining_defect':verdict['remaining_defect']})
brief=(base/'design-spec.md').read_text()
prompt=(
    'Act as the native Blender character-artist and sculpting producer for Tarin Vey. Load the three named native skills. '
    'This is a production design decision in a separate session from independent visual approval. The six matching source renders show '
    'the current original warm-umber, amber-eyed, young adult male bridge warden. Use the final Zelda image only as a clarity benchmark. '
    'The C170 head and body are one closed editable mesh, with 13,102 source vertices, 61 shape keys, continuous 13-rail orbital rows, '
    'and seated amber eye globes. In local world coordinates -Y forward, the wet aperture width is about 24.5 mm per eye, middle height '
    '10.6 mm, and inner X approximately ±19.7 mm. Iris gaze and the sealed lips (under 0.04 square mm anterior aperture) are stable. '
    'Recent matched alternatives moved hundreds of vertices, gave the corner up to 0.78 mm more width, preserved gaze and mouth seal, '
    'and even inserted one native 128-vertex rounded eyelid loop, yet none consistently improved full-head visual readability. '
    'Define ONE substantially different Blender-native forming strategy, based on how these specific renders read. '
    'Favor a single coordinated region with anatomy or topology that can carry an unmistakable three-dimensional shadow break without a raised strip. '
    'Do not prescribe a generally stronger lip volume, nose change, small lid taper or the same extra loop. Give approximate editable ring anchors '
    'and signed X Y Z changes in mm with two implementation intensities only if needed. Relate each change to the most important visible issue and '
    'give one render-based disproof condition. If the larger obstacle is different from the repeatedly adjusted medial corner, state it. '
    'The jaw, rounded ears, scar, nose identity and broad silhouette belong to Tarin. Use the established design. '
    'Return strict JSON with keys visible_priority, why_previous_paths_look_similar, operation, bounds_mm, pins, first_two_actual_blender_actions, '
    'native_validation, and visual_disproof.\n\n'+brief+'\nRecent blind findings:\n'+json.dumps(recent))
model='openai/gpt-6.2-sol'
skills=('character-artist','sculpting','retopology')
reply=invoke_opencode_gpt(model,prompt,files=attachments,skill_root=root/'.opencode/skills',skill_ids=skills,
                         producer_variant='high',timeout_sec=310,title='Tarin Vey coordinated facial modeling decision')
failure=response_failure(reply,model)
with (out/'native-production-direction.json').open('x') as f:
    json.dump({'purpose':'producer planning','checkpoint':'ckpt_170','prompt':prompt,'failure':failure,'response':reply,
               'attachments':{str(p.relative_to(root)):sha256(p.read_bytes()).hexdigest() for p in attachments}},f,indent=2)
    f.write('\n')
if failure:
    raise RuntimeError(failure)
print(reply['session_id'])
