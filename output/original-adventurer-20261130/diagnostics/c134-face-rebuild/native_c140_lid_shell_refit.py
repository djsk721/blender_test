from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json


root=Path.cwd()
folder=Path(__file__).resolve().parent
base=folder.parent.parent
inputs=(
    folder/'saved-c140-dorsal-lower-planes-validation.json',
    folder/'native-c140-lid-shell-response.json',
    folder/'native-c140-lid-shell-validation.json',
    folder/'native-c140-lid-shell-blind-review/independent-review.json',
)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


saved, initial_author, initial, reviewed=[json.loads(p.read_text()) for p in inputs]
source=saved['saved_foundation']
assert digest(folder/source['file'])==source['sha256']==initial['source_sha256']==initial_author['source_sha256']
assert initial['author_receipt_sha256']==digest(inputs[1]) and reviewed['validation_sha256']==digest(inputs[2])
decision=_extract_json(reviewed['response']['text'])
assert reviewed['panels'][decision['preferred_candidate']]=='source'
assert reviewed['response']['session_id']!=initial_author['response']['session_id']
rows=initial['study']['variants']
assert len(rows)==3 and all(v['technical_pass'] for v in rows)
wanted={('face_front','lookdev'),('face_three_quarter','lookdev'),('eyes_three_quarter','clay'),
        ('eye_corners','clay'),('orbital_profile','clay')}
source_renders=[r for r in rows[0]['renders'] if (r['view'],r['mode']) in wanted]
challenger=next(r for r in rows[1]['renders'] if (r['view'],r['mode'])==('eye_corners','clay'))
images=[Path(r['path']) for r in source_renders+[challenger]]
assert len(images)==6 and all(digest(p)==r['sha256'] for p,r in zip(images,source_renders+[challenger],strict=True))
images.append(root/'references/zelda/zelda_face_hair.png')
measurements={v['label']:{'aperture':v['aperture'],'visibility':v['visibility']} for v in rows}
author_plan=_extract_json(initial_author['response']['text'])['operation_code']
prompt=(
    'Load the requested native Blender skills. Refit the newly tested connected eyelid shell on original adult Tarin Vey. '
    'First five actual Blender renders show the source, sixth is the moderate eye-corner crop, and final image is '
    'a quality benchmark. Compare measured source 9.59 mm central height and about 25.74 mm width. The tested '
    'sculpts reached 8.34 and 7.85 mm height. Both held exact globe contact and technically passed. Independent blind '
    'review preferred the taller source at portrait scale. The reductions looked mildly squinty, and the lower '
    'rims faded into the cheek more than source. The source still has a rolled-looking shelf in profile, soft '
    'inner corner and weak crease hierarchy. Preserve alertness, eye opening and readable lower contour. '
    'Use the SAME new closed connected loops. Decouple aperture size from the construction of a firm lower return '
    'and a distinct restrained upper crease. Achieve minimum central height about 9.20 mm for both strengths and '
    'keep at least 98 percent of source width, preferably around 9.4–9.6 mm height and 25.5 mm width. Keep globe '
    'objects fixed, maintain XZ positions of the aperture center, and change wet R7–9 only if a tiny (.1–.25 mm) '
    'canthal or offset adjustment is needed. Resolve the upper moving lip as a slim rounded edge with a short shallow '
    'transition at the shoulder row, particularly toward the temple. Build the LOWER roll with a readable front width '
    'of approximately 1.3–1.8 mm while retaining the measured physical projection in R6 and transitioning it quickly '
    'to the under-eye plane. Target edge_control about 0.35–0.60 mm out from R7 in a central arc and R6 '
    'around 1.15–1.50 mm out, with positive clearance and a short convex turn. Match both canthi into the globe, '
    'make the nasal corner a short defined change of curvature, and taper the temporal join without a sharply pinched '
    'notch. Place no separate shapes or materials. Continue around both corners into the existing skin. '
    'Give a meaningful distinction in dry shape with 0.8–2.4 mm movement, while keeping brow, rest of face, '
    'underlying eye contact and eye opening. Keep topology and all planner inputs/limits of the original operation. '
    'Source rows can have None in unmodified R0: only fixed anchor slots are ever missing. Reuse original safeguards '
    'but avoid flattening the lower thickness to preserve the opening. Return strict JSON with rationale and '
    'operation_code implementing the same fully runnable plan_tarin_lid_shell(points, orbits, loops, fit_contact, '
    'signed_globe, strength) operation. Strength .72 or 1. The harness will verify dry clearance, continuity, '
    'full-view neutral gaze and actual camera-matched rendering. Measured results and former code follow.\n'
    +json.dumps(measurements,separators=(',',':'))+'\n'+author_plan
)
model='openai/gpt-6.2-sol'
response=invoke_opencode_gpt(
    model,prompt,files=images,skill_root=root/'.opencode/skills',
    skill_ids=('character-artist','stylized-style','sculpting','retopology'),
    producer_variant='medium',timeout_sec=450,title='Tarin Vey retain the alert opening and sculpt a distinct lower return',
)
failure=response_failure(response,model)
recipe=_extract_json(response['text'])
with (folder/'native-c140-lid-shell-refit-response.json').open('x') as stream:
    json.dump({'source_file':source['file'],'source_sha256':source['sha256'],
               'inputs':{str(p.relative_to(base)):digest(p) for p in inputs},
               'images':{str(p.relative_to(root)):digest(p) for p in images},
               'prompt':prompt,'response':response,'failure':failure},stream,indent=2)
    stream.write('\n')
if failure or not recipe or not isinstance(recipe.get('operation_code'),str):
    raise RuntimeError(failure or 'Native producer did not return the refitted eyelid shell')
print(response['session_id'])
