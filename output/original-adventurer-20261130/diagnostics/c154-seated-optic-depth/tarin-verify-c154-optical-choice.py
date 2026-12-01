from hashlib import sha256
import json
from pathlib import Path
from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt

base=Path('output/original-adventurer-20261130').resolve()
folder=base/'diagnostics/c154-seated-optic-depth-comparison'
record=json.loads((folder/'independent-comparison.json').read_text())
assert record['variants']['B']=='original'
captures=[folder/f'{name}.png' for name in sorted(record['comparison_images'])]
ref=Path('references/zelda/zelda_face_hair.png').resolve()
for q in [*captures,ref]:assert sha256(q.read_bytes()).hexdigest()==record['submitted_images'][q.name]
prompt="""Compare panel C with panel B of the same original adult fantasy character in each actual Blender image. B is the saved scene. C is the proposed alternative. Ignore the other panels for this diagnostic. Determine whether C shows credible lid-to-globe fit in profile and three-quarter, and whether both amber irises still clearly read in front and three-quarter relative to B. Note any objectionable masking of the far iris or any less convincing clay contour. Use the separate reference only for quality of stylized orbital anatomy. Cite the actual image names. Return JSON with preferred_candidate ('B' or 'C'), far_iris_still_readable, observations and any_meaningful_regression. No production acceptance score."""
model='openai/gpt-6.2-sol'
review=invoke_opencode_gpt(model,prompt,files=[*captures,ref],timeout_sec=360,title='Tarin Vey exact source comparison for the chosen eye fit')
error=response_failure(review,model)
with (folder/'source-identified-comparison.json').open('x') as fh:
    json.dump({'checkpoint':'ckpt_154','source_panel':'B','candidate_panel':'C','diagnostic_only':True,
              'submitted_images':record['submitted_images'],'prompt':prompt,'provider':review,'failure':error},fh,indent=2)
    fh.write('\n')
if error:raise RuntimeError(error)
print(review['session_id'])
