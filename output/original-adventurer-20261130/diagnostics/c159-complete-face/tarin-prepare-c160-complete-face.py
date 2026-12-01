from hashlib import sha256
import json
from pathlib import Path

base=Path('output/original-adventurer-20261130')
source=base/'production-02/checkpoints/159_face_candidate_147.blend'
study_path=base/'face-native-c159-complete-face-study.json'
component_path=base/'face-native-c159-complete-face-selected-components.json'
comparison=base/'diagnostics/c159-complete-face-comparison/independent-comparison.json'
proof=json.loads((base/'face-native-c159-actual-nasal-cheek-validation.json').read_text())
report=json.loads(comparison.read_text())
ranks=json.loads(report['results']['text'])
panel=ranks['preferred_candidate']
assert not report['failure'] and panel in {'A','C'}
label=report['variants'][panel]
record=json.loads(study_path.read_text())['ckpt_159']
parts=json.loads(component_path.read_text())
src=sha256(source.read_bytes()).hexdigest()
assert src==proof['candidate_sha256']==record['sha256']==parts['source_sha256']==report['source_sha256']
assert proof['verification']['gate']=='PASS'
row=next(item for item in record['form']['variants'] if item['label']==label)
assert row['calibrated_eye_material'] and row['fixed_renders'] and row['detail_renders']
assert not row['edit_quality']['new_inverted'] and not row['edit_quality']['new_collapsed']
assert not row['new_nonadjacent_triangle_overlaps']
assert not any(v['new_deep_mouth_openings'] for v in row['exact_mouth_lattice'].values())
for side in ('L','R'):
    assert row['eye_visibility_ratios'][f'{side}/face_three_quarter']>.83
    assert row['eye_visibility_ratios'][f'{side}/face_far_three_quarter']>.83
edits=row['offsets_world_um']
assert len(edits)==row['body_controls']
key='Tarin integrated facial planes and eyelids | C160'
controls=base/'face-native-c159-composite-eye-production-controls.json'
selection=base/'face-native-c159-composite-eye-production-selection.json'
order=base/'face-native-apply-the-exact-composite-eyelid-and-material.md'
material=dict(parts['material'])
material['packed_png']=str(Path(material['packed_png']).relative_to(base.resolve()))
transfer={'source_checkpoint':'ckpt_159','source_sha256':src,'selected_study_variant':label,'eye_world_matrices':{},
          'eye_material_targets':['SM_Eye_Seated_L','SM_Eye_Seated_R'],'eye_material':material,'SM_BaseBody':{key:edits}}

def publish(path,payload):
    with path.open('x') as out:
        json.dump(payload,out,separators=(',',':'));out.write('\n')

publish(controls,transfer)
control_sha=sha256(controls.read_bytes()).hexdigest()
publish(selection,{'source_checkpoint':'ckpt_159','source_sha256':src,'native_scope':['SM_BaseBody','SM_Eye_Seated_L','SM_Eye_Seated_R'],
    'comparison_session_id':report['results']['session_id'],'candidate_panel':panel,'selection':label,
    'study_sha256':sha256(study_path.read_bytes()).hexdigest(),'component_sha256':sha256(component_path.read_bytes()).hexdigest(),
    'control_sha256':control_sha,'independent_diagnostic_comparison':str(comparison),'independent_findings':ranks,
    'body_controls':len(edits),'formal_acceptance':'PENDING','exact_producer_code_checked_before_blender':True})
with order.open('x') as out:
    out.write(f"""# Apply the independently selected integrated eyelid and eye material correction

Use the editable `ckpt_159` with SHA-256 `{src}`. Native OpenCode with GPT-6.2 Sol loads character-artist, sculpting and retopology before returning the exact Blender script. The script uses the {len(edits):,} stored geometric edits and applies the independently selected cheek shape, muted eye whites and softer catchlight to the two seated eyes. Keep all original eye geometry, eyes’ pose, face topology, closed seam, all previous shape keys, lighting, cameras, and all other objects and materials. The texture is a Blender-generated packed PNG from the current run and is identified by two verification hashes.

```python
import json
from array import array
from hashlib import sha256
from pathlib import Path
from mathutils import Vector

workspace = Path(bpy.data.filepath).resolve().parents[2]
raw = (workspace / {controls.name!r}).read_bytes()
assert sha256(raw).hexdigest() == {control_sha!r}
d = json.loads(raw)
body = scene.objects['SM_BaseBody']
name = {key!r}
values = d['SM_BaseBody'][name]
assert len(values) == {len(edits)} and not d['eye_world_matrices']
basis = body.data.shape_keys.reference_key
assert body.data.shape_keys.use_relative and name not in body.data.shape_keys.key_blocks
inverse = body.matrix_world.to_3x3().inverted()
local = {{int(i):inverse @ (Vector(v) * 1e-6) for i,v in values.items()}}
key = body.shape_key_add(name=name,from_mix=False)
assert key.name == name
key.relative_key = basis
for i,vertex in enumerate(key.data):
    vertex.co = basis.data[i].co + local.get(i,Vector())
key.value = 1.0
for i,vertex in enumerate(key.data):
    assert (vertex.co - basis.data[i].co - local.get(i,Vector())).length < 7e-7
optics = d['eye_material']
png = workspace / optics['packed_png']
encoded = png.read_bytes()
assert sha256(encoded).hexdigest() == optics['png_sha256']
texture = bpy.data.images.load(str(png),check_existing=False)
texture.colorspace_settings.name = 'sRGB'
texture.pack()
assert texture.packed_file.data == encoded
pixels = array('f',[0.]) * len(texture.pixels)
texture.pixels.foreach_get(pixels)
assert sha256(pixels.tobytes()).hexdigest() == optics['pixel_sha256']
slots = [scene.objects[eye].material_slots[0] for eye in d['eye_material_targets']]
base_eye = slots[0].material
assert all(s.material == base_eye for s in slots)
copy = base_eye.copy()
copy.name = 'Tarin amber eye enamel with muted ivory'
shader = next(n for n in copy.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
shader.inputs['Base Color'].links[0].from_node.image = texture
shader.inputs['Roughness'].default_value = optics['roughness']
shader.inputs['Specular IOR Level'].default_value = optics['specular_IOR_level']
for slot in slots:
    slot.link = 'OBJECT'
    slot.material = copy
bpy.context.view_layer.update()
```

The existing Blender MCP production workflow saves the edited scene and supplies all nine fixed render views to three fresh independent GPT-6.2 Sol sessions.
""")
old_order='face-native-operator-replay-selected-nasal-cheek-and-lid.md'
wrapper=Path('/tmp/tarin-native-v3-exact-nasal-cheek-skill-retry.py').read_text()
wrapper=wrapper.replace(old_order,order.name).replace("REPAIR_SOURCE='ckpt_158'","REPAIR_SOURCE='ckpt_159'")
p=Path('/tmp/tarin-native-v3-exact-composite-eye-transfer.py');compile(wrapper,str(p),'exec');p.write_text(wrapper)
launcher=Path('/tmp/tarin-run-native-nasal-cheek-skill-retry-resume-157.py').read_text()
launcher=launcher.replace('resume-157','resume-158').replace('resume-156.exit','resume-157.exit')
launcher=launcher.replace('tarin-native-v3-exact-nasal-cheek-skill-retry.py',p.name).replace('ckpt_158','ckpt_159')
launcher=launcher.replace('face-native-c158-nasal-cheek-production-selection.json',selection.name).replace(old_order,order.name)
launcher=launcher.replace('nasal contour, cheek transition and supported eyelid','continuous lids, rounded corners and the packed muted eye material')
launcher=launcher.replace("==['SM_BaseBody']","==['SM_BaseBody','SM_Eye_Seated_L','SM_Eye_Seated_R']")
p=Path('/tmp/tarin-run-native-composite-eye-resume-158.py');compile(launcher,str(p),'exec');p.write_text(launcher)
