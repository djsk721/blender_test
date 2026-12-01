from hashlib import sha256
import json
from pathlib import Path

base=Path('output/original-adventurer-20261130').resolve()
checkpoint='ckpt_151'
selection=base/'production-02/checkpoints/151_face_candidate_139.blend'
source_sha=sha256(selection.read_bytes()).hexdigest()

def read(name):
    return json.loads((base/name).read_text())

def verified_native(name):
    r=read(name)[checkpoint]
    assert r['sha256']==source_sha
    return r['form']

artifacts=['face-native-c151-scar-even-clearance-study.json','face-native-c151-scar-rebind-preview-study.json',
           'face-native-c151-scar-surface-fit-study.json','face-native-c150-seat-scar-study.json',
           'diagnostics/c150-seat-scar/comparison/independent-scar-comparison.json',
           'face-native-c151-faired-dorsal-shoulder-study.json','diagnostics/c151-faired-dorsal-shoulder-comparison/independent-comparison.json',
           'face-native-c151-neutral-face-baseline-study.json','face-native-c151-ocular-dome-study.json',
           'diagnostics/c151-ocular-dome-comparison/independent-dome-comparison.json']
scar=verified_native(artifacts[0])
assert scar['status']=='PASS' and scar['inverted_triangles']==0
assert scar['body_scar_collision_triangles_before_and_after']==[0,0]
assert not scar['result_surface_contact_clearance']['interior_sample_points_below_skin']
checked_scar=read(artifacts[4])
assert checked_scar['failure'] is None
s=json.loads(checked_scar['provider']['text'])
assert checked_scar['variants'][s['preferred_candidate']]=='short_healed_brow_scar_with_fitted_ends'

tool=verified_native(artifacts[5])
comparison=read(artifacts[6])
assert comparison['failure'] is None
choice=json.loads(comparison['results']['text'])
variant_label=comparison['variants'].get(choice['preferred_candidate'])
if variant_label is None:
    assert choice['meaningfully_improved'] is False
    variant_label='baseline'

body={}
if variant_label!='baseline':
    shape=next(v for v in tool['variants'] if v['label']==variant_label)
    assert not shape['new_nonadjacent_triangle_overlaps']
    assert not any(x['new_deep_mouth_openings'] for x in shape['exact_mouth_lattice'].values())
    assert not shape['edit_quality']['new_inverted'] and not shape['edit_quality']['new_collapsed']
    body=shape['offsets_world_um']
    for panels in comparison['comparison_images'].values():
        selected=next(x for x in panels if x['panel']==choice['preferred_candidate'])
        assert sha256((base/selected['source']).read_bytes()).hexdigest()==selected['sha256']
with (base/'face-native-c151-scar-and-dorsum-controls-preview.json').open('x') as f:
    json.dump({'source_checkpoint':checkpoint,'source_sha256':source_sha,'nose_selection':variant_label,
               'scar_selection':checked_scar['variants'][s['preferred_candidate']],'nose_comparison_meaningfully_improved':choice['meaningfully_improved'],
               'body_control_count':len(body),'scar_control_count':len(scar['verified_offsets_world_um']),
               'SM_BaseBody':body,'SM_Brow_HealedCut_R':scar['verified_offsets_world_um'],
               'diagnostic_hashes':{name:sha256((base/name).read_bytes()).hexdigest() for name in artifacts}},
              f,separators=(',',':'))
    f.write('\n')
print(variant_label,len(body),len(scar['verified_offsets_world_um']))
