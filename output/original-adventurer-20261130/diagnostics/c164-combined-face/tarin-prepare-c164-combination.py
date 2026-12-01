from hashlib import sha256
import json
from pathlib import Path

base=Path('output/original-adventurer-20261130')
sources=('tarsal-lid-roll','lateral-face')
all_controls={}
selection={}
for kind in sources:
    evidence=base/'diagnostics'/f'c164-{kind}-comparison'/'independent-comparison.json'
    study=base/f'face-native-c164-{kind}-study.json'
    proof=json.loads(evidence.read_text())
    assert not proof['failure']
    picked=proof['variants'][json.loads(proof['results']['text'])['preferred_candidate']]
    row=next(r for r in json.loads(study.read_text())['ckpt_164']['form']['variants'] if r['label']==picked)
    offsets=row['offsets_world_um']
    assert offsets
    assert not row['edit_quality']['new_collapsed'] and not row['edit_quality']['new_inverted']
    assert not row['new_nonadjacent_triangle_overlaps'] and not any(v['new_deep_mouth_openings'] for v in row['exact_mouth_lattice'].values())
    assert not set(all_controls)&set(offsets)
    all_controls.update(offsets)
    selection[kind]={'selected':picked,'study':str(study),'study_sha256':sha256(study.read_bytes()).hexdigest(),
                     'comparison':str(evidence),'comparison_sha256':sha256(evidence.read_bytes()).hexdigest(),
                     'diagnostic_session':proof['results']['session_id'],'control_count':len(offsets)}
provenance=base/'face-native-c164-joint-study-components.json'
with provenance.open('x') as f:
    json.dump({'independently_chosen_disjoint_components':selection,'controls':all_controls},f,indent=2);f.write('\n')
s=Path('/tmp/tarin-c164-tarsal-lid-roll-blender.py').read_text()
a=s.index('def draft('); b=s.index('def triangle_quality(',a)
s=s[:a]+f'''def draft(enabled,*unused):
    if not enabled:
        return {{}}
    exact=json.loads(Path({str(provenance.resolve())!r}).read_text())['controls']
    return {{int(i):Vector(q)*1e-6 for i,q in exact.items()}}

'''+s[b:]
a=s.index("        ('rounded_tarsal_lid_roll'")
b=s.index(':\n        moves',a)
s=s[:a]+"        ('selected_eyelid_and_transverse_cheek',1.,0.,0.,0.))"+s[b:]
p=Path('/tmp/tarin-c164-combined-face-blender.py');compile(s,str(p),'exec');p.write_text(s)
s=Path('/tmp/tarin-native-c164-tarsal-lid-roll.py').read_text().replace('tarsal-lid-roll','combined-face')
p=Path('/tmp/tarin-native-c164-combined-face.py');compile(s,str(p),'exec');p.write_text(s)
s=Path('/tmp/tarin-compare-c164-tarsal-lid-roll.py').read_text()
a=s.index("kind='tarsal-lid-roll'");b=s.index('source=base',a)
s=s[:a]+'''kind='combined-face'
choices={'A':'saved_checkpoint_164_face','B':'selected_eyelid_and_transverse_cheek'}
view_modes=[('face_front','lookdev'),('face_three_quarter','lookdev'),('face_three_quarter','clay'),
            ('face_side','clay'),('eyes_far_quarter','clay'),('muzzle_three_quarter','clay')]
specific=('Compare the full-head expression, tapered square jaw, malar plane, and eye integration as a whole. '
          'Verify that the preferred candidate shows cleaner cheek and eye forms together without prominent bags, '
          'hard creases, strained eyes or a new pinch in the neutral lips. Say where the improvement is visible at head scale.')
'''+s[b:]
s=s.replace("assert 'B' in choices and len(choices)>=2","assert set(choices)=={'A','B'}")
s=s.replace('tile=600,cols=3','tile=600,cols=2')
p=Path('/tmp/tarin-compare-c164-combined-face.py');compile(s,str(p),'exec');p.write_text(s)
