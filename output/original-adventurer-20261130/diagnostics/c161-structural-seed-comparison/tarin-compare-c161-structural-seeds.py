from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import compose_sheet

base=Path('output/original-adventurer-20261130').resolve()
run=base/'production-02'
registry=json.loads((run/'checkpoints/registry.json').read_text())['entries']
entries={r['checkpoint_id']:r for r in registry}
labels={'A':'ckpt_161','B':'ckpt_134','C':'ckpt_160'}
views=[('face_front','clay'),('face_three_quarter','clay'),('face_side','clay'),('face_front_material','lookdev'),('face_three_quarter_material','lookdev')]
source_rows={}
for label, checkpoint in labels.items():
    record=entries[checkpoint]
    assert sha256(Path(record['path']).read_bytes()).hexdigest()==record['sha256']
    root=Path(record['review_path']).parent
    evidence=json.loads((root/'renders/evidence.json').read_text())
    source_rows[label]={(row['view'],row['mode']):row for row in evidence}
output=base/'diagnostics/c161-structural-seed-comparison'
output.mkdir(exist_ok=True)
attachments=[]
hashes={}
for mark in views:
    tiles=[]
    panel_rows=[]
    dimensions=None
    for label,checkpoint in labels.items():
        row=source_rows[label][mark]
        p=Path(row['path'])
        assert sha256(p.read_bytes()).hexdigest()==row['sha256']
        if dimensions is None:dimensions=row['resolution']
        else:assert dimensions==row['resolution']
        tiles.append((label,p))
        panel_rows.append({'label':label,'source_checkpoint':checkpoint,'render_sha256':row['sha256'],
                           'render':str(p.relative_to(base)),'camera':row.get('camera')})
    name='_'.join(mark)
    sheet=compose_sheet(tiles,output/f'{name}.png',tile=600,cols=3)
    attachments.append(sheet)
    hashes[name]=panel_rows
references=tuple(Path('references/zelda',v).resolve() for v in ('zelda_face_hair.png','zelda_front_side_back.png.jpg'))
attachments.extend(references)
model='openai/gpt-6.2-sol'
context=(base/'design-spec.md').read_text()
prompt=f'''Compare matched actual Blender renders of three existing Tarin Vey face seeds. All passed basic mesh checks but failed visual QA, mostly orbit/lid integration and face planes. The existing scores and ages of the seeds are withheld. The actual approved original style intent follows.

{context}

The final two images are quality benchmarks only. The character and identity must remain original. Rank the potential of the three seeds for a larger face revision. Diagnose which forms create the cutout-eye appearance: supraorbital brow plane, upper lid roll, dry lower rim slope, apparent orbital size, globe seating, corner geometry, or another visible cause. Compare the mouth as a whole and the cheek-to-jaw forms rather than simply checking the seam. Identify the minimum coherent *structural* change with a likely full-head-scale improvement, not a string of barely visible millimetric tweaks. State how to preserve the closed lips, jaw silhouette, scar and original coordinated gaze. Separate visible findings from hypotheses inferred from shading. Return JSON with ranked_seeds, evidence_by_view, cross_seed_strengths, structural_eye_revision, structural_lower_face_revision, keep_locked, and comparisons_to_validate. This does not approve any seed.'''
reply=invoke_opencode_gpt(model,prompt,files=attachments,timeout_sec=400,title='Tarin Vey structural face seed and sculpt direction review')
failure=response_failure(reply,model)
with (output/'structural-design-comparison.json').open('x') as out:
    json.dump({'diagnostic_only':True,'variants':labels,'camera_checked_render_evidence':hashes,
               'source_sha256':{checkpoint:entries[checkpoint]['sha256'] for checkpoint in labels.values()},
               'prompt':prompt,'failure':failure,'results':reply,
               'submitted_images':{p.name:sha256(p.read_bytes()).hexdigest() for p in attachments}},out,indent=2);out.write('\n')
if failure:raise RuntimeError(failure)
print(reply['session_id'])
