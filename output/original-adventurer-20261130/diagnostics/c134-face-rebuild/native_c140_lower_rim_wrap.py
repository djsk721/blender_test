from collections import Counter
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
atlas = folder / 'c140-lid-relief-rim-visibility-atlas.json'
summary = folder / 'c140-lid-relief-rim-visibility-summary.json'
gate = folder / 'formal-lid-relief-review/face-gate-report.json'
validation = folder / 'native-c140-lid-relief-validation.json'
inputs = (proof, atlas, summary, gate, validation, base / 'design-spec.md')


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
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'stylized-style', 'sculpting', 'retopology'),
    producer_variant='medium', timeout_sec=320, title='Tarin Vey uncover the lower lid and outer canthus',
)
failure = response_failure(response, model)
recipe = _extract_json(response['text'])
with (folder / 'native-c140-lower-rim-wrap-response.json').open('x') as stream:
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
