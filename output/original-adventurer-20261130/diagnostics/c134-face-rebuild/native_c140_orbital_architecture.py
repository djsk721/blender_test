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
atlas = directory / 'c140-collar-rim-orbital-visibility.json'
gate = directory / 'formal-collar-rim-review/face-gate-report.json'
evidence = gate.parent / 'renders/evidence.json'
earlier_comparison = directory / 'native-c140-lower-rim-wrap-faired-blind-review/independent-review.json'
inputs = (proof, atlas, gate, evidence, earlier_comparison, base / 'design-spec.md')


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


saved = read(proof)['saved_foundation']
source = directory / saved['file']
measurement = read(atlas)
report = read(gate)
assert digest(source) == saved['sha256'] == measurement['source_sha256'] == report['candidate_sha256']
assert not report['face_gate_passed'] and digest(gate) == measurement['formal_face_gate_sha256']
frames = [r for r in read(evidence) if r['view'] in {
    'face_front_material', 'face_three_quarter_material', 'face_side',
}]
assert len(frames) == 3 and all(digest(Path(r['path'])) == r['sha256'] for r in frames)
images = [Path(r['path']) for r in frames]
for name in ('eyes_three_quarter_lookdev.png', 'orbital_profile_clay.png'):
    old = earlier_comparison.parent / name
    assert digest(old) == read(earlier_comparison)['submitted_images'][name]
    images.append(old)
images.append(root / 'references/zelda/zelda_face_hair.png')
sections = {
    side: {c: {
        'coordinates_mm': [[round(v, 3) for v in row['native_vertices'][str(r)]['world_mm']]
                           for r in range(3, 9)],
        'near_quarter_dry_band_visible_of_8': row['views']['near_quarter']['visible_skin_strip_samples'],
    } for c, row in columns.items() if int(c) % 4 == 0}
    for side, columns in measurement['measurements']['eyelid_strip'].items()
}
findings = [d['observed'] for d in report['aggregate']['defects'] if d['region'] == 'eyes']
prompt = (
    'Load the assigned native Blender skills. Rebuild the anatomical eyelid mechanism of original adult Tarin Vey. '
    'The first three attachments are the current source, next two show a rejected experiment (center panel source), '
    'last is a quality benchmark. Keep the broad original face, alert neutral expression, dark amber gaze, and scar. '
    'Do not borrow the benchmark eye shape or character. This is a substantial coordinated orbital edit. '
    'Small independent changes to the lip of the lid or a narrow R4/R5 trough have tied or introduced a double '
    'contour. All three current reviews find weak contact at BOTH corners and a lower lid hidden in the profile. '
    'In near quarter the temporal corner dry strip is roughly 20–27 percent visible, lower strip 77–80 percent. '
    'The true profile is naturally more occluded, and a tiny exposed spherical sliver without a well-defined skin '
    'corner is undesirable. Two continuous skin turns around the globe should remain obvious in portrait and '
    'match opposite quarters. Keep the major cheek plane, and do not dig a sharply outlined tear trough. '
    'Use a broad R0–R8 cross section, instead of pushing a single rail forward. Author two genuinely distinct trials. '
    'cradle builds a visible lower tarsal platform and frees the temporal corner with a broad smooth transition '
    'into the next orbital/cheek ring. Integrate upper lid side so both margins visibly meet at the attachment. '
    'canthus emphasizes real canthal structure: seat a finer tapered temporal union with upper overlapping the '
    'lower at the ends, shape a modest rounded medial return with believable lower-lid continuity, and carry the '
    'skin turn into the nose-side plane. Use the complete aperture and distributed lower band so these are readable '
    'at portrait distance. Both variants can reshape the opening moderately where anatomically useful. '
    'Allow approximately 1–2mm reshape at the central and outer lower lid and up to 2–3mm at adjacent dry bone '
    'transition, provided you do not create an eye bag, staring expression, separate fold or asymmetry. '
    'Use coherent radial targets and taper angularly, honor the source existing contact and world coordinates. '
    'In the runtime, points maps native ID to a world Vector in metres, negative Y anterior. orbits[side][c][r] '
    'is native ID (None at the three absent R0 vertices), C0 temporal C16 upper C32 nasal C48 lower on both eyes. '
    'allowed is the set of eligible IDs, dry R0–R6 and wet R7/R8 excluding brow and scar support. '
    'Use fit_contact(side, point, dx, dz) for each wet move; it returns the absolute seated world Vector or None. '
    'If None, reduce proposed XZ or leave that vertex fixed. Preserve the signed sphere seating. '
    'signed_globe(side, point) returns outside-positive metres. Maximum dry displacement 4.2mm, dry XZ 2.8mm, '
    'wet 2.30mm total and 1.85mm XZ. Keep R9–R12, skull outside the row boundary, painted eyes and UVs, brow and '
    'scar unchanged. Output no separate objects, textures, or topology edits. Return strict JSON with rationale '
    'and operation_code defining plan_tarin_orbital_architecture(points, orbits, allowed, fit_contact, '
    'signed_globe, variant). Return a sparse dict of displacements for eligible native IDs, and diagnostics. '
    'Use only math/mathutils. Measured R3 to R8 rows and review observations follow. '
    + json.dumps({'sections': sections, 'three_review_findings': findings}, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
if refit:
    original_author = directory / 'native-c140-orbital-architecture-response.json'
    original_test = directory / 'native-c140-orbital-architecture-validation.json'
    first = read(original_test)
    assert first['source_sha256'] == saved['sha256'] and first['author_receipt_sha256'] == digest(original_author)
    inputs += (original_author, original_test)
    trials = {}
    for row in first['study']['variants']:
        trials[row['label']] = {
            'globe_and_iris_samples': {view: [result['samples'], result['iris']]
                                       for view, result in row['visibility'].items()},
            'dry_band': {side: {arc: result['near_quarter']['visible_samples']
                                for arc, result in row['witnesses']['dry_band_visibility'][side].items()}
                         for side in ('L', 'R')},
            'worst_triangles': row.get('largest_triangle_turns', [])[:4],
        }
    prompt = (
        'Load the assigned native Blender skills. Correct both exact Blender trials of original Tarin Vey. '
        'The native shape preserved painted amber gaze, contact seating, brow and all other objects. The '
        'unrendered full variants failed two checks: the opening shrunk too far, especially near quarter '
        '(from 1340 visible globe rays to 947 cradle and 997 canthus); a steep dry bend at temporal upper '
        'C3–4 R4–5 produced triangle normal cosine .458 and .494. There were no new mesh overlaps or dry '
        'globe intersections. Cradle doubled near-quarter visible outer-corner strip samples but lost lower '
        'strip samples; canthus kept the extra 9/8 lower samples but gained little outer-corner visibility. '
        'Shape both into balanced, visually strong tests. Preserve dry arc anatomy where useful. Do not '
        'simply scale everything globally. For both, to rebuild the main aperture, reduce the central lower '
        'wet lift about 35–55 percent and consider a modest upper peak lift near C12–19, seat each proposed '
        'wet XZ shift on the sphere, and carry the revised wet positions smoothly into R5/R6. Preserve '
        'medial taper around C32 but pull back less along the lower nasal arc. This needs roughly 80 percent '
        'or more of original globe rays and at least 83 percent iris rays in front and both quarters. '
        'The source aperture is 25.85x10.02mm; full trials 23.6–23.8x8.1–8.5mm. Aim for roughly at least '
        '24.4mm width and at least 9.1mm height while keeping good lower/outer wrap. There is freedom to '
        'shape within these values. Do not widen the eye beyond the design or raise brow support. '
        'Fair the pronounced R4–5 hinge at C3–4 smoothly across C1–7 and R3–R6. At C4 the hinge is about '
        '1.37mm extra Y setback on R4 relative to R5 on cradle. At C3 on canthus it is about 1.24mm. '
        'Budget about 0.25–0.55mm reduction of setback at R4 and possibly 0.15–0.30mm addition to R5 to '
        'restore a flowing cross-section. Feather away the change rather than treating only the named '
        'vertices. Keep at least one distinct draft centered on direct lower-to-outer wrap and the other '
        'on inner and outer anatomical corner shape. Preserve existing contact tolerances, clear of the '
        'globe on dry rails. If seating fails, back off both wet rails of a column. Output strict JSON with '
        'rationale and operation_code defining refit_tarin_orbital_architecture(points, orbits, allowed, '
        'fit_contact, signed_globe, label, previous_offsets). Label cradle or canthus. Previous offsets map '
        'native IDs to the exact previous moved world Vector displacements in metres. Use the provided '
        'previous offsets and modify them. Return new sparse world displacements by eligible ID, diagnostics. '
        'C0 temporal, C16 upper, C32 nasal, C48 lower. orbits[side][c][r] column-major. Negative Y anterior. '
        'Dry R0–6 maximum 4.2mm total and 2.8mm XZ, wet R7–8 2.30mm total and 1.85mm XZ; R9+ and all '
        'ineligible points fixed. Use math/mathutils only. Actual Blender witness measurements follow. '
        + json.dumps(trials, separators=(',', ':'))
    )
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'stylized-style', 'sculpting', 'retopology'),
    producer_variant='medium', timeout_sec=340,
    title='Tarin Vey refit the aperture and fair the outer turn' if refit else 'Tarin Vey rebuild the full orbital skin turns',
)
failure = response_failure(response, model)
answer = _extract_json(response['text'])
name = 'native-c140-orbital-architecture-refit' if refit else 'native-c140-orbital-architecture'
with (directory / f'{name}-response.json').open('x') as stream:
    json.dump({
        'source_file': source.name, 'source_sha256': saved['sha256'], 'response': response, 'prompt': prompt,
        'inputs': {str(path.relative_to(base)): digest(path) for path in inputs},
        'images': {str(path.relative_to(root)): digest(path) for path in images},
        'failure': failure,
    }, stream, indent=2)
    stream.write('\n')
if failure or not answer or not isinstance(answer.get('operation_code'), str):
    raise RuntimeError(failure or 'The native production session returned no orbital operation')
print(response['session_id'])
