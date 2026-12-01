from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json


root=Path.cwd()
folder=Path(__file__).resolve().parent
base=folder.parent.parent
inputs={
    'saved':folder/'saved-c140-dorsal-lower-planes-validation.json',
    'fit':folder/'native-c140-lid-shell-profile-fit-validation.json',
    'comparison':folder/'native-c140-lid-shell-profile-fit-blind-review/independent-review.json',
    'gate':folder/'formal-dorsal-lower-planes-review/face-gate-report.json',
    'design':base/'design-spec.md',
}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


data={name:json.loads(path.read_text()) for name,path in inputs.items() if name!='design'}
source=data['saved']['saved_foundation']
assert source['sha256']==digest(folder/source['file'])==data['fit']['source_sha256']==data['gate']['candidate_sha256']
assert data['gate']['design_spec_sha256']==digest(inputs['design'])
assert data['comparison']['validation_sha256']==digest(inputs['fit'])
assert _extract_json(data['comparison']['response']['text'])['visual_tie'] is True
fit=next(v for v in data['fit']['study']['variants'] if v['label']=='moderate')
assert fit['technical_pass'] and fit['max_contact_error_mm']==0.
views={('face_front','lookdev'),('face_three_quarter','lookdev'),('eyes_three_quarter','clay'),
       ('eye_corners','clay'),('orbital_profile','clay')}
evidence=[r for r in fit['renders'] if (r['view'],r['mode']) in views]
images=[Path(r['path']) for r in evidence]
assert len(images)==5 and all(digest(p)==r['sha256'] for p,r in zip(images,evidence,strict=True))
images.append(root/'references/zelda/zelda_face_hair.png')
prompt=(
    'Load the named native Blender skills. Finish the localized eyelid SKIN and inner-corner tones of original adult '
    'fantasy warden Tarin Vey. First five actual Blender images show a new connected eyelid shell in clay and color. '
    'This confirmed fit retains the 9.59 mm opening, the original amber iris, exact globe contact and profile exposure. '
    'The last image is a form-quality benchmark only. Independent comparison found the lower lid still fades into cheek '
    'and the nasal inner corner is blunt in render, though the geometry itself wraps the globe. Add targeted, visible '
    'skin coloration to make those anatomical surfaces legible at portrait scale. Use a short reddish umber medial '
    'transition at the tear corner, a restrained satin flesh-colored highlighted roll on the lower dry rim transitioning '
    'quickly into warm ordinary cheek, and modest deeper shadow hue at the folded upper crease where anatomy justifies it. '
    'A narrow matte translucent warm return where the lower lid meets the globe must continue quietly toward both '
    'canthi. Tone the crease with gradual color rather than a black line. Keep the distinctive face masculine adult with '
    'warm umber skin. Avoid cosmetic eyeliner, bright pink, cartoon black, separate pasted corner spot, under-eye bruise '
    'or a halo. Do not change globe, iris, scar or any actual mesh position. Make the full-strength trial visibly different '
    'enough to assess hierarchy. A subtle tint everywhere would repeat an earlier comparison tie. '
    'The harness rasterizes each mapped dry facial triangle using the dedicated anterior projection UVs, and combines the '
    'result with the existing packed eyebrow and scar pixels while preserving every already opaque scar or brow pixel. '
    'Do not set pigment on the fixed iris or surroundings. Return strict JSON with rationale and operation_code implementing '
    'plan_tarin_lid_finish(stations, base_color, strength) returning (dict[vertex_id] = (r,g,b,alpha), diagnostics dict). '
    'stations is a dict side -> 64 list of columns. Each column has id map keys rail_2 through rail_9, edge_control and '
    'shoulder_control, plus angle in radians: 0 lateral corner, +pi/2 upper central, pi medial corner, and -pi/2 lower '
    'central. Adjacent columns share mesh edges and fields interpolate. base_color is the Blender material base color '
    'linear RGB tuple. Return linear RGB each 0..1, alpha 0..0.80. Do not write other Blender data. Use math only. '
    'Strength .72 and 1. Tone should be continuous. For actual details summarize selected alpha and palette by region. '
    +json.dumps(fit['lower_roll_witness'],separators=(',',':'))
)
model='openai/gpt-6.2-sol'
response=invoke_opencode_gpt(
    model,prompt,files=images,skill_root=root/'.opencode/skills',
    skill_ids=('character-artist','stylized-style','texture-workflow','materials','lookdev'),
    producer_variant='medium',timeout_sec=450,title='Tarin Vey define the eyelid skin and inner-corner finish',
)
failure=response_failure(response,model)
recipe=_extract_json(response['text'])
with (folder/'native-c140-lid-finish-response.json').open('x') as stream:
    json.dump({'source_file':source['file'],'source_sha256':source['sha256'],
               'inputs':{str(p.relative_to(base)):digest(p) for p in inputs.values()},
               'images':{str(p.relative_to(root)):digest(p) for p in images},
               'prompt':prompt,'response':response,'failure':failure},stream,indent=2)
    stream.write('\n')
if failure or not recipe or not isinstance(recipe.get('operation_code'),str):
    raise RuntimeError(failure or 'Native producer did not return the localized eyelid finish')
print(response['session_id'])
