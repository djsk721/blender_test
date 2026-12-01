from hashlib import sha256
import json
from pathlib import Path

base=Path('output/original-adventurer-20261130')
source=base/'production-02/checkpoints/134_face_candidate_122.blend'
verified=json.loads((base/'face-native-c134-actual-tarsal-rolls-and-seated-optics-validation.json').read_text())
study=base/'face-native-c134-connected-orbit-structural-study.json'
parts=base/'diagnostics/c161-structural-seed-comparison/structural-design-comparison.json'
comparison=base/'diagnostics/c134-connected-orbit-structural-comparison/independent-comparison.json'
review=json.loads(comparison.read_text())
choice=json.loads(review['results']['text'])
panel=choice['preferred_candidate']
assert not review['failure'] and panel in {'A','C'}
label=review['variants'][panel]
doc=json.loads(study.read_text())['ckpt_134']
assert sha256(source.read_bytes()).hexdigest()==doc['sha256']==review['source_sha256']==verified['candidate_sha256']
assert verified['verification']['gate']=='PASS'
row=next(r for r in doc['form']['variants'] if r['label']==label)
assert doc['form']['original_eye_transform_mesh_and_gaze_preserved']
assert row['fixed_renders'] and row['detail_renders']
assert not row['edit_quality']['new_collapsed'] and not row['edit_quality']['new_inverted']
assert not row['new_nonadjacent_triangle_overlaps'] and not any(v['new_deep_mouth_openings'] for v in row['exact_mouth_lattice'].values())
key='Tarin continuous orbital surround | C162'
edits=row['offsets_world_um']; assert len(edits)==row['body_controls']
controls=base/'face-native-c134-connected-orbit-production-controls.json'
selection=base/'face-native-c134-connected-orbit-production-selection.json'
order=base/'face-native-apply-the-selected-connected-orbital-rebuild.md'
transfer={'source_checkpoint':'ckpt_134','source_sha256':doc['sha256'],'selected_study_variant':label,
          'eye_world_matrices':{},'SM_BaseBody':{key:edits}}

def publish(path,payload):
    with path.open('x') as out:
        json.dump(payload,out,separators=(',',':'));out.write('\n')

publish(controls,transfer)
control_sha=sha256(controls.read_bytes()).hexdigest()
publish(selection,{'source_checkpoint':'ckpt_134','source_sha256':doc['sha256'],'native_scope':['SM_BaseBody'],
                   'comparison_session_id':review['results']['session_id'],'candidate_panel':panel,'selection':label,
                   'study_sha256':sha256(study.read_bytes()).hexdigest(),'structural_seed_comparison_sha256':sha256(parts.read_bytes()).hexdigest(),
                   'control_sha256':control_sha,'independent_diagnostic_comparison':str(comparison),'independent_findings':choice,
                   'body_controls':len(edits),'formal_acceptance':'PENDING','exact_producer_code_checked_before_blender':True})
old_control=base/'face-native-c158-nasal-cheek-production-controls.json'
old_data=json.loads(old_control.read_text())
old_key,old_values=next(iter(old_data['SM_BaseBody'].items()))
old_order=base/'face-native-operator-replay-selected-nasal-cheek-and-lid.md'
body=old_order.read_text().split('```python\n',1)[1].split('```',1)[0].strip()
body=body.replace(old_control.name,controls.name).replace(sha256(old_control.read_bytes()).hexdigest(),control_sha)
body=body.replace(old_key,key).replace(str(len(old_values)),str(len(edits)))
body=body.replace('key.relative_key = basis','assert key.name == name\nkey.relative_key = basis')
with order.open('x') as out:
    out.write(f"""# Apply the independently selected connected face sculpt

Use the editable `ckpt_134` with SHA-256 `{doc['sha256']}`. The combined Blender test passed geometry and closed-mouth checks. The selected comparison retains the original closed-mouth contact line and the character’s established jaw outline. Native OpenCode with GPT-6.2 Sol loads character-artist, sculpting and retopology and returns the exact measured operation. Apply all {len(edits):,} stored offsets in a single editable shape key. Preserve the seated eye objects, current packed eye material, the original skin materials, every prior shape key and the approved non-face meshes, camera and lighting.

```python
{body}
```

The native harness saves the editable source and supplies the nine fixed views to three fresh independent GPT-6.2 Sol reviews.
""")
wrapper=Path('/tmp/tarin-native-v3-exact-nasal-cheek-skill-retry.py').read_text()
wrapper=wrapper.replace(old_order.name,order.name).replace("REPAIR_SOURCE='ckpt_158'","REPAIR_SOURCE='ckpt_134'")
p=Path('/tmp/tarin-native-v3-exact-connected-orbit-transfer.py');compile(wrapper,str(p),'exec');p.write_text(wrapper)
launcher=Path('/tmp/tarin-run-native-nasal-cheek-skill-retry-resume-157.py').read_text()
launcher=launcher.replace('resume-157','resume-160').replace('resume-156.exit','resume-159.exit')
launcher=launcher.replace('tarin-native-v3-exact-nasal-cheek-skill-retry.py',p.name).replace('ckpt_158','ckpt_134')
launcher=launcher.replace('face-native-c158-nasal-cheek-production-selection.json',selection.name).replace(old_order.name,order.name)
launcher=launcher.replace('nasal contour, cheek transition and supported eyelid','connected brow, eyelid and cheek surface on the retained source')
p=Path('/tmp/tarin-run-native-connected-orbit-resume-160.py');compile(launcher,str(p),'exec');p.write_text(launcher)
