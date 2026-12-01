from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json


root = Path.cwd()
directory = Path(__file__).resolve().parent
base = directory.parent.parent
inputs = {
    'source': directory / 'saved-c140-jaw-fold-validation.json',
    'geometry': directory / 'native-c140-palpebral-diagnostic-validation.json',
    'visual_review': directory / 'native-c140-palpebral-diagnostic-blind-review/independent-review.json',
    'dense_coverage': directory / 'native-c140-palpebral-profile-density-validation.json',
    'design': base / 'design-spec.md',
}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


data = {role: json.loads(path.read_text()) for role, path in inputs.items() if role != 'design'}
saved = data['source']['saved_foundation']
source = directory / saved['file']
assert digest(source) == saved['sha256']
assert all(data[k]['source_sha256'] == saved['sha256'] for k in ('geometry', 'visual_review', 'dense_coverage'))
review = data['visual_review']
assert review['diagnostic_only'] and review['validation_sha256'] == digest(inputs['geometry'])
preference = _extract_json(review['response']['text'])
assert review['panels'][preference['preferred_candidate']] == 'moderate'
assert preference['visible_regressions_by_candidate'][preference['preferred_candidate']] == []
variant, = (row for row in data['geometry']['study']['variants'] if row['label'] == 'moderate')
assert [name for name, passed in variant['checks'].items() if not passed] == ['same_orbital_readability']
wanted = {('face_front', 'lookdev'), ('face_three_quarter', 'lookdev'), ('eye_corners', 'lookdev'),
          ('eyes_three_quarter', 'lookdev'), ('orbital_profile', 'clay')}
selected = [r for r in variant['renders'] if (r['view'], r['mode']) in wanted]
assert len(selected) == len(wanted) and all(digest(Path(r['path'])) == r['sha256'] for r in selected)
images = [Path(r['path']) for r in selected] + [root / 'references/zelda/zelda_face_hair.png']
coverage = {row['label']: row['dense_profile_diagnostic'] for row in data['dense_coverage']['study']['variants']}
prompt = (
    'Load the required native Blender character and texture skills. Preserve the preferred moderate authored eyelid '
    'geometry shown in the first five images for original adult Tarin Vey. The last attachment is a quality benchmark '
    'only. The independent visual reviewer said these openings have the best balance of corner taper and curvature. '
    'Blender found about 3% fewer actual visible iris samples in profile with this geometry, despite the globe being '
    'seated correctly and preserving the gaze. Do not alter the approved-for-diagnosis eyelid coordinates, globe mesh, '
    'materials, shininess, skin, pupil position, scar or texture pixels. Instead design a small local remap of the front '
    'eye UVs that enlarges the painted amber iris rim symmetrically and smoothly, preserving all UVs carrying the pupil, '
    'inner highlights, scleral contour, and the rear UV island. The image is already packed. Its current planar metric '
    'uses x=(u-.5)*36 mm, z=(v-.5)*20 mm. The pupil to iris transition is r=2.25–2.63 mm, the dark limbal line is '
    'r=4.65–5.50 mm, and the iris-to-sclera transition spans r=5.37–5.74 mm. Preserve UV positions exactly for r<=3.15 '
    'mm, for r>=8.3 mm and on the rear island. Use a smooth invertible radial sample warp near the edge so the ORIGINAL '
    'texture becomes a little wider on the visible eye surface without sliding the pupil or changing its size; the UV '
    'map should be compatible with the existing image texture input and GLB. At renderer radial input near 5.7–6.0 mm '
    'pull the UV sampling location inward to expand the actual iris edge. No edits that only change a measurement or tag. '
    'Try edge growth amount values .07, .12, .17, .22, .27, .32 mm, favoring the smallest verified recovery. '
    'Blender freezes every triangle intersecting the pupil protection disk and all native rear-UV triangles, checks '
    'area orientation and bound changes, uses the same original texture radius for visibility, and separately checks '
    'the rendered result. Keep the edge round in physical UV metric, keep the original ivory margin in the front '
    'portrait and avoid a doe-eyed or makeup effect. Keep both eyes at the same authored warp. Return strict JSON '
    'with rationale and operation_code implementing tarin_iris_edge_uv(u, v, expansion_mm), returning the actual '
    'new UV coordinates, and using only math. No IO, bpy, editing pixel data, or changing settings. '
    + json.dumps({'measured_profile_samples_before_optical_fit': coverage}, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'stylized-style', 'materials', 'texture-workflow'),
    producer_variant='medium', timeout_sec=450, title='Tarin Vey fit original iris markings to the preferred lids',
)
failure = response_failure(response, model)
recipe = _extract_json(response['text'])
with (directory / 'native-c140-iris-edge-response.json').open('x') as stream:
    json.dump({
        'source_file': source.name, 'source_sha256': saved['sha256'],
        'inputs': {str(path.relative_to(base)): digest(path) for path in inputs.values()},
        'images': {str(path.relative_to(root)): digest(path) for path in images},
        'prompt': prompt, 'response': response, 'failure': failure,
    }, stream, indent=2)
    stream.write('\n')
if failure or not recipe or not isinstance(recipe.get('operation_code'), str):
    raise RuntimeError(failure or 'Native producer did not return the iris-edge UV operation')
print(response['session_id'])
