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
    folder/'native-c140-medial-canthus-response.json',
    folder/'native-c140-medial-canthus-validation.json',
    folder/'native-c140-medial-canthus-blind-review/independent-review.json',
)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


saved, original, geometry, reviewed=[json.loads(p.read_text()) for p in inputs]
source=saved['saved_foundation']
assert digest(folder/source['file'])==source['sha256']==geometry['source_sha256']==original['source_sha256']
assert geometry['author_receipt_sha256']==digest(inputs[1]) and reviewed['validation_sha256']==digest(inputs[2])
decision=_extract_json(reviewed['response']['text'])
assert decision['visual_tie'] is True
original_code=_extract_json(original['response']['text'])['operation_code']
targets={('eye_corners','clay'),('eyes_three_quarter','lookdev'),('orbital_profile','clay')}
fit=next(v for v in geometry['study']['variants'] if v['label']=='full')
views=[r for r in fit['renders'] if (r['view'],r['mode']) in targets]
images=[Path(r['path']) for r in views]
assert len(images)==3 and all(digest(p)==r['sha256'] for p,r in zip(images,views,strict=True))
prompt=(
    'Load the named native Blender skills. Correct the pinch at the inner corners on the connected Tarin Vey eyelid '
    'sculpt. The attached Blender renders show the actual full fit. It increased medial reach by 0.60 and 0.76 mm, '
    'held center height within 0.006 mm and kept exactly the same side and far iris samples. The blind reviewer saw '
    'a better lower return at crop scale and a small pinched crease where the lids converge, particularly the '
    'viewer-right side. Their full portraits tied. Retain the improvement along the lower rim while rounding this '
    'junction. The current pull uses abs(s) and a nonzero first derivative at the tip, creating a cusp. Replace the '
    'corner pull with a C1 or smoother compact lobe whose derivative is zero at the apex, and reduce or broaden the '
    'lower shoulder relief only very close to the junction. Keep a recognizable gentle taper, central opening, '
    'original aim, eye objects, and current contact verifier. Do not create a bulb, shrink the whole opening, or '
    'smooth away the lower return farther along the rim. Preserve the existing function and validate both strengths. '
    'Return only strict JSON with rationale and replacements. replacements is a list of 1–6 objects, each with old '
    'and new fields containing the exact stripped, single source line to replace. Each old line must occur exactly '
    'once. No newline insertion, file access, code outside the function, or changes to the validators. '
    'The existing script follows.\n'+original_code
)
model='openai/gpt-6.2-sol'
response=invoke_opencode_gpt(
    model,prompt,files=images,skill_root=root/'.opencode/skills',
    skill_ids=('character-artist','stylized-style','sculpting','retopology'),
    producer_variant='medium',timeout_sec=350,title='Tarin Vey round the measured medial apex while retaining the lower rim',
)
failure=response_failure(response,model)
recipe=_extract_json(response['text'])
with (folder/'native-c140-medial-rounding-response.json').open('x') as stream:
    json.dump({'source_file':source['file'],'source_sha256':source['sha256'],
               'inputs':{str(p.relative_to(base)):digest(p) for p in inputs},
               'images':{str(p.relative_to(root)):digest(p) for p in images},
               'prompt':prompt,'response':response,'failure':failure},stream,indent=2)
    stream.write('\n')
if failure or not recipe or not isinstance(recipe.get('replacements'),list):
    raise RuntimeError(failure or 'Native producer did not return the medial rounding patch')
print(response['session_id'])
