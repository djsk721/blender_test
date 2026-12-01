from hashlib import sha256
import json
from pathlib import Path

root=Path('output/original-adventurer-20261130').resolve()
seed='ckpt_154'
blend=root/'production-02/checkpoints/154_face_candidate_142.blend'
digest=sha256(blend.read_bytes()).hexdigest()
choices={}
files={}
records={}
edits={}
matrices={}
inset=0.
for kind in ('seated-optic-depth','cheek-jaw-transition'):
    a=root/f'face-native-c154-{kind}-study.json'
    b=root/f'diagnostics/c154-{kind}-comparison/independent-comparison.json'
    assumed=json.loads(a.read_text())[seed]
    report=json.loads(b.read_text())
    assert report['failure'] is None and report['source_sha256']==assumed['sha256']==digest
    parsed=json.loads(report['results']['text'])
    label=report['variants'].get(parsed['preferred_candidate'])
    for f in (a,b):files[f.relative_to(root).as_posix()]=sha256(f.read_bytes()).hexdigest()
    records[kind]={'session':report['results']['session_id'],'preferred':label or parsed['preferred_candidate'],
                   'meaningfully_improved':parsed['meaningfully_improved']}
    if label in (None,'original','saved_face_without_cheek_taper'):continue
    variant=next(v for v in assumed['form']['variants'] if v['label']==label)
    assert not variant['new_nonadjacent_triangle_overlaps']
    assert not variant['edit_quality']['new_collapsed'] and not variant['edit_quality']['new_inverted']
    assert not any(d['new_deep_mouth_openings'] for d in variant['exact_mouth_lattice'].values())
    assert not edits.keys()&variant['offsets_world_um'].keys()
    edits.update(variant['offsets_world_um'])
    choices[kind]=label
    for panels in report['comparison_images'].values():
        chosen=next(p for p in panels if p['panel']==parsed['preferred_candidate'])
        assert sha256((root/chosen['source']).read_bytes()).hexdigest()==chosen['sha256']
    if kind=='seated-optic-depth':
        depth=variant['optical_local_translation_mm']
        matrices={f'SM_Eye_Seated_{key}':rows for key,rows in variant['optical_world_matrices'].items()}
        inset=depth
assert edits,records
out=root/'face-native-c154-portrait-controls-preview.json'
with out.open('x') as f:
    json.dump({'source_checkpoint':seed,'source_sha256':digest,'choices':choices,'diagnostic_sessions':records,
               'body_offsets_world_um':edits,'eye_world_matrices':matrices,'optical_depth_mm':inset,
               'artifact_sha256':files},f,separators=(',',':'))
    f.write('\n')
print(choices,len(edits),inset)
