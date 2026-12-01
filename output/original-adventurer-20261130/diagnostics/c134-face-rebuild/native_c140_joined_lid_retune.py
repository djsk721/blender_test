from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json


root = Path.cwd()
folder = Path(__file__).resolve().parent
base = folder.parent.parent
initial_path = folder/'native-c140-joined-lid-fit-validation.json'
author_path = folder/'native-c140-joined-lid-fit-response.json'
proof_path = folder/'saved-c140-malar-nasal-muzzle-validation.json'


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


initial, producer, proof = [json.loads(p.read_text()) for p in (initial_path,author_path,proof_path)]
candidate = proof['saved_foundation']
assert digest(folder/candidate['file']) == candidate['sha256'] == initial['source_sha256'] == producer['source_sha256']
assert initial['author_receipt_sha256'] == digest(author_path)
source, intermediate, full = initial['study']['variants']
assert intermediate['checks']['no_new_skin_or_accessory_overlap'] and not full['checks']['no_new_skin_or_accessory_overlap']
assert all(intermediate['visibility_checks'][k] for k in intermediate['visibility_checks'] if not k.endswith('/side'))
names = {'face_front','face_three_quarter','face_side','eyes_three_quarter','orbital_profile'}
renders = [r for r in source['renders'] if r['view'] in names and r['mode']=='clay']
assert len(renders) == len(names)
images = [Path(r['path']) for r in renders]
assert all(digest(p)==r['sha256'] for p,r in zip(images,renders,strict=True))
images.append(root/'references/zelda/zelda_face_hair.png')
data = {r['label']:{'visibility':r['visibility'],'aperture':r['aperture'],'profiles':r['aperture_profile_mm'],
                    'setback_mm':r.get('globe_setback_mm'),
                    'normal_alignment':r.get('affected_normal_alignment')} for r in (source,intermediate,full)}
original = _extract_json(producer['response']['text'])['operation_code']
prompt = (
    'Load all named native Blender skills. Retune the two coupled eyelid trials for the original Tarin Vey face. '
    'The first five images show the current source in matched clay; the final image is only a quality benchmark. '
    'The first native code is supplied because its midpoint held clearances and produced a smaller exposed globe in '
    'profile. At its higher amplitude, tests found 77 intersections only between the deep folded wet rails 11/12 '
    'and fixed inner socket faces, plus inverted triangles on that deep inner bridge. Also the older whole-rule '
    'blocked both 3/4 far irises at high amplitude after they lost roughly 25 percent. The middle variant preserved '
    'about 84 percent of each far iris and proved no new overlaps, lid penetrations, or mouth changes. Its profile '
    'globe area improved from 259 to 215 samples per eye. An increase in side-only iris samples was recorded. '
    'We want stronger visible reshaping of the canthi and upper/lower crease while maintaining the proven safe depth. '
    'Decouple the magnitude of the dry/visible sculpt from globe translation: cap setback strictly between 1.40 and '
    '1.80 mm in the two operating modes, so posterior wet rails do not collide. Keep the anatomical XZ corner shape '
    'stronger than the prior middle trial if safe, temper the nasal approach or upper arch so far iris remains readable, '
    'and improve the continuous lower roll from medial to temporal arc. A broad lower lid volume and a slim, controlled '
    'upper crease are preferred, with no extra isolated ridge. Do not reintroduce tiny local pushes alone. Do not move '
    'the whole eye X or Z, topology, nose, cheeks outside row 0, scar, lips, texture, or scalp. Keep controls, projection '
    'and failure thresholds within the original API. Keep exact +Y on 11–12 unless required by real contact. '
    'Return strict JSON with rationale and operation_code, fully runnable replacement implementing the same '
    'plan_tarin_joined_lid_fit(points, orbits, fit_contact, signed_globe, strength) signature. Input strengths remain '
    '.65 and 1. A short readable patch is acceptable only if returned code includes the full modified function. '
    'The Blender harness independently measures topology, skin crossings, dry penetration and wet clearance. '
    'Measured trials follow.\n'+json.dumps(data,separators=(',',':'))+'\nOriginal operation follows.\n'+original
)
model='openai/gpt-6.2-sol'
response=invoke_opencode_gpt(
    model,prompt,files=images,skill_root=root/'.opencode/skills',
    skill_ids=('character-artist','stylized-style','sculpting','retopology'),
    producer_variant='medium',timeout_sec=450,title='Tarin Vey strengthen the lid wrap within verified globe setback',
)
failure=response_failure(response,model)
recipe=_extract_json(response['text'])
with (folder/'native-c140-joined-lid-retune-response.json').open('x') as stream:
    json.dump({'source_file':candidate['file'],'source_sha256':candidate['sha256'],
               'inputs':{p.name:digest(p) for p in (initial_path,author_path,proof_path)},
               'images':{str(p.relative_to(root)):digest(p) for p in images},
               'prompt':prompt,'response':response,'failure':failure},stream,indent=2)
    stream.write('\n')
if failure or not recipe or not isinstance(recipe.get('operation_code'),str):
    raise RuntimeError(failure or 'Native producer failed to return the recalibrated orbital sculpt')
print(response['session_id'])
