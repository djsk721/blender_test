from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import compose_sheet

root=Path('output/original-adventurer-20261130').resolve()
dest=root/'diagnostics/c169-cross-checkpoint-review'
dest.mkdir(exist_ok=True)
choices={'A':('ckpt_169',157),'B':('ckpt_134',122),'C':('ckpt_168',156)}
catalog={}
reg=json.loads((root/'production-02/checkpoints/registry.json').read_text())
entries={row['checkpoint_id']:row for row in reg['entries']}
def digest(p):
    return sha256(Path(p).read_bytes()).hexdigest()
for label,(checkpoint,candidate) in choices.items():
    entry=entries[checkpoint]
    assert digest(entry['path'])==entry['sha256']
    catalogue=root/f'production-02/candidates/face/{candidate}/renders/evidence.json'
    rows=json.loads(catalogue.read_text())
    assert len(rows)==9 and all(digest(row['path'])==row['sha256'] for row in rows)
    catalog[label]={row['view']:row for row in rows}
images=[]
evidence={}
for view in ('face_front','face_three_quarter','face_side','face_front_material','face_three_quarter_material'):
    rows={label:record[view] for label,record in catalog.items()}
    assert len({tuple(row['resolution']) for row in rows.values()})==1
    images.append(compose_sheet([(label,Path(row['path'])) for label,row in rows.items()],
                  dest/f'{view}.png',tile=600,cols=3))
    evidence[view]=rows
benchmark=Path('references/zelda/zelda_face_hair.png').resolve()
images.append(benchmark)
prompt="""Independently compare these matched Blender face render sets for an original young adult fantasy adventurer. Those are versions of the same face. The last attachment is only a visual clarity benchmark. Do not copy that character. The sets show a front, a side and both sculpt and color oblique views. Ignore the unfinished collar and hair unless they obscure the head. Evaluate lower and upper eyelids, canthi, brow trough, the broad nose and shallow bridge bump, lips, chin, cheek, ears and jaw. Identify any region which is convincingly better, and note when a local improvement costs continuity elsewhere. Recommend one current baseline or a combination of the shown region qualities, with concrete visible reasons. You may conclude no clear preference. Give JSON with baseline_panel, regional_preferences, necessary_large_form_change, and evidence_by_view. You have not been given prior scores or temporal order. This is an independent diagnostic comparison, not a formal acceptance decision."""
role='openai/gpt-6.2-sol'
response=invoke_opencode_gpt(role,prompt,files=images,timeout_sec=350,title='Tarin Vey independent finished-face basis comparison')
failure=response_failure(response,role)
with (dest/'independent-baseline-comparison.json').open('x') as out:
    json.dump({'choices':choices,'input_render_evidence':evidence,
               'requests_sha256':{i.name:digest(i) for i in images},
               'prompt':prompt,'failure':failure,'response':response},out,indent=2)
    out.write('\n')
if failure:raise RuntimeError(failure)
print(response['session_id'])
