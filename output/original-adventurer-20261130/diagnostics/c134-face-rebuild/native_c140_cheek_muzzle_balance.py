from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json


root = Path.cwd()
folder = Path(__file__).resolve().parent
base = folder.parent.parent
files_by_role = {
    'skin_reopen': folder / 'saved-c140-skin-sheen-validation.json',
    'reblock': folder / 'native-c140-facial-reblock-faired-validation.json',
    'first_review': folder / 'native-c140-facial-reblock-faired-blind-review/independent-review.json',
    'design': base / 'design-spec.md',
}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


data = {role: json.loads(path.read_text()) for role, path in files_by_role.items() if role != 'design'}
source = data['skin_reopen']['saved_foundation']
assert digest(folder / source['file']) == source['sha256']
assert data['reblock']['editable_neutral_foundation_sha256'] == source['sha256']
assert data['first_review']['validation_sha256'] == digest(files_by_role['reblock'])
verdict = _extract_json(data['first_review']['response']['text'])
assert {data['first_review']['panels'][p] for p in verdict['preferred_candidate']} == {'moderate', 'full'}
rows = next(v for v in data['reblock']['measurements']['variants'] if v['label'] == 'moderate')
assert rows['technical_pass']
images = [Path(r['path']) for r in rows['renders'] if
          (r['view'], r['mode']) in {('face_front', 'lookdev'), ('face_three_quarter', 'lookdev'),
                                    ('face_side', 'clay'), ('muzzle_three_quarter', 'clay')}]
assert len(images) == 4
assert all(digest(p) == next(r['sha256'] for r in rows['renders'] if r['path'] == str(p)) for p in images)
images.append(root / 'references/zelda/zelda_face_hair.png')
prompt = (
    'Load the requested native Blender skills. The attached actual reblocked Blender portrait is the moderately revised '
    'original Tarin Vey; final image is a quality benchmark. Independent comparison preferred the reblocked eyelid '
    'wrap, subtler bridge break and more legible lips. It also found the under-eye cheek turns dimpled into a localized '
    'mound and the mouth corners pinched with a crease tail. From this reblocked geometry, restore part of the source '
    'cheek mass smoothly in a broad malar and lower cheek field, and soften creased corners while preserving upper lip '
    'roll anterior projection, sealed lip seam, wide nose and eye contact. Cheek retraction near X 42,Z 1630 is 4.3mm '
    'and X 36,Z 1601 is 4.6–5.0mm. Reduce peak cheek retraction by 35–70% in full strength, taper into orbital support '
    'gradually without widening the jaw. Corners in abs(X) about 16–27,Z 1577–1595, target gradual return into muzzle. '
    'The lower lip peak at X 0/Z 1578 moved 1.46mm anterior; balance it subtly and keep upper projection around 1.19mm '
    'at X 6/Z 1587. Do not add a deep groove or any new periorbital change. Return STRICT JSON with rationale and '
    'operation_code implementing rebalance_tarin_cheek_and_muzzle(points, offsets, orbits, wet, pinned, strength). '
    'points is original world Vectors keyed by vertex ID. offsets is exact already technically safe moderate reblock '
    'offset per ID in metres. Return (dict of all revised offsets, diagnostic dict) by smoothly scaling existing offsets '
    'on the local cheeks and mouth. Use factors 0–1, mathutils and stdlib, no arbitrary positions outside their original '
    'directions. All wet, pinned and orbital lid rail offsets unchanged exactly. Keep all nasal center at X<16mm,Z>1610 '
    'and all jaw below Z1563. Give separate local masks that only affect changed vertices. strength is .7 or 1.'
)
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'stylized-style', 'sculpting', 'retopology'),
    producer_variant='medium', timeout_sec=450, title='Tarin Vey restore cheek cohesion and ease the oral corners',
)
failure = response_failure(response, model)
recipe = _extract_json(response['text'])
with (folder / 'native-c140-cheek-muzzle-balance-response.json').open('x') as stream:
    json.dump({'source_file': source['file'], 'source_sha256': source['sha256'],
               'inputs': {p.name: digest(p) for p in files_by_role.values()},
               'images': {str(p.relative_to(root)): digest(p) for p in images},
               'prompt': prompt, 'response': response, 'failure': failure}, stream, indent=2)
    stream.write('\n')
if failure or not recipe or not isinstance(recipe.get('operation_code'), str):
    raise RuntimeError(failure or 'Native producer did not return the cheek and muzzle balance operation')
print(response['session_id'])
