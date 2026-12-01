from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import json

base=Path('output/original-adventurer-20261130')
run=base/'production-02'
source=run/'checkpoints/171_face_candidate_159.blend'
registered=json.loads((run/'checkpoints/registry.json').read_text())
ledger=json.loads((run/'production_state.json').read_text())
unit=next(row for row in registered['entries'] if row['checkpoint_id']=='ckpt_171')
identifier=sha256(source.read_bytes()).hexdigest()
assert sha256(Path(unit['path']).read_bytes()).hexdigest()==identifier==unit['sha256']
formal=json.loads((base/'production-review-continuation-119.json').read_text())
stages={k:v['status'] for k,v in ledger['ledger']['stages'].items()}
assert stages==formal['stages']
read=lambda path:json.loads(path.read_text())
def report(name):
    entry=read(base/f'face-native-c171-{name}-study.json')['ckpt_171']
    assert entry['sha256']==identifier
    return entry['form']
def review(name):
    path=base/f'diagnostics/c171-{name}-comparison/independent-comparison.json'
    doc=read(path)
    assert doc['source_sha256']==identifier and not doc['failure'] and doc['diagnostic_only']
    data=json.loads(doc['results']['text'])
    assert doc['results']['effective_model_id']=='openai/gpt-6.2-sol'
    winner=data['preferred_candidate']
    selection=doc['variants'].get(winner) if isinstance(winner,str) else None
    return {'file':str(path.relative_to(base)),'session_id':doc['results']['session_id'],
            'preferred_diagnostic':selection,'preference':winner,
            'remaining_defect':data['remaining_defect'],'visibly_meaningful_difference':data['visibly_meaningful_difference']}
density=report('midface-surface-resolution')
topology=report('nasal-patch-support-verified')
midface=report('midface-assembly-conditioned')
profile=report('profile-transitions-on-two-cages')
studies=[
    {'purpose':'local nasal topology support','result':'DIAGNOSTIC',
     'file':'face-native-c171-nasal-patch-support-verified-study.json',
     'native_edge_splits':topology['source_native_edges_split'],
     'variants':[{k:r[k] for k in ('mode','technical_pass','inserted_vertices','protected_vertices',
                                  'packed_key_count','mouth_aperture_unchanged','max_original_position_delta_mm')} for r in topology['variants']],
     'independent':review('nasal-patch-support-verified')},
    {'purpose':'coordinated lower eyelid support, cheek, nose, muzzle and chin sculpt','result':'SOURCE_PREFERRED',
     'file':'face-native-c171-midface-assembly-conditioned-study.json',
     'native_author_session_id':midface['model_author_session'],
     'variants':[{'name':row['label'],'changed_vertices':row['body_controls'],'validation':row['technical_pass'],
                  'oral_aperture_mm2':{view:value['area_mm2'] for view,value in row['absolute_oral_aperture'].items()}}
                 for row in midface['variants']],
     'independent':review('midface-assembly-conditioned')},
    {'purpose':'profile corrections on the existing mesh and a locally refined nose mesh','result':'DIAGNOSTIC',
     'file':'face-native-c171-profile-transitions-on-two-cages-study.json',
     'native_author_session_id':profile['native_author_session'],
     'variants':[{k:r[k] for k in ('label','technical_pass','vertex_count','face_count','profile_edited_vertices',
                                  'absolute_oral_aperture_mm2')} for r in profile['variants']],
     'independent':review('profile-transitions-on-two-cages')},
]
sessions=[row['independent']['session_id'] for row in studies]
assert len(set(sessions))==len(sessions)
assert not set(sessions)&{row['native_author_session_id'] for row in studies if 'native_author_session_id' in row}
record={'recorded_utc':datetime.now(timezone.utc).isoformat(),
        'working_source_checkpoint':'ckpt_171','working_source':str(source.relative_to(base)),'source_sha256':identifier,
        'formally_reviewed_head':formal['latest_reviewed_face'],'best_reviewed_head':formal['retained_reviewed_face'],
        'stages':stages,'approved_release':formal['approved_release'],
        'surface_measurements':{'file':'face-native-c171-midface-surface-resolution-study.json',
                                 'native_tip_and_supratip':density['actual_native_visible_face_resolution']['tip_core_and_supratip']},
        'completed_blender_studies':studies}
editable=base/'diagnostics/c171-profile-refinement-editable/Tarin_Vey_profile_refinement.blend'
reopened=read(base/'face-native-c171-profile-refinement-editable-validation.json')
evidence=reopened['verification']
assert reopened['registered_source']==identifier and evidence['source_sha256']==sha256(editable.read_bytes()).hexdigest()
assert evidence['actual_reopened_vertex_count']==13270 and evidence['retained_shape_key_count']==62
record['editable_profile_study']={'file':str(editable.relative_to(base)),'sha256':evidence['source_sha256'],
                                  'role':'diagnostic study','registered_for_formal_review':False,
                                  'independent_reopen_validation':'face-native-c171-profile-refinement-editable-validation.json',
                                  'previous_shape_keys_preserved':evidence['retained_shape_key_count'],
                                  'actual_vertex_count':evidence['actual_reopened_vertex_count']}
path=base/'production-diagnostic-continuation-c171-profile.json'
with path.open('x') as f:
    json.dump(record,f,indent=2)
    f.write('\n')
