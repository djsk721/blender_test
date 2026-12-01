from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.reviewer import _extract_json
from blender_orchestration.v3.script_validator import validate_blender_script


root = Path.cwd()
base = root / 'output/original-adventurer-20261130'
directory = Path(__file__).resolve().parent

def read(path):
    return json.loads(path.read_text())

def digest(path):
    return sha256(path.read_bytes()).hexdigest()

def write_json(path, value):
    with path.open('x') as file:
        json.dump(value, file, indent=2)
        file.write('\n')

formal = read(base / 'production-review-continuation-121.json')
candidate = formal['latest_reviewed_face']
assert candidate['checkpoint_id'] == 'ckpt_174' and formal['stages']['face'] == 'FAIL'
source = base / candidate['file']
assert digest(source) == candidate['sha256']
review_path = directory / 'blind-comparison/independent-comparison.json'
review = read(review_path)
decision = _extract_json(review['response']['text'])
assert not review['failure'] and decision['improvement_at_full_head'] is True
validated = read(directory / 'reopened-validation.json')
assert validated['verification']['gate'] == 'PASS'
assert digest(directory / validated['scene_file']) == validated['scene_sha256']
assert validated['review_sha256'] == digest(review_path)
assert validated['source_sha256'] == candidate['sha256']
study = read(directory / 'blender-revision-validation.json')
assert study['source_sha256'] == candidate['sha256']
trial = next(v for v in study['form']['variants'] if v['label'] == validated['selected_variant'])
assert trial['technical_pass'] and len(trial['offsets_world_um']) == validated['verification']['edited_vertices']
key = 'Tarin muzzle and mandibular plane sculpt'
controls = base / 'face-native-c174-lower-face-production-controls.json'
selection = base / 'face-native-c174-lower-face-production-selection.json'
order = base / 'face-native-apply-the-selected-lower-face-scene.md'
assert not controls.exists() and not selection.exists() and not order.exists()
write_json(controls, {'source_checkpoint': candidate['checkpoint_id'], 'source_sha256': candidate['sha256'],
                      'SM_BaseBody': {key: trial['offsets_world_um']}, 'eye_world_matrices': {}})
control_hash = digest(controls)
write_json(selection, {
    'source_checkpoint': candidate['checkpoint_id'], 'source_sha256': candidate['sha256'],
    'native_scope': ['SM_BaseBody'], 'control_sha256': control_hash,
    'selected_editable_candidate_sha256': validated['scene_sha256'],
    'reopened_validation': str((directory / 'reopened-validation.json').relative_to(base)),
    'independent_comparison': str(review_path.relative_to(base)),
    'independent_comparison_session': review['response']['session_id'],
    'review_findings': decision, 'formal_acceptance': 'PENDING',
})
operation = f"""import json
from hashlib import sha256
from pathlib import Path
from mathutils import Vector

control = Path(bpy.data.filepath).resolve().parents[2] / {controls.name!r}
raw = control.read_bytes()
assert sha256(raw).hexdigest() == {control_hash!r}
edit = json.loads(raw)
body = scene.objects['SM_BaseBody']
key_name = {key!r}
offsets = edit['SM_BaseBody'][key_name]
assert len(offsets) == {len(trial['offsets_world_um'])} and not edit['eye_world_matrices']
keys = body.data.shape_keys
basis = keys.reference_key
assert keys.use_relative and key_name not in keys.key_blocks
inverse = body.matrix_world.to_3x3().inverted()
local = {{int(i): inverse @ (Vector(v) * 1e-6) for i, v in offsets.items()}}
key = body.shape_key_add(name=key_name, from_mix=False)
assert key.name == key_name
key.relative_key = basis
for i, vertex in enumerate(key.data):
    vertex.co = basis.data[i].co + local.get(i, Vector())
key.value = 1.0
for i, vertex in enumerate(key.data):
    assert (vertex.co - basis.data[i].co - local.get(i, Vector())).length < 7e-7
bpy.context.view_layer.update()
"""
validation = validate_blender_script(operation)
assert validation.ok, validation
fence = chr(96) * 3
with order.open('x') as file:
    file.write(f"""# Apply the measured Tarin Vey lower-face sculpt

Use the verified C174 scene with SHA-256 {candidate['sha256']}. Replay the independently preferred muzzle-to-cheek and mandibular offsets in a named editable shape key. Preserve the eye transforms, eyelids, mouth aperture, ear and nose design, collar fit, all earlier shape keys, and each other scene object. The selected scene passed an independent Blender reopen and showed a clearer muzzle-to-cheek transition at portrait scale.

Render the nine face-gate camera views and use three fresh native GPT-6.2 Sol reviewer sessions.

{fence}python
{operation}{fence}
""")
print(order)
