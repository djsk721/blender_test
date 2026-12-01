from hashlib import sha256
import json
from pathlib import Path
import shutil

base=Path('/home/jhkim/tools/blender_test/output/original-adventurer-20261130')
root=base/'production-02'
archived=root/'resume_history/152'
failed=root/'candidates/face/147'
store=base/'diagnostics/c159-native-producer-recovery'


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


now=read(root/'production_state.json')
prior=read(archived/'production_state.json')
filelist=('production_state.json','iteration_report.json','mcp_calls.json')
log=base/'production-02-resume-156.log'
exit_file=base/'production-02-resume-156.exit'
assert exit_file.is_file() and exit_file.read_text().strip()=='1'
assert now['ledger']['stages']['face']['status']=='NOT_VERIFIED' and prior['ledger']['stages']['face']['status']=='FAIL'
assert now['approved_checkpoint_id']==prior['approved_checkpoint_id']=='ckpt_014'
assert now['checkpoint_hashes']==prior['checkpoint_hashes'] and now['best_reviewed']==prior['best_reviewed']
assert now['reviewer_sessions']==prior['reviewer_sessions'] and now['pending_review']==prior['pending_review']==None
assert now['attempts']['face']==prior['attempts']['face']+1==148
assert now['stage_correction_budgets']['face']==prior['stage_correction_budgets']['face']+1==147
registry=read(root/'checkpoints/registry.json')
latest=registry['entries'][-1]
assert latest['checkpoint_id']=='ckpt_158' and digest(Path(latest['path']))==latest['sha256']
assert not (failed/'review.json').exists() and not (failed/'renders').exists()
assert read(failed/'producer_1/mcp.json')['mcp_executed'] is False
assert (missed:=read(failed/'producer_2/response.json'))['native_skills_loaded']==[]
assert missed['errors']==['Required native skill calls missing: character-artist, retopology, sculpting']
assert not (failed/'producer_2/mcp.json').exists()
seen={read(p)['session_id'] for p in failed.glob('producer_*/response.json')}
assert len(seen)==2
store.mkdir(exist_ok=False)
for name in filelist:
    shutil.copy2(root/name,store/f'failed-{name}')
shutil.copy2(log,store/log.name)
shutil.copy2(exit_file,store/exit_file.name)
archived_failed=store/'unrendered-face-attempt-147'
failed.rename(archived_failed)
prior['producer_sessions']=sorted(set(prior['producer_sessions'])|set(now['producer_sessions'])|seen)
for name in filelist:
    target=root/name
    temporary=target.with_name(f'.c159-recovery-{name}')
    if name=='production_state.json':
        with temporary.open('x') as out:json.dump(prior,out,indent=2);out.write('\n')
    else:
        assert not temporary.exists()
        shutil.copy2(archived/name,temporary)
    temporary.replace(target)
report={'status':'RESTORED_LAST_REVIEWED_STAGE_STATE','reviewed_source_checkpoint':'ckpt_158',
    'reviewed_source_sha256':latest['sha256'],'last_native_attempt':'production-02-resume-156',
    'failed_attempt_reason':['First response failed the exact code contract before Blender MCP execution.',
        'Second response matched the operation but skipped all three required native OpenCode skills. Blender MCP did not execute the script.'],
    'no_blend_or_render_written_by_failed_attempt':True,
    'preserved_unrendered_attempt':str(archived_failed.relative_to(base)),
    'failed_assigned_producer_sessions_kept_in_history':sorted(seen),
    'pre_attempt_snapshot':str(archived.relative_to(base)),
    'pre_attempt_file_hashes':{name:digest(archived/name) for name in filelist},
    'failed_state_hashes':{name:digest(store/f'failed-{name}') for name in filelist},
    'checkpoint_registry_preserved_sha256':digest(root/'checkpoints/registry.json'),
    'provenance_journal_preserved_sha256':digest(root/'provenance.jsonl')}
with (store/'recovery.json').open('x') as out:json.dump(report,out,indent=2);out.write('\n')
print(report['status'])
