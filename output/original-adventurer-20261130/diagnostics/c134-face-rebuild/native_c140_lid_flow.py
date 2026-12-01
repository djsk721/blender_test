from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json


root = Path.cwd()
folder = Path(__file__).resolve().parent
base = folder.parent.parent
inputs = {
    'source': folder / 'saved-c140-dorsal-lower-planes-validation.json',
    'atlas': folder / 'c140-dorsal-socket-cheek-atlas.json',
    'prior_validation': folder / 'native-c140-socket-cheek-side-exposure-validation.json',
    'prior_comparison': folder / 'native-c140-socket-cheek-side-exposure-blind-review/independent-review.json',
    'design': base / 'design-spec.md',
}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


data = {name: json.loads(path.read_text()) for name, path in inputs.items() if name != 'design'}
saved = data['source']['saved_foundation']
source = folder / saved['file']
assert digest(source) == saved['sha256']
assert all(data[name]['source_sha256'] == saved['sha256'] for name in ('atlas', 'prior_validation', 'prior_comparison'))
assert data['atlas']['source_snapshot_sha256'] == digest(inputs['source'])
assert data['prior_comparison']['validation_sha256'] == digest(inputs['prior_validation'])
review = _extract_json(data['prior_comparison']['response']['text'])
assert data['prior_comparison']['panels'][review['preferred_candidate']] == 'source'
source_pass, = (row for row in data['prior_validation']['study']['variants'] if row['label'] == 'source')
required = {
    ('lookdev', 'face_front'), ('lookdev', 'face_three_quarter'), ('clay', 'face_side'),
    ('clay', 'eyes_three_quarter'), ('clay', 'malar_oblique'), ('clay', 'orbital_profile'),
}
renders = [r for r in source_pass['renders'] if (r['mode'], r['view']) in required]
assert len(renders) == len(required) and all(digest(Path(row['path'])) == row['sha256'] for row in renders)
images = [Path(row['path']) for row in renders] + [root / 'references/zelda/zelda_face_hair.png']
atlas = data['atlas']['measurements']['sections']
radii = (.5, 1., 1.5, 2., 2.5, 3., 3.5, 4., 4.5, 5., 5.5, 6., 7., 8., 9., 10., 11., 12., 13., 14., 16., 18., 20.)
profiles = {}
for side, sections in atlas.items():
    profiles[side] = {}
    for section in sections:
        depth = {q['distance_mm']: q['y_mm'] for q in section['profile']}
        profiles[side][section['column']] = {
            'origin': [round(x, 3) for x in section['anchor_world_mm']],
            'axis': [round(x, 4) for x in section['outward_xz']],
            'depth': [round(depth[r], 3) if r in depth else None for r in radii],
        }

prompt = (
    'Use the required native Blender skills as Tarin Vey character sculptor. The six Blender views are the verified '
    'current subject. Last is a visual quality benchmark only. Tarin is the original adult fantasy warrior from this '
    'design: warm umber, dark amber gaze, broad nose, tapered square jaw, small pale right brow scar. Retain his '
    'adult bone structure, intentional eyelids, aperture, gaze, facial asymmetry and cheekbone. '
    'The two preceding broad cheek sculpt strengths lost a blind comparison: they shifted the high cheek posterior '
    'and lateral, yielding a narrower strip and a deeper falloff in both strengths. Current source is preferable. '
    'Study the attached clay close views and numeric depth stations. There are TWO different contour defects here. '
    'Lower midlid: stations 44–52 have a local depth reversal around 2.5–5 mm followed by a rapid fall into the '
    'forward cheek. This splits the lid and cheek into separately lit bands. Preserve the immediate rim shadow and '
    'lift the recessed strip toward the forward cheek along a single mild continuous falloff, blending into the '
    'existing zygoma. Do not subtract high medial cheek mass, push it back into a hollow or shift the cheek in XZ. '
    'Upper midlid: columns 8–20 show a protruding, nearly flat shelf around 2–4 mm from the margin, followed by '
    'a tight shoulder around 5–7 mm. Seat and thin the exterior dry profile of this lip so the first 4 mm read as '
    'an eyelid, then carry the lower shoulder into the brow shadow over a longer transition. Leave brow and scar '
    'attachment intact. Keep the recognizable top lid, no sunken eye or makeup crease. '
    'Build the correction from the measured angular/radial surface profiles that are passed at runtime. Use an '
    'endpoint- and derivative-matched smoother ramp or equivalent continuous surface construction with radial and '
    'angular continuity. Evaluate positive-Y upper seating separately from negative-Y lower support fill. '
    'Taper smoothly at the untouched nose-side wall and outer corner. Match the outer source tangent closely. Aim '
    'for visible reduction of the mid-lower contour reversal and the upper-lid protrusion, with thin margin readable. '
    'Anticipate both a .68 and a 1.0 mix. Normalize or smooth adjacent angular stations so the profile solve cannot '
    'introduce ridges between columns. Do not change world X or Z. Typical displacements are 0.7–2.3 mm, '
    'under 3.6 mm. Negative world Y is anterior. '
    'Return JSON with rationale and operation_code containing plan_tarin_lid_flow(points, sites, allowed, pinned, '
    'profiles, strength). points maps native IDs to source world vectors in metres. Return (offsets, diagnostics), '
    'where offsets maps allowed native IDs to (0., dy_in_metres, 0.) DISPLACEMENT vectors from the source, and '
    'diagnostics is JSON-compatible. sites maps IDs to (side, angle_rad, radius_mm, outer_boundary_mm). Angle sign '
    'is reversed for R, so fractional column=(angle*32/pi*(1 for L else -1)) mod 64. Columns 16 and 48 are upper '
    'and lower. profiles matches the arrays supplied here, indexed by side then integer column, with fixed radii '
    'under the key radii_mm. The sampled profiles are independent from the dry vertex control positions, '
    'so interpolate or project the measured correction field to the actual sites. Restrict edits to allowed IDs '
    'that have sites, and omit pinned IDs. The source wet contact rails 7–12, eyes, mouth, nose and scar support '
    'are pinned. Blender verifies normal orientation, collisions, visibility and protected geometry separately. '
    'Use only math and mathutils, with no execution outside the Blender script. '
    + json.dumps({'radii_mm': radii, **profiles}, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'stylized-style', 'sculpting', 'retopology'),
    producer_variant='medium', timeout_sec=450, title='Tarin Vey fit continuous measured eyelid transitions',
)
failure = response_failure(response, model)
recipe = _extract_json(response['text'])
with (folder / 'native-c140-lid-flow-response.json').open('x') as stream:
    json.dump({
        'source_file': source.name, 'source_sha256': saved['sha256'],
        'inputs': {str(path.relative_to(base)): digest(path) for path in inputs.values()},
        'images': {str(path.relative_to(root)): digest(path) for path in images},
        'profile_controls': {'radii_mm': radii, **profiles},
        'prompt': prompt, 'response': response, 'failure': failure,
    }, stream, indent=2)
    stream.write('\n')
if failure or not recipe or not isinstance(recipe.get('operation_code'), str):
    raise RuntimeError(failure or 'Native producer did not return the section-driven sculpt')
print(response['session_id'])
