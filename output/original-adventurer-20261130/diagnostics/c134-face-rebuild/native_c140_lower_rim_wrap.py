from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json


folder = Path(__file__).resolve().parent
base = folder.parent.parent
root = Path.cwd()
proof = folder / 'saved-c140-lid-relief-validation.json'
atlas = folder / 'c140-lid-relief-rim-visibility-atlas.json'
summary = folder / 'c140-lid-relief-rim-visibility-summary.json'
gate = folder / 'formal-lid-relief-review/face-gate-report.json'
validation = folder / 'native-c140-lid-relief-validation.json'
inputs = [proof, atlas, summary, gate, validation, base / 'design-spec.md']
fairing = sys.argv[1:] == ['--fairing']
assert not sys.argv[1:] or fairing
suffix = '-faired' if fairing else ''


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


saved = read(proof)['saved_foundation']
source = folder / saved['file']
ray_atlas, findings = read(atlas), read(summary)
assert digest(source) == saved['sha256'] == ray_atlas['source_sha256'] == findings['source_sha256']
assert digest(gate) == ray_atlas['formal_face_gate_sha256'] and digest(atlas) == findings['atlas_sha256']
validated, = (v for v in read(validation)['study']['variants'] if v['label'] == 'full')
assert validated['technical_pass'] and saved['comparison_validation_sha256'] == digest(validation)
selected = {('face_front', 'lookdev'), ('face_three_quarter', 'lookdev'), ('orbital_profile', 'clay'),
            ('eyes_three_quarter', 'lookdev'), ('eye_corners', 'clay')}
frames = [r for r in validated['renders'] if (r['view'], r['mode']) in selected]
assert len(frames) == len(selected) and all(digest(Path(r['path'])) == r['sha256'] for r in frames)
images = [Path(r['path']) for r in frames] + [root / 'references/zelda/zelda_face_hair.png']
arcs = ray_atlas['measurements']['eyelid_strip']
coordinates = {}
blockers = {}
for side, rows in arcs.items():
    registry = {v['id']: (int(c), int(r)) for c, row in rows.items() for r,v in row['native_vertices'].items()}
    coordinates[side] = {
        c: [[round(q, 3) for q in row['native_vertices'][str(r)]['world_mm']] for r in range(3,8)]
        for c,row in rows.items() if int(c) in (0, 4, 28, 32, 36, 40, 44, 48, 52, 56, 60)
    }
    blockers[side] = {}
    for view in ('near_quarter', 'side'):
        hits = Counter(
            registry[i] for c in (*range(38, 64), *range(4))
            for triangle in rows[str(c)]['views'][view]['blocking_polygons'].values() for i in triangle if i in registry
        )
        blockers[side][view] = [[c,r,n] for (c,r), n in hits.most_common(16)]
prompt = (
    'Load all assigned native Blender skills. Sculpt original adult Tarin Vey on the exact verified source shown. '
    'Final attachment is a form-quality benchmark. Three fresh reviewers identify a major lower lid and canthal '
    'wrap defect. The ray probe explains why: in the near three-quarter, adjacent R5–R6 skin occludes roughly a '
    'quarter of the lower R6–R7 strip and most of the temporal corner. In profile 0/176 of the sampled lower strip '
    'points per eye are visible because nearer skin blocks the ray, mostly R4–R5 and R5–R6 on the temporal arc. '
    'The eyeball is not blocking those samples. The outer C52–C63 and C0–C3 planes screen the rim, with the effect '
    'running back from R5. The medial far three-quarter is naturally screened by the nose; leave that alone. '
    'Solve the measured occlusion with a shaped transition, not a thicker uniform roll or a global eye change. '
    'Author TWO coherent alternate geometry fields: release makes a smooth shallow setback of the traced blocking '
    'R5/R4 strip, mostly temporal, with an exact R6; wrap combines the setback with a modest outward XZ turn of '
    'the R6 reveal where it actually needs screen area, a restrained leading cap and a softened R3 transition. '
    'For the outer arc use a broad blend to meet the brow without perturbing its arch, and introduce a shallow '
    'anatomical fold only where supported. C0 temporal, C16 upper, C32 nasal, C48 lower, for both eyes. '
    'Expected anatomical scale is about +0.7–1.35 mm posterior at strongest R5, +0.4–1.05 mm at R4, '
    'and only a graded fraction on R3. For wrap, if useful distribute ~0.4–0.7 mm XZ across targeted R6 and less '
    'at neighboring rows, with mild anterior support where appropriate. Do not cut a groove or move the whole '
    'cheek backward. Keep actual closed canthus, fixed lids R7–R12, scar, globe, iris, upper lid away from the '
    'outer canthus, and rest of the mesh. Physical displacement max 2.2 mm, XZ max 0.95 mm, negative Y anterior. '
    'Use smooth angular blending and distinct clipping per side if useful; on near three-quarter improve '
    'the real lower and corner silhouette and in profile avoid turning the lower lid away from the viewer. '
    'Return strict JSON with rationale and operation_code defining plan_tarin_lower_rim_wrap(points, orbits, '
    'blocked, allowed, variant). points map native vertex ID to world Vector in metres, orbits maps side to '
    'ordered rows, and blocked maps side -> integer column -> rail integer -> counts for adjacent near-quarter '
    'and side occlusion combined. allowed is the set of editable IDs (dry R3–R6 on the lower arc and outer '
    'corner). variant is release or wrap. Return (displacements by ID, diagnostics). Use only math/mathutils. '
    'Compact measured coordinate sections R3–R7 in world millimetres and most frequent [column,rail,count] '
    'from blocking polygons follow. The Blender comparison checks visible rim areas and independent original '
    'iris visibility in the actual cameras, no new overlap or intersection. '
    + json.dumps({'rail_xyz_mm': coordinates, 'frequent_blockers': blockers}, separators=(',', ':'))
)
if fairing:
    balanced = folder / 'native-c140-lower-rim-wrap-balanced-validation.json'
    blind = folder / 'native-c140-lower-rim-wrap-balanced-blind-review/independent-review.json'
    inputs += [balanced, blind]
    trial = read(balanced)
    review = read(blind)
    result = _extract_json(review['response']['text'])
    assert trial['source_sha256'] == review['source_sha256'] == saved['sha256']
    assert review['validation_sha256'] == digest(balanced)
    assert review['panels'][result['preferred_candidate']] == 'source'
    witness = next(v for v in trial['study']['variants'] if v['label'] == 'wrap_74')
    assert witness['technical_pass']
    for name in ('orbital_profile_clay.png', 'eyes_three_quarter_clay.png'):
        sheet = blind.parent / name
        assert digest(sheet) == review['submitted_images'][name]
        images.insert(-1, sheet)
    radial = {}
    for c in (40, 44, 48, 50, 52, 54, 56, 58, 60, 62, 0, 2):
        row = arcs['L'][str(c)]['native_vertices']
        rim_y = row['7']['world_mm'][1]
        radial[c] = [
            [round(rim_y - row[str(r)]['world_mm'][1], 3),
             round(witness['offsets_mm'].get(str(row[str(r)]['id']), (0.,0.,0.))[1], 3)]
            for r in (3,4,5,6)
        ]
    prompt = (
        'Load the assigned native Blender skills. Continue the original adult Tarin Vey face. The first five '
        'images show the existing source, then two blind comparison sheets and the final quality benchmark. '
        'In the sheets B is the source, A is the strongest technically safe previous draft, and C is the weaker '
        'draft. A increased near three-quarter visible lower eyelid samples from L134/R129 to 176 on both eyes '
        'and preserved iris coverage. In close clay the reviewer rejected A and C because a narrow doubled line '
        'appeared below the lower lid; the portraits were tied. The strongest triangle bends are between '
        'R5 and R6 at C52–55. Release of blocking skin without turning R6 showed no visibility gain. On the actual '
        'source retain most of A’s successful existing outward R6 XZ turn, and preserve R7 and beyond exactly. '
        'Reduce the abrupt R6-to-R5 depth change that A created and harmonize R4–R3 with this continuity. At C54 '
        'A made R6 about 1.90 mm anterior, R5 0.77, R4 0.84, R3 0.70, a rapid reverse slope. At C56, R6 1.40, '
        'R5 0.40, R4 0.06, R3 -0.10. Do not try more generic setback. Target +0.25–0.48 mm posterior local R5 '
        'instead of +0.8–0.95 mm, avoid R4 sag, and permit a slight R4 lift up to .25 mm if indexed shape supports '
        'a ladder of slopes without a trough. Gradually seat the temporal corner as part of the eyelid. '
        'Retain physical definition of a lower rim and a joined cheek without a second contour. '
        'Author two named distinct trials fair and supported. Use the supplied prior physical displacements as '
        'a measured starting point, keep most of its R6 lateral arc and test two amounts of R5/R4 blending and '
        'R6 anterior cap. Return JSON with rationale and operation_code defining plan_tarin_lower_rim_wrap('
        'points, orbits, blocked, allowed, variant, prior_offsets). EXACT runtime representation: orbits[side] '
        'is RAIL-MAJOR, e.g. orbits["L"][6][54] is the native vertex ID for R6/C54, and each rail has 64 columns. '
        'C0 temporal, C16 up, C32 nasal, C48 lower. points maps native vertex ID to world Vector in metres. '
        'prior_offsets maps native vertex ID to actual A world DISPLACEMENTS in metres, tuple of three floats; '
        'do not treat as coordinates. allowed set of dry R3–R6. variant is fair or supported. Return sparse '
        'displacements and diagnostics. Maximum 2.2mm total and .95mm XZ. Negative Y anterior. Preserve dry and '
        'wet eye contact and avoid collisions. Use math/mathutils only. Actual sample for L across the lower arc '
        'is c to [source lead mm, A dy mm] for rails R3,R4,R5,R6: '
        + json.dumps(radial, separators=(',', ':'))
    )
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'stylized-style', 'sculpting', 'retopology'),
    producer_variant='medium', timeout_sec=320, title='Tarin Vey fair the lower lid into the cheek' if fairing
    else 'Tarin Vey uncover the lower lid and outer canthus',
)
failure = response_failure(response, model)
recipe = _extract_json(response['text'])
with (folder / f'native-c140-lower-rim-wrap{suffix}-response.json').open('x') as stream:
    json.dump({
        'source_file': source.name, 'source_sha256': saved['sha256'],
        'inputs': {str(p.relative_to(base)): digest(p) for p in inputs},
        'images': {str(p.relative_to(root)): digest(p) for p in images},
        'response': response, 'prompt': prompt, 'failure': failure,
    }, stream, indent=2)
    stream.write('\n')
if failure or not recipe or not isinstance(recipe.get('operation_code'), str):
    raise RuntimeError(failure or 'The native producer returned no lower-rim operation')
print(response['session_id'])
