from hashlib import sha256
import json
from pathlib import Path
import sys

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json


directory = Path(__file__).resolve().parent
base = directory.parent.parent
root = Path.cwd()
refit = sys.argv[1:] == ['--refit']
assert not sys.argv[1:] or refit
proof = directory / 'saved-c140-collar-rim-validation.json'
atlas_path = directory / 'c140-collar-rim-mouth-topology.json'
gate_path = directory / 'formal-collar-rim-review/face-gate-report.json'
evidence = gate_path.parent / 'renders/evidence.json'
collar_trial = directory / 'native-c140-collar-rim-validation.json'
earlier = directory / 'native-c140-lip-structure-contact-corrected-blind-review/independent-review.json'
inputs = (proof, atlas_path, gate_path, evidence, collar_trial, earlier, base / 'design-spec.md')


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


saved = read(proof)['saved_foundation']
source = directory / saved['file']
atlas, gate = read(atlas_path), read(gate_path)
assert digest(source) == saved['sha256'] == atlas['candidate_sha256'] == gate['candidate_sha256']
assert not gate['face_gate_passed'] and atlas['source_reopen_sha256'] == digest(proof)
assert saved['comparison_validation_sha256'] == digest(collar_trial)
frames = [r for r in read(evidence) if r['view'] in {'face_front_material', 'face_three_quarter_material', 'face_side'}]
fair, = (r for r in read(collar_trial)['study']['variants'] if r['label'] == 'fair')
frames.extend(r for r in fair['renders'] if (r['view'], r['mode']) in {
    ('muzzle_frontal', 'clay'), ('muzzle_profile', 'clay'), ('muzzle_profile', 'lookdev'),
})
assert len(frames) == 6 and all(digest(Path(r['path'])) == r['sha256'] for r in frames)
images = [Path(r['path']) for r in frames] + [root / 'references/zelda/zelda_face_hair.png']
shape = atlas['measurements']
sections = {
    z: [round(row[str(x)]['y_mm'], 3) for x in (0, 3, 6, 9, 12, 18, 24)]
    for z, row in shape['frontal_rays_by_z_and_x_mm'].items()
    if 1566 <= float(z) <= 1598 and float(z) % 1 == 0
}
envelope = {
    z: [row['xyz_mm'][:2], row['crossed_edge']]
    for z, row in shape['sagittal_envelope_by_z_mm'].items()
    if 1565 <= float(z) <= 1594 and float(z) % 1 == 0
}
findings = [d['observed'] for d in gate['aggregate']['defects']
            if any(term in d['observed'].lower() for term in ('lip', 'muzzle', 'mouth'))]
prompt = (
    'Load the assigned native Blender skills. Sculpt the real lower-face silhouette of original adult Tarin Vey. '
    'The first six attachments are the exact existing pose, ending with an original-quality benchmark reference. '
    'The independent review found a flat mouth seam from the front and a projecting stepped lower lip in profile. '
    'Earlier variants tweaked the local contact only, causing overlaps or an invisible result at portrait size. '
    'This pass must visibly form a soft paired upper rim and a controlled full lower lip above the same tapered '
    'square chin. Maintain a relaxed closed mouth, current width, strong adult silhouette, and existing collar and '
    'identity. Prioritize the normal-sized frontal and three-quarter portraits, then the true side. '
    'On this mesh, the central lower envelope changes by up to 1.83 mm depth per mm height near Z1571.5–1572, '
    'then flattens at Z1576–1579. Redistribute volume across the entire return, not just one edge: shallow '
    'anterior support under the lip at Z1567–1572, modest recession of the projected front at Z1573–1578, '
    'and a broader smooth transition into the original chin pad. Aim to reduce peak return slope 15–30 percent '
    'without flattening the lower lip, making a long crease or projecting the chin pad. '
    'Build a deliberate but understated upper lip. Near |X| 4–7 mm, carry the paired upper rim around Z1585–1589 '
    'with approximately 0.9–1.9mm anterior relief and a small Z crest support around each philtral column. The '
    'center has a local lip tip at Z1584; soften its abrupt jump, retaining a shallow paired shape and the closure. '
    'A small amount of anterior support may be used on the medial sides of the philtrum and taper into the '
    'existing corners. The exact protected 15 closure vertices must stay fixed. The majority of the visible '
    'lip shoulder outside this lock is available. Fade smoothly with measured native graph distance across '
    'the protected seam, preserve existing opposing inner surfaces and keep corners neutral. Do not touch '
    'the past outer mouth collision zone inside seam depth (around X -12 to -18 mm, Z1581.5 to 1584.8) '
    'or proximal nostril, cheekbone, ear, collar, any material or eye. '
    'Author two coherent variants. "flow" balances paired upper crests with a longer lower return. "sculpted" '
    'puts stronger emphasis on upper rim roll and a shorter defined lower edge with rounded profile. Both must '
    'be visibly better than the source and keep the same chin landmark, projected lips in profile and natural '
    'adult expression. The exact operating region includes native facial patch points with |X| <=30 mm, Y < -48 '
    'mm, and Z1558..1600 mm, excluding locks. Fade to zero before the region boundary, exclude interior opposing '
    'skin from direct deformation, and avoid creating an unsmooth crease from a hard geodesic multiplier. '
    'Max moves 3.2mm total, X .7mm, Z 1.6mm. Negative Y is anterior. For a revision visible at full scale '
    'use the upper range sensibly. Return strict JSON with rationale and operation_code defining '
    'plan_tarin_lip_chin(points, adjacency, allowed, locked, variant). points maps native vertex ID to evaluated '
    'world Vector in metres, adjacency maps ID to adjacent native vertex IDs, allowed and locked are sets, '
    'variant is flow or sculpted. Return sparse world displacement by allowed ID (in metres) and diagnostics. '
    'Use math/mathutils only. Do not change point inputs. Exact Blender cross sections and the preflight '
    'independent observations follow. '
    + json.dumps({'frontal_x_mm': [0, 3, 6, 9, 12, 18, 24], 'Y_mm_by_Z': sections, 'envelope': envelope,
                  'closure_xyz_mm': {i: shape['patch'][str(i)]['xyz_mm'] for i in shape['protected_contact_vertices']},
                  'peak_return_slope': shape['steepest_sagittal_steps'], 'observations': findings},
                 separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
if refit:
    initial_author = directory / 'native-c140-lip-chin-response.json'
    initial_trial = directory / 'native-c140-lip-chin-validation.json'
    independent = directory / 'native-c140-lip-chin-blind-review/independent-review.json'
    inputs += (initial_author, initial_trial, independent)
    trial, review = read(initial_trial), read(independent)
    assert trial['source_sha256'] == review['source_sha256'] == saved['sha256']
    assert trial['author_receipt_sha256'] == digest(initial_author) and review['validation_sha256'] == digest(initial_trial)
    verdict = _extract_json(review['response']['text'])
    assert review['panels'][verdict['preferred_candidate']] == 'source'
    for name in ('muzzle_profile_clay.png', 'muzzle_frontal_lookdev.png'):
        sheet = independent.parent / name
        assert digest(sheet) == review['submitted_images'][name]
        images.insert(-1, sheet)
    winners = {r['label']: r for r in trial['study']['variants']}
    comparative = {label: {z: y for z, y in row['profile']['profile_y_mm'].items() if 1582.5 <= float(z) <= 1594}
                   for label, row in winners.items()}
    prompt = (
        'Load the assigned native Blender skills and correct the tested lower face for original adult Tarin Vey. '
        'The first six images are the exact current master. The next two anonymous comparisons have source B, '
        'flow C, sculpted A. Last image is a quality benchmark. Both editable Blender drafts reduced the physical '
        'lower-return steepness, with flow from 1.829 to 1.549, but the blind reviewer preferred source. Both '
        'drafts introduced a shelf-like increase in upper-lip projection at Z1586–1590. The profile witnesses '
        'show at Z1589: source Y -80.51mm, flow -81.90mm, sculpted -81.96mm. The wider projected upper was also '
        'less naturally paired from the front. The source makes the upper paired shape easier to read. Do not '
        'move the surface forward of the existing sagittal envelope in the upper lip. Keep some actual visible '
        'upper-lip volume. For a useful paired contour redistribute highlights with small differential relief '
        'inside that envelope or a smooth shallow recess; keep the two side pillars, avoid a new sharp spike, '
        'and preserve the neutral closure. Do not rerun prior anterior crease fields. '
        'Draft "return" keeps all source vertices above Z1581.4mm fixed, concentrates on a better continuous '
        'lower return than the previous flow, and must keep lower-lip crown volume. Build on verified flow moves '
        'below that height. Broadly redistribute anterior depth at Z1567–1572 and soften the ridge at Z1573–1577. '
        'Aim for a 25–34 percent measured slope reduction at source hard-step Z1571.5–1572 and broad smooth '
        'slope taper without relocating the chin pad or creating pouting. Draft "balanced" uses the same '
        'lower improvement plus an upper pass that deliberately biases posterior, leaving source profile '
        'maximum unchanged or slightly recessed (up to +.45mm Y) at Z1585–1593. Use tiny relief within the '
        'envelope to keep two upper forms. Use the tabulated source sagittal Y envelope per height to limit '
        'each upper vertex; budget another .08mm to interpolation only if necessary. Avoid new angular '
        'silhouette where the actual front is a different vertex near X ±5.5mm. Respect all lock IDs, '
        'use actual adjacency and safe feathering, and no relative upper/lower contact shift. '
        'Return strict JSON with rationale and operation_code defining refit_tarin_lip_chin(points, adjacency, '
        'allowed, locked, variant, previous_offsets, upper_front_mm). Points maps all native IDs to actual '
        'evaluated world Vector in metres; adjacency is list of neighboring native IDs for every vertex. '
        'previous_offsets is the verified previous flow displacements mapping ID to world Vector in metres, '
        'upper_front_mm maps real floating height mm to source anterior boundary Y mm, from 1582.5 to 1598. '
        'Return sparse world displacements (metres) and JSON diagnostics. Variant is return or balanced. '
        'The allowed domain is original |X| <=30mm, Y<-48mm, Z1558..1600mm, with locked omitted. '
        'Max move 3.2mm total, X .7mm, Z 1.6mm. Use math/mathutils only. Preserve eyes, ears, contacts, '
        'collar, current jaw width and face identity. Translate measured profile evidence into edited '
        'surface, rather than merely loosening a threshold. Measured upper profiles and visual comments follow. '
        + json.dumps({'upper_envelope_by_trial_mm': comparative,
                      'remaining_defects': verdict['unresolved_face_defects']}, separators=(',', ':'))
    )
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'stylized-style', 'sculpting', 'retopology'),
    producer_variant='medium', timeout_sec=340,
    title='Tarin Vey preserve upper-lip depth and round the lower return' if refit
    else 'Tarin Vey model the upper lip and lip-to-chin silhouette',
)
failure = response_failure(response, model)
answer = _extract_json(response['text'])
name = 'native-c140-lip-chin-refit' if refit else 'native-c140-lip-chin'
with (directory / f'{name}-response.json').open('x') as stream:
    json.dump({
        'source_file': source.name, 'source_sha256': saved['sha256'], 'response': response, 'prompt': prompt,
        'inputs': {str(path.relative_to(base)): digest(path) for path in inputs},
        'images': {str(path.relative_to(root)): digest(path) for path in images},
        'failure': failure,
    }, stream, indent=2)
    stream.write('\n')
if failure or not answer or not isinstance(answer.get('operation_code'), str):
    raise RuntimeError(failure or 'The native Blender production session returned no mouth operation')
print(response['session_id'])
