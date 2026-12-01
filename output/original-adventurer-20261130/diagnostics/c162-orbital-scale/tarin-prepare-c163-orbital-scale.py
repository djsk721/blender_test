from hashlib import sha256
import json
from pathlib import Path

base=Path('output/original-adventurer-20261130')
source=base/'production-02/checkpoints/162_face_candidate_150.blend'
verified=json.loads((base/'face-native-c162-actual-connected-orbit-validation.json').read_text())
study=base/'face-native-c162-orbital-scale-study.json'
comparison=base/'diagnostics/c162-orbital-scale-comparison/independent-comparison.json'
review=json.loads(comparison.read_text())
choice=json.loads(review['results']['text'])
panel=choice['preferred_candidate']
assert not review['failure'] and panel in {'A','C'}
label=review['variants'][panel]
doc=json.loads(study.read_text())['ckpt_162']
assert sha256(source.read_bytes()).hexdigest()==doc['sha256']==review['source_sha256']==verified['candidate_sha256']
assert verified['verification']['gate']=='PASS' and doc['form']['original_eye_meshes_centers_and_gaze_directions_preserved']
row=next(r for r in doc['form']['variants'] if r['label']==label)
assert row['fixed_renders'] and row['detail_renders']
assert not row['edit_quality']['new_collapsed'] and not row['edit_quality']['new_inverted']
assert not row['new_nonadjacent_triangle_overlaps'] and not any(v['new_deep_mouth_openings'] for v in row['exact_mouth_lattice'].values())
for side in ('L','R'):
    assert row['eye_visibility_ratios'][f'{side}/face_three_quarter']>=.94
    assert row['eye_visibility_ratios'][f'{side}/face_far_three_quarter']>=.94
key='Tarin stylized orbital volume and lid wrap | C163'
edits=row['offsets_world_um']; assert len(edits)==row['body_controls']
expected_eye_scale=row['world_eye_scales']
assert 1.04<expected_eye_scale<1.12
matrix={'SM_Eye_Seated_'+side:m for side,m in row['eye_world_matrices'].items()}
assert len(matrix)==2
controls=base/'face-native-c162-orbital-scale-production-controls.json'
selection=base/'face-native-c162-orbital-scale-production-selection.json'
order=base/'face-native-apply-selected-orbital-scale-and-wrap.md'
transfer={'source_checkpoint':'ckpt_162','source_sha256':doc['sha256'],'selected_study_variant':label,
          'world_eye_scales':expected_eye_scale,'eye_world_matrices':matrix,'SM_BaseBody':{key:edits}}

def publish(path,payload):
    with path.open('x') as out:
        json.dump(payload,out,separators=(',',':'));out.write('\n')

publish(controls,transfer)
control_sha=sha256(controls.read_bytes()).hexdigest()
native_scope=['SM_BaseBody','SM_Eye_Seated_L','SM_Eye_Seated_R']
publish(selection,{'source_checkpoint':'ckpt_162','source_sha256':doc['sha256'],'native_scope':native_scope,
                   'comparison_session_id':review['results']['session_id'],'candidate_panel':panel,'selection':label,
                   'study_sha256':sha256(study.read_bytes()).hexdigest(),'control_sha256':control_sha,
                   'independent_diagnostic_comparison':str(comparison),'independent_findings':choice,
                   'body_controls':len(edits),'world_eye_scales':expected_eye_scale,'formal_acceptance':'PENDING',
                   'exact_producer_code_checked_before_blender':True})
with order.open('x') as out:
    out.write(f"""# Apply the independently selected orbital scale and eyelid wrap

Use the editable `ckpt_162` with SHA-256 `{doc['sha256']}`. The unchanged eye meshes are uniformly scaled in world space around their measured centers with the same gaze. The connected eyelid surface uses the {len(edits):,} checked controls. The native OpenCode operator loads character-artist, sculpting and retopology first, then returns the pinned Blender operation. Preserve original eye geometry, UVs and materials, scar, face topology, mouth contact, history, all other objects, cameras and lighting.

```python
import json
from hashlib import sha256
from pathlib import Path
from mathutils import Matrix, Vector

control = Path(bpy.data.filepath).resolve().parents[2] / {controls.name!r}
raw = control.read_bytes()
assert sha256(raw).hexdigest() == {control_sha!r}
d = json.loads(raw)
body = scene.objects['SM_BaseBody']
name = {key!r}
values = d['SM_BaseBody'][name]
assert len(values) == {len(edits)}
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
seated = d['eye_world_matrices']
assert set(seated) == {{'SM_Eye_Seated_L','SM_Eye_Seated_R'}}
for obj_name, matrix in seated.items():
    scene.objects[obj_name].matrix_world = Matrix(matrix)
bpy.context.view_layer.update()
for obj_name,matrix in seated.items():
    actual = scene.objects[obj_name].matrix_world
    assert max(abs(a-b) for row1,row2 in zip(actual,matrix) for a,b in zip(row1,row2)) < 1e-7
```

The current native Blender workflow saves the checkpoint and sends its nine fixed views to three fresh independent GPT-6.2 Sol sessions.
""")
old_order='face-native-operator-replay-selected-nasal-cheek-and-lid.md'
wrapper=Path('/tmp/tarin-native-v3-exact-nasal-cheek-skill-retry.py').read_text()
wrapper=wrapper.replace(old_order,order.name).replace("REPAIR_SOURCE='ckpt_158'","REPAIR_SOURCE='ckpt_162'")
p=Path('/tmp/tarin-native-v3-exact-orbital-scale-transfer.py');compile(wrapper,str(p),'exec');p.write_text(wrapper)
launcher=Path('/tmp/tarin-run-native-nasal-cheek-skill-retry-resume-157.py').read_text()
launcher=launcher.replace('resume-157','resume-161').replace('resume-156.exit','resume-160.exit')
launcher=launcher.replace('tarin-native-v3-exact-nasal-cheek-skill-retry.py',p.name).replace('ckpt_158','ckpt_162')
launcher=launcher.replace('face-native-c158-nasal-cheek-production-selection.json',selection.name).replace(old_order,order.name)
launcher=launcher.replace('nasal contour, cheek transition and supported eyelid','the independently selected eye scale and connected lid wrap')
launcher=launcher.replace("==['SM_BaseBody']","==['SM_BaseBody','SM_Eye_Seated_L','SM_Eye_Seated_R']")
p=Path('/tmp/tarin-run-native-orbital-scale-resume-161.py');compile(launcher,str(p),'exec');p.write_text(launcher)
