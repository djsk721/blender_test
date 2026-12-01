import json
from hashlib import sha256
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import compose_sheet

root=Path.cwd()
base=root/'output/original-adventurer-20261130'
production=base/'production-02'
retained={'A':{'candidate':158,'checkpoint':'ckpt_170','scene':'170_face_candidate_158.blend'},
          'B':{'candidate':122,'checkpoint':'ckpt_134','scene':'134_face_candidate_122.blend'}}
for row in retained.values():
    scene=production/'checkpoints'/row['scene']
    row['sha256']=sha256(scene.read_bytes()).hexdigest()
    assert row['sha256'] in {'242ea836e7d391b83aa230d63b4bc84102dfc20106a25aad501fc64c6b140037',
                             'c2f1642176f7ba22bce5083ee6e56348b8a5f30d9ab2ccf9d18da1ed97779398'}

views=('face_face_front','face_face_side','face_face_three_quarter','face_material_face_front',
       'face_material_face_three_quarter','face_three_quarter','face_rear')
comparison=base/'diagnostics/c134-c170-registered-working-sources-comparison'
files=[]
images={}
for name in views:
    panels=[(key,production/f"candidates/face/{row['candidate']}/renders/{name}.png") for key,row in retained.items()]
    sheet=compose_sheet(panels,comparison/f'{name}.png',tile=700,cols=2)
    assert sheet is not None
    files.append(sheet)
    images[name]={key:{'path':str(p.relative_to(base)),'sha256':sha256(p.read_bytes()).hexdigest()} for key,p in panels}

files.extend([root/'references/zelda/zelda_face_hair.png'])
prompt=('These are matched Blender renders of two saved versions of the same original stylized young adult fantasy adventurer. '
        'The last image is a quality benchmark only. Blindly identify the stronger source for continued face modeling and the strongest region '
        'of each source. In the face planes independently judge the upper and lower eyes and globe seating, brow volume and scar, cheeks and jaw, '
        'nose construction, and lips from front, profile and three quarter. Identify which differences are truly visible and repeatable. '
        'State which complete connected region should be carried forward and which specific shape needs a new construction. '
        'The whole character views help identify invariant silhouette. Avoid scoring unchanged hair or outfit when choosing a face. '
        'Do not infer geometry integrity from color or shading. Return JSON with preferred_face_baseline, regional_preferences, '
        'visibly_meaningful_difference, evidence_by_view, region_to_preserve, most_important_new_construction, and confidence.')
model='openai/gpt-6.2-sol'
answer=invoke_opencode_gpt(model,prompt,files=files,timeout_sec=330,title='Tarin Vey blind saved face foundation comparison')
failure=response_failure(answer,model)
with (comparison/'independent-comparison.json').open('x') as f:
    json.dump({'diagnostic_only':True,'failure':failure,'panels':retained,'image_evidence':images,'prompt':prompt,'results':answer,
               'submitted_images':{p.name:sha256(p.read_bytes()).hexdigest() for p in files}},f,indent=2)
    f.write('\n')
if failure:
    raise RuntimeError(failure)
print(answer['session_id'])
