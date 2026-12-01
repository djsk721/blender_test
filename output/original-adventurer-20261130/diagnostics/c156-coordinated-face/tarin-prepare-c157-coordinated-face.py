from hashlib import sha256
import json
from pathlib import Path

base=Path('output/original-adventurer-20261130')
source=base/'production-02/checkpoints/156_face_candidate_144.blend'
study=base/'face-native-c156-coordinated-face-study.json'
comparison=base/'diagnostics/c156-coordinated-face-comparison/independent-comparison.json'
review=json.loads(comparison.read_text())
choice=json.loads(review['results']['text'])
assert not review['failure'] and choice['preferred_candidate']=='C'
label=review['variants'][choice['preferred_candidate']]
doc=json.loads(study.read_text())['ckpt_156']
assert sha256(source.read_bytes()).hexdigest()==doc['sha256']==review['source_sha256']
row=next(r for r in doc['form']['variants'] if r['label']==label)
assert doc['form']['original_eye_transform_mesh_and_gaze_preserved']
assert not row['edit_quality']['new_collapsed'] and not row['edit_quality']['new_inverted']
assert not row['new_nonadjacent_triangle_overlaps']
assert not any(v['new_deep_mouth_openings'] for v in row['exact_mouth_lattice'].values())
key='Tarin joined lids and continuous nasal and muzzle planes | C157'
edits=row['offsets_world_um']; assert len(edits)==row['body_controls']==1842
controls=base/'face-native-c156-coordinated-face-production-controls.json'
selection=base/'face-native-c156-coordinated-face-production-selection.json'
transfer={'source_checkpoint':'ckpt_156','source_sha256':doc['sha256'],'selected_study_variant':label,
          'eye_world_matrices':{},'SM_BaseBody':{key:edits}}

def publish(path,payload):
    with path.open('x') as out:
        json.dump(payload,out,separators=(',',':'));out.write('\n')

publish(controls,transfer)
control_sha=sha256(controls.read_bytes()).hexdigest()
publish(selection,{'source_checkpoint':'ckpt_156','source_sha256':doc['sha256'],'native_scope':['SM_BaseBody'],
                   'comparison_session_id':review['results']['session_id'],'candidate_panel':'C','selection':label,
                   'study_sha256':sha256(study.read_bytes()).hexdigest(),'control_sha256':control_sha,
                   'independent_diagnostic_comparison':str(comparison),'independent_findings':choice,
                   'formal_acceptance':'PENDING'})
work=base/'face-native-apply-the-verified-coordinated-lids-bridge-and-muzzle.md'
with work.open('x') as f:
    f.write(f"""# Apply the verified coordinated eyelids and facial planes

Use editable checkpoint `ckpt_156` with SHA-256 `{doc['sha256']}`. The blinded GPT-6.2 Sol comparison preferred the coordinated shallow bridge and joined lids based on the oblique and profile Blender renders. The benchmark supplied broad stylized anatomy guidance. The selected result retained the closed mouth and broad nose, with a more continuous bridge and better lid-to-cheek transition. The comparison still observed a small lower eyelid shelf and a stepped lower lip to chin. Formal visual evaluation will use the inspected saved checkpoint.

Apply all 1,842 selected offsets verbatim to `SM_BaseBody`. Use native OpenCode character-artist, sculpting and retopology skills and Blender MCP. Keep all prior shape keys and strengths, geometry topology and UVs, body and facial materials, both seated eyes, their gaze and geometry, mouth closure, ears, cameras, and lighting. The operation below or a directly equivalent application is required. The independent Blender reopen verifies every stored offset, every fixed mesh, and the previously checked mouth ray lattice.

```python
import json
from hashlib import sha256
from pathlib import Path
from mathutils import Vector

control = Path(bpy.data.filepath).resolve().parents[2] / {controls.name!r}
raw = control.read_bytes()
assert sha256(raw).hexdigest() == {control_sha!r}
measured = json.loads(raw)
body = scene.objects['SM_BaseBody']
name = {key!r}
values = measured['SM_BaseBody'][name]
assert len(values) == 1842 and not measured['eye_world_matrices']
basis = body.data.shape_keys.reference_key
assert body.data.shape_keys.use_relative and name not in body.data.shape_keys.key_blocks
inverse = body.matrix_world.to_3x3().inverted()
local = {{int(i):inverse @ (Vector(v) * 1e-6) for i,v in values.items()}}
key = body.shape_key_add(name=name,from_mix=False)
key.relative_key = basis
for i,vertex in enumerate(key.data):
    vertex.co = basis.data[i].co + local.get(i,Vector())
key.value = 1.0
for i,vertex in enumerate(key.data):
    assert (vertex.co - basis.data[i].co - local.get(i,Vector())).length < 7e-7
bpy.context.view_layer.update()
```

Render all nine fixed views from the actual saved Blend and submit them in three independent GPT-6.2 Sol visual sessions.
""")
prior=Path('/tmp/tarin-run-native-exact-portrait-resume-153.py').read_text()
next=prior.replace('resume-153','resume-154').replace('ckpt_154','ckpt_156')
next=next.replace('Native Blender MCP exact checked facial transfer','Native Blender MCP exact coordinated lids, bridge and muzzle')
next=next.replace('face-native-c154-portrait-production-selection.json',selection.name)
next=next.replace('face-native-apply-the-exact-verified-cheek-and-eye-transfer.md',work.name)
next=next.replace("and 'SM_BaseBody' in native_scope","==['SM_BaseBody']")
p=Path('/tmp/tarin-run-native-coordinated-face-resume-154.py')
compile(next,str(p),'exec');p.write_text(next)
