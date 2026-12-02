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
atlas_file = directory / 'c140-collar-rim-midface-surface.json'
gate_file = directory / 'formal-collar-rim-review/face-gate-report.json'
renders = gate_file.parent / 'renders/evidence.json'
nasal_review = directory / 'native-c140-nasal-planes-verified-gaze-blind-review/independent-review.json'
plane_review = directory / 'native-c140-portrait-planes-profile-blind-review/independent-review.json'
inputs = (proof, atlas_file, gate_file, renders, nasal_review, plane_review, base / 'design-spec.md')


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


saved = read(proof)['saved_foundation']
source = directory / saved['file']
atlas, gate = read(atlas_file), read(gate_file)
assert digest(source) == saved['sha256'] == atlas['candidate_sha256'] == gate['candidate_sha256']
assert atlas['source_reopen_sha256'] == digest(proof) and atlas['review_sha256'] == digest(gate_file)
assert not gate['face_gate_passed']
surface = atlas['measurements']
head = [row for row in read(renders) if row['view'] in {
    'face_front_material', 'face_three_quarter_material', 'face_side',
}]
frames = head + surface['renders']
assert len(frames) == 7 and all(digest(Path(row['path'])) == row['sha256'] for row in frames)
images = [Path(row['path']) for row in frames] + [root / 'references/zelda/zelda_face_hair.png']
profile = {z: row for z, row in surface['nasal_sagittal_profile_by_z_mm'].items()
           if float(z) % 2 == 0 and 1630 <= float(z) <= 1668}
stations = {}
for yaw, row in surface['view_sections'].items():
    stations[yaw] = {key: datum for key, datum in row.items()
                     if (u := abs(int(key.split(',')[0]))) in (21, 30, 39, 48, 57)
                     and int(key.split(',')[1]) in (1608, 1616, 1624, 1632, 1640)}
reviews = [d['observed'] for d in gate['aggregate']['defects'] if d['region'] == 'face']
earlier = {f.parent.name: _extract_json(read(f)['response']['text'])['improvement_at_portrait_scale']
           for f in (nasal_review, plane_review)}
prompt = (
    'Load the assigned native Blender skills. Make a broader sculpted facial plane revision of original adult '
    'Tarin Vey. The first three images show the current portrait, four current closeups follow, then the quality '
    'benchmark. Preserve original character, square tapered jaw and current lip and eye design. '
    'All formal reviewers found the broad nasal profile too continuously rounded into the tip. Prior isolated '
    'dorsal lifts introduced a squared ledge. Prior cheek passes pushed a few key points 4–6mm forward and '
    'produced a bright isolated crest and dark hollow. This time redistribute the shape across a native patch '
    'and control how each regional depth changes through its neighbors. Build a coordinated form, not two bumps. '
    'Make a broad transverse nasal bridge rise that softens into the root and keeps an anatomically small '
    'supratip break above the broad tip. Use measured actual edges across Z1632–1666mm. Plan a convex rise '
    'roughly 1.1–1.9mm on the midbridge about Z1646–1652mm and a shallow change below it, without increasing '
    'the steepest ramp or creating a single abrupt slope step. Spread the correction through a strong gradual '
    'rise/fall and different depths on successive support edges. Avoid a hook, separate lump, pinched bridge, '
    'alar crease or changed nose-tip silhouette. The lower nose and alae Z<=1630 are fixed. '
    'Build a diagonal cheek plane from the lower orbit toward the lateral malar, preserving width and avoiding '
    'a new isolated bulge. Move the strongest part of the under-eye highlight outward across the entire '
    'upper cheek by coordinating small posterior relief at the existing medial crest near abs(X)30–38mm '
    'and broad, modest anterior support around abs(X)42–52mm. Transition naturally into the mid-cheek and '
    'lower orbital boundary with no abrupt ledge. May use a restrained .6–1.4mm posterior decrease in '
    'the lower-lateral cheek so long as it strengthens the side plane without a hollow. Do not add '
    'several millimetres of volume at the cheekbone itself. Leave the maxilla and nasolabial line intact. '
    'Make two full-strength candidates. "sweep" emphasizes moving the diagonal malar plane across the cheek '
    'with a somewhat more subtle broad bridge. "sculpted" emphasizes a fair convex bridge and an angular '
    'but continuous separation from the broad lateral cheek. Do not treat these as mere intensity rescalings. '
    'Use the whole editable wedge if necessary, run smooth fades at domain boundary and pinned native supports. '
    'The runtime has pts: ID->evaluated world Vector metres, adjacency: native edge graph for all IDs, allowed: '
    'editable native IDs, pinned: protected native IDs including the inner orbicular rails R3–R12 and scar/brow '
    'supports, profile: depth chart keyed by Z mm as float with each row holding xyz_mm, edge, triangle and polygon. '
    'The allowed patch is negative-Y facing within abs(X)<.068m, Y<-.018m, height 1.598..1.675m; near nostrils, '
    'lip, and external eye surface are pinned. X is lateral, -Y anterior, Z up. Do not alter iris, lid opening, '
    'expression, lip crest or temple. Keep nose X/Z motion under .45mm; elsewhere max X/Z norm 1.7mm and '
    'max total displacement 4mm. Do not invent geometry IDs. Return strict JSON with rationale and operation_code '
    'defining plan_tarin_midface_surface(pts, adjacency, allowed, pinned, profile, variant) which returns sparse '
    'world displacement in metres and diagnostics. Use only math/mathutils. The Blender harness will test a '
    'new mesh surface and exact source fingerprints. The source measurements and previous blind results follow. '
    + json.dumps({'actual_nose_profile_mm': profile, 'cheek_stations': stations, 'formal_observations': reviews,
                  'earlier_comparisons': earlier}, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
if refit:
    original_author = directory / 'native-c140-midface-surface-response.json'
    original_trial = directory / 'native-c140-midface-surface-validation.json'
    occlusion_file = directory / 'c140-midface-surface-occlusion-atlas.json'
    inputs += (original_author, original_trial, occlusion_file)
    trace = read(occlusion_file)
    earlier_trials = read(original_trial)
    assert trace['initial_midface_validation_sha256'] == digest(original_trial)
    assert trace['author_receipt_sha256'] == earlier_trials['author_receipt_sha256'] == digest(original_author)
    assert trace['source_sha256'] == earlier_trials['source_sha256'] == saved['sha256']
    visible_losses = {}
    for row in trace['study']['variants']:
        by_eye = row['far_eye_occlusion']
        visible_losses[row['label']] = {
            side: [ray for ray in data if ray['hits_iris']][::4] for side, data in by_eye.items()
        }
    involved = {i for eyes in visible_losses.values() for rows in eyes.values()
                for row in rows for i in row['native_triangle']}
    native = surface['native_vertices']
    referenced = {i: native[str(i)]['xyz_mm'] for i in sorted(involved) if str(i) in native}
    prompt = (
        'Load the assigned native Blender skills and refit original adult Tarin Vey. The exact current scenes '
        'are in the first seven images, followed by a quality benchmark. Two now-tested drafts improved the '
        'bridge slope and moved the cheek crest outwards. They kept tip, every eye mesh, the eye marks and '
        'profile eye views exact. The only failed technical check was far iris visibility. Sweep lost 62 and '
        '69 far-eye iris rays; sculpted lost 73 and 80. The blocking bridge triangles are now measured. '
        'Every lost iris ray meets the new skin at heights Z1650.45..1659.40mm, X roughly -6.8..+6.8mm. '
        'Do not push this upper section across the same sight corridors. Pay particular attention to '
        'center native IDs 10380/10342/10343, flank 10287/9624/9712, and opposite flank 9448/8785/8873. '
        'At the directly traced heights let the edited skin retreat toward the source, while retaining '
        'the cheek changes with no geometric regressions. Build the visible convex nasal rise lower, '
        'near the native anchors 10340 at Z1639.88 and 10341 at Z1644.76. Fair the transition from those '
        'anchors into the protected sight corridor to avoid a squared ledge. An upper rise necessarily '
        'reduces far iris exposure if it follows the prior motion; do not use that placement again. '
        'A positive shape around the lower middle bridge combined with a shallow supratip break is fine. '
        'Author two independent correction fields "low_sweep" and "balanced_profile". Low_sweep preserves '
        'the sweep cheek shape and builds a slightly lower, longer curve. Balanced_profile keeps the '
        'sculpted diagonal cheek with a distinct broad but low crest and more rounded transition. '
        'Maintain the nasal tip and gaze, no hook or new cheek bulge. Do not simply scale the entire '
        'draft. Aim for a visible profile difference and retain at least 97 percent of the source iris '
        'coverage in both far eyes. Up to 1.6mm crest where measured rays permit, preferably about '
        '.8–1.2mm at native anchors if fairness and anatomy permit. The strong whole-bridge gradient '
        'must taper smoothly into the fixed tip, upper root and lateral orbital skin. '
        'Return strict JSON with rationale and operation_code defining refit_tarin_midface_surface('
        'pts, adjacency, allowed, pinned, profile, variant, previous_offsets). pts maps native ID '
        'to evaluated world Vector metres. previous_offsets is the exact prior corresponding '
        'sweep or sculpted world displacements in metres. profile maps Z mm float to an actual '
        'sagittal witness holding world point xyz_mm and the crossed native edge ID pair. '
        'Keep previous motions on the cheek abs(X)>25mm if a local fit allows. Limits: XY lateral '
        'motion and Z motion in nose cannot exceed .45mm in XZ norm, elsewhere 1.7mm in XZ, '
        'and total 4.0mm. Negative world Y is anterior. Use only math/mathutils. '
        'Return sparse world displacements in metres and diagnostics. Never modify pinned, '
        'ineligible or original input points. Exact anatomical source stations and traced three-quarter '
        'blocking rays follow. '
        + json.dumps({'nasal_sagittal_stations': profile, 'ray_samples': visible_losses,
                      'blocking_native_vertices_mm': referenced}, separators=(',', ':'))
    )
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'stylized-style', 'sculpting', 'retopology'),
    producer_variant='medium', timeout_sec=340,
    title='Tarin Vey refit the lower bridge around measured iris sightlines' if refit
    else 'Tarin Vey sculpt continuous bridge and malar planes',
)
failure = response_failure(response, model)
answer = _extract_json(response['text'])
name = 'native-c140-midface-surface-refit' if refit else 'native-c140-midface-surface'
with (directory / f'{name}-response.json').open('x') as stream:
    json.dump({
        'source_file': source.name, 'source_sha256': saved['sha256'], 'response': response, 'prompt': prompt,
        'inputs': {str(path.relative_to(base)): digest(path) for path in inputs},
        'images': {str(path.relative_to(root)): digest(path) for path in images},
        'failure': failure,
    }, stream, indent=2)
    stream.write('\n')
if failure or not answer or not isinstance(answer.get('operation_code'), str):
    raise RuntimeError(failure or 'The native Blender production session returned no midface operation')
print(response['session_id'])
