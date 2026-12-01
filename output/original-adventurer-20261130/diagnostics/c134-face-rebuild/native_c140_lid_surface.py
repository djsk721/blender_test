from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json


folder = Path(__file__).resolve().parent
base = folder.parent.parent
root = Path.cwd()
proof = folder / 'saved-c140-lid-relief-validation.json'
atlas = folder / 'c140-lid-relief-skin-material-atlas.json'
gate = folder / 'formal-lid-relief-review/face-gate-report.json'
trials = folder / 'native-c140-lower-rim-wrap-faired-validation.json'
blind = folder / 'native-c140-lower-rim-wrap-faired-blind-review/independent-review.json'
prior = folder / 'native-c140-lid-finish-blind-review/independent-review.json'
inputs = (proof, atlas, gate, trials, blind, prior, base / 'design-spec.md')


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


snapshot = read(proof)['saved_foundation']
source = folder / snapshot['file']
measured = read(atlas)
assert digest(source) == snapshot['sha256'] == measured['source_sha256']
assert digest(gate) == measured['formal_face_gate_sha256']
tested, reviewed = read(trials), read(blind)
assert tested['source_sha256'] == reviewed['source_sha256'] == snapshot['sha256']
assert reviewed['validation_sha256'] == digest(trials)
current_review = _extract_json(reviewed['response']['text'])
assert current_review['visual_tie'] is True
by_variant = {v['label']: v for v in tested['study']['variants']}
wanted = [('source', 'face_front', 'lookdev'), ('source', 'face_three_quarter', 'lookdev'),
          ('source', 'eye_corners', 'lookdev'), ('fair', 'eyes_three_quarter', 'lookdev'),
          ('fair', 'orbital_profile', 'clay')]
frames = [next(r for r in by_variant[label]['renders'] if (r['view'], r['mode']) == (view, mode))
          for label, view, mode in wanted]
assert all(digest(Path(row['path'])) == row['sha256'] for row in frames)
images = [Path(row['path']) for row in frames] + [root / 'references/zelda/zelda_face_hair.png']
material = measured['measurements']['material_atlas']['shade']
rgb = material['node_inputs']['Mix (Legacy)'][1][:3]
roughness = snapshot['reopened_geometry']['skin_finish']['principled']['Roughness']
prompt = (
    'Load the four specified Blender skills. Finish the lower-eye skin of original adult Tarin Vey. The first '
    'three attachments show the editable source. The next two are a technically valid sculpt that reveals '
    'the three-quarter lower strip with no iris loss; blind review found it tied with the source because the '
    'lower rim flattens into a broad under-eye shadow and the corner taper reads weakly. The final image is a '
    'quality benchmark for readable hierarchy. Do not borrow its color palette, distinctive lashes, or features. '
    'The previous subtler glaze and separate lash trial did not solve portrait-scale lower lid readability. '
    'Create deliberate, natural lower-lid color and finish with a warm dry crest R6 and near R5, slightly darker '
    'warm contact edge at the turn near R7/R8, and a clean return to normal matte cheek by R4. Make the '
    'difference in values strong enough to establish a volume at portrait scale without a black line, pink '
    'makeup, bruise, eyeliner, glossy wet streak, or pale halo. Use different amplitude for the nasal and '
    'temporal canthus. The middle lower crest may use 6–14% lift in linear luminance; keep any darker '
    'contact turn narrowly supported by underlying form and fade smoothly at both corners. Regard normal cheek '
    'roughness as the inherited exact value. Give the tissue a broad diffuse return with restrained roughness '
    'variance, roughly 0.52–0.63 on the immediately adjoining lower rim and subtle warm pigment changes on R5. '
    'Preserve stable, mature expression, existing sclera, amber pupil and iris, brows, scar, hairstyle and '
    'surrounding facial planes. Paint only permitted R4–R8 on the lower arc and the very ends of the canthi. '
    'The soft trial runs on the exact working model. Defined runs on the smoother independently non-regressing '
    'outward rim with more deliberate color and roughness contrast. Author both within one function. The '
    'harness makes high-resolution Blender images in the dedicated projection UV for selected connected skin '
    'polygons, preserves every other material assignment, packs both PBR textures, and compares real fixed-camera '
    'renders. Return strict JSON with rationale and operation_code defining '
    'plan_tarin_lid_surface(stations, base_rgb, base_roughness, variant) -> (by_vertex, diagnostics). '
    'stations[side] is a list of 64 dictionaries, each with integer column and ids mapping rail number to '
    'native vertex ID. C0 temporal, C16 upper, C32 nasal, C48 lower. The IDs object only contains R4–R8 for '
    'permitted columns 0–4 and 29–63. Return native ID -> (linear R, G, B, roughness) within 0..1. Missing IDs '
    'leave the exact base values. Be smooth also across column wrap. Use variant soft or defined. Only math, '
    'no Blender calls or I/O. Source shader values follow. '
    + json.dumps({'base_linear_rgb': rgb, 'base_roughness': roughness,
                  'blind_findings': current_review['unresolved_face_defects']}, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'stylized-style', 'materials', 'texture-workflow'),
    producer_variant='medium', timeout_sec=320, title='Tarin Vey finish the lower eyelid surface for portrait readability',
)
failure = response_failure(response, model)
recipe = _extract_json(response['text'])
with (folder / 'native-c140-lid-surface-response.json').open('x') as stream:
    json.dump({
        'source_file': source.name, 'source_sha256': snapshot['sha256'],
        'inputs': {str(p.relative_to(base)): digest(p) for p in inputs},
        'images': {str(p.relative_to(root)): digest(p) for p in images},
        'response': response, 'prompt': prompt, 'failure': failure,
    }, stream, indent=2)
    stream.write('\n')
if failure or not recipe or not isinstance(recipe.get('operation_code'), str):
    raise RuntimeError(failure or 'The producer did not return a lower-lid surface plan')
print(response['session_id'])
