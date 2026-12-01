from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.reviewer import _extract_json
from blender_orchestration.v3.script_validator import validate_blender_script

root = Path.cwd()
base = root / 'output/original-adventurer-20261130'
diagnostics = base / 'diagnostics'
contour = diagnostics / 'c173-orbital-contour'
stitch = diagnostics / 'c173-tangent-stitch-repair'
broad = diagnostics / 'c173-brow-malar-contact'

def read(path):
    return json.loads(path.read_text())

def digest(path):
    return sha256(path.read_bytes()).hexdigest()

def dump_once(path, value):
    with path.open('x') as file:
        json.dump(value, file, indent=2)
        file.write('\n')

formal = read(base / 'production-review-continuation-120.json')
candidate = formal['latest_reviewed_face']
assert candidate['checkpoint_id'] == 'ckpt_173'
source_hash = candidate['sha256']
source = base / candidate['file']
assert digest(source) == source_hash
broad_comparison_path = broad / 'blind-comparison/independent-comparison.json'
broad_comparison = read(broad_comparison_path)
answer = _extract_json(broad_comparison['response']['text'])
assert not broad_comparison['failure'] and answer['improvement_at_full_head'] is True
verified = read(broad / 'reopened-validation.json')
assert verified['verification']['gate'] == 'PASS'
assert digest(broad / verified['scene_file']) == verified['scene_sha256']
assert verified['review_sha256'] == digest(broad_comparison_path)
stitch_report = read(stitch / 'reopened-validation.json')
assert stitch_report['source_sha256'] == source_hash
assert digest(stitch / stitch_report['scene_file']) == stitch_report['scene_sha256']
contour_report = read(contour / 'reopened-validation.json')
assert contour_report['source_sha256'] == stitch_report['scene_sha256']
assert verified['source_sha256'] == contour_report['scene_sha256']
assert digest(contour / contour_report['scene_file']) == contour_report['scene_sha256']
stitch_form = read(base / 'face-native-c173-tangent-stitch-repair-study.json')['ckpt_173']['form']
contour_form = read(contour / 'blender-revision-validation.json')['form']
broad_form = read(broad / 'blender-revision-validation.json')['form']
studies = (
    ('Tarin orbital stitch fan repair', stitch_report, stitch_form),
    ('Tarin dry eyelid and cheek contour', contour_report, contour_form),
    ('Tarin connected brow and cheekbone', verified, broad_form),
)
controls = {}
for key_name, report, form in studies:
    row = next(v for v in form['variants'] if v['label'] == report['selected_variant'])
    assert row['technical_pass'] and row['offsets_world_um']
    assert len(row['offsets_world_um']) == report['verification']['edited_vertices']
    controls[key_name] = row['offsets_world_um']
controls_file = base / 'face-native-c173-brow-malar-production-controls.json'
selection_file = base / 'face-native-c173-brow-malar-production-selection.json'
order_filename = 'face-native-apply-the-selected-brow-malar-scene.md'
order_file = base / order_filename
dump_once(controls_file, {'source_checkpoint': 'ckpt_173', 'source_sha256': source_hash,
                         'SM_BaseBody': controls, 'eye_world_matrices': {}})
control_hash = digest(controls_file)
dump_once(selection_file, {
    'source_checkpoint': 'ckpt_173', 'source_sha256': source_hash,
    'native_scope': ['SM_BaseBody'], 'control_sha256': control_hash,
    'selected_editable_candidate_sha256': verified['scene_sha256'],
    'reopened_validation': str((broad / 'reopened-validation.json').relative_to(base)),
    'independent_comparison': str(broad_comparison_path.relative_to(base)),
    'independent_comparison_session': broad_comparison['response']['session_id'],
    'review_findings': answer, 'formal_acceptance': 'PENDING',
})
operation = f"""import json
from hashlib import sha256
from pathlib import Path
from mathutils import Vector

control = Path(bpy.data.filepath).resolve().parents[2] / {controls_file.name!r}
raw = control.read_bytes()
assert sha256(raw).hexdigest() == {control_hash!r}
measured = json.loads(raw)
body = scene.objects['SM_BaseBody']
keys = body.data.shape_keys
basis = keys.reference_key
inverse = body.matrix_world.to_3x3().inverted()
assert keys.use_relative and not measured['eye_world_matrices']
assert len(measured['SM_BaseBody']) == 3
for name, values in measured['SM_BaseBody'].items():
    assert values and name not in keys.key_blocks
    local = {{int(i): inverse @ (Vector(v) * 1e-6) for i, v in values.items()}}
    key = body.shape_key_add(name=name, from_mix=False)
    assert key.name == name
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
with order_file.open('x') as file:
    file.write(f"""# Apply the selected Tarin Vey brow and cheekbone sculpt

Use editable ckpt_173 with SHA-256 {source_hash}. Replay the verified orbital stitches, dry eyelid contour, and connected brow and cheekbone in that order as three separately editable shape keys. Preserve both globes, the scar, neutral mouth closure, stored weights, the existing shape keys, and all other scene objects. The independently viewed portrait improved at full-head scale and the chosen scene passed an independent Blender reopen.

Render the standard face gate camera set and submit it to three fresh native GPT-6.2 Sol reviewers.

{fence}python
{operation}{fence}
""")
wrapper_template = Path('/tmp/tarin-native-v3-exact-face-foundation-transfer.py')
wrapper_path = Path('/tmp/tarin-native-v3-brow-malar-transfer.py')
wrapper = wrapper_template.read_text().replace('face-native-apply-the-selected-face-foundation.md', order_filename)
wrapper = wrapper.replace("REPAIR_SOURCE='ckpt_171'", "REPAIR_SOURCE='ckpt_173'")
wrapper = wrapper.replace("character-artist, sculpting, and retopology", "character-artist, stylized-style, sculpting, and retopology")
wrapper = wrapper.replace("All three native tool receipts", "All four native tool receipts")
wrapper = wrapper.replace("[*STAGE_SKILLS['face'],'retopology']", "[*STAGE_SKILLS['face'],'retopology','stylized-style']")
compile(wrapper, str(wrapper_path), 'exec')
with wrapper_path.open('x') as file:
    file.write(wrapper)
launcher_template = Path('/tmp/tarin-run-native-face-foundation-resume-171.py')
launcher_path = Path('/tmp/tarin-run-native-brow-malar-resume-172.py')
launcher = launcher_template.read_text()
launcher = launcher.replace("stem=base/'production-02-resume-171'", "stem=base/'production-02-resume-172'")
launcher = launcher.replace("base/'production-02-resume-170.exit'", "base/'production-02-resume-171.exit'")
launcher = launcher.replace('face-native-c171-foundation-reintegration-production-selection.json', selection_file.name)
launcher = launcher.replace('tarin-native-v3-exact-face-foundation-transfer.py', wrapper_path.name)
launcher = launcher.replace('face-native-apply-the-selected-face-foundation.md', order_filename)
launcher = launcher.replace('ckpt_171', 'ckpt_173')
launcher = launcher.replace('verified brow, nasal root, cheek, and side jaw', 'verified eyelids, brow, and cheekbone')
compile(launcher, str(launcher_path), 'exec')
with launcher_path.open('x') as file:
    file.write(launcher)
print(launcher_path)
