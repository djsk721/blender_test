from hashlib import sha256
import json
from pathlib import Path
import sys

base=Path('output/original-adventurer-20261130')
source=base/'production-02/checkpoints/165_face_candidate_153.blend'
source_hash=sha256(source.read_bytes()).hexdigest()
components={}
controls={}
for kind in sys.argv[1:]:
    study=base/f'face-native-c165-{kind}-study.json'
    path=base/'diagnostics'/f'c165-{kind}-comparison'/'independent-comparison.json'
    report=json.loads(study.read_text())['ckpt_165']
    comparison=json.loads(path.read_text())
    assert not comparison['failure'] and report['sha256']==comparison['source_sha256']==source_hash
    chosen=comparison['variants'][json.loads(comparison['results']['text'])['preferred_candidate']]
    if chosen=='saved_checkpoint_165_face':
        continue
    selected=next(v for v in report['form']['variants'] if v['label']==chosen)
    offsets=selected['offsets_world_um']
    assert offsets and not (controls.keys() & offsets.keys())
    assert not selected['new_nonadjacent_triangle_overlaps'] and not selected['edit_quality']['new_inverted']
    assert not any(c['new_deep_mouth_openings'] for c in selected['exact_mouth_lattice'].values())
    components[kind]={'selected':chosen,'study':str(study),'study_sha256':sha256(study.read_bytes()).hexdigest(),
                   'comparison':str(path),'comparison_sha256':sha256(path.read_bytes()).hexdigest(),
                   'comparison_session':comparison['results']['session_id'],'offset_count':len(offsets)}
    controls.update(offsets)
assert len(components)>=2
p=base/'face-native-c165-integrated-face-components.json'
with p.open('x') as f:
    json.dump({'source_sha256':source_hash,'components':components,'disjoint_offsets_world_um':controls},f,indent=2)
    f.write('\n')
src=Path('/tmp/tarin-c165-lip-volume-rebase-blender.py').read_text()
src=src.replace("table['offsets_world_um']","table['disjoint_offsets_world_um']")
src=src.replace('selected_lip_volumes_preserving_new_lid_wrap','selected_integrated_anatomical_face')
src=src.replace("local_views={","local_views={\n    'nose_profile':{'target':[0.,-.084,1.640],'offset':[.312,-.012,.007],'lens':83.},\n    'eyes_far_quarter':{'target':[0.,-.053,1.655],'offset':[-.178,-.231,.008],'lens':78.},")
p=Path('/tmp/tarin-c165-integrated-face-blender.py');compile(src,str(p),'exec');p.write_text(src)
src=Path('/tmp/tarin-native-c165-lip-volume-rebase.py').read_text().replace('lip-volume-rebase','integrated-face').replace('verify_selected_lip_volume_together_with_native_eyelid_sculpt','verify_combined_selected_anatomical_forms_on_the_saved_face')
src=src.replace('face-native-c165-integrated-face-input.json','face-native-c165-integrated-face-components.json')
p=Path('/tmp/tarin-native-c165-integrated-face.py');compile(src,str(p),'exec');p.write_text(src)
src=Path('/tmp/tarin-compare-c165-lip-volume-rebase.py').read_text().replace('lip-volume-rebase','integrated-face').replace('selected_lip_volumes_preserving_new_lid_wrap','selected_integrated_anatomical_face')
a=src.index('view_modes=');b=src.index('source=base',a)
src=src[:a]+'''view_modes=[('face_front','lookdev'),('face_side','clay'),('face_three_quarter','lookdev'),
            ('face_three_quarter','clay'),('muzzle_three_quarter','clay'),('eyes_far_quarter','clay'),('nose_profile','clay')]
specific=('Compare these actual paired renders for an overall improvement at head scale. Examine how the lip roll, '
          'nasal bridge-to-tip separation and the near nose-side lid join work together. The original character identity, '
          'open amber gaze, relaxed sealed mouth, broad nasal base, and tapered jaw should remain coherent. Report any '
          'new crease, notch, angular nose shelf, or eye pinching.')
'''+src[b:]
p=Path('/tmp/tarin-compare-c165-integrated-face.py');compile(src,str(p),'exec');p.write_text(src)
