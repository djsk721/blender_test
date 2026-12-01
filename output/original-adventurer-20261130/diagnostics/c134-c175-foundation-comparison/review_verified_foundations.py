from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.checkpoints import CheckpointManager
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json, compose_sheet


root = Path.cwd()
base = root / 'output/original-adventurer-20261130'
run = base / 'production-02'
directory = Path(__file__).resolve().parent
audit = json.loads((base / 'production-review-continuation-122.json').read_text())
panels = {'A': (audit['latest_reviewed_face']['checkpoint_id'], audit['latest_reviewed_face']['candidate']),
          'B': (audit['best_reviewed_face_checkpoint'], 122)}
assert panels == {'A': ('ckpt_175', 163), 'B': ('ckpt_134', 122)}
manager = CheckpointManager(run)
sources = {panel: manager.verify(checkpoint).sha256 for panel, (checkpoint, _) in panels.items()}
render_path = directory / 'matched-render-evidence.json'
render_report = json.loads(render_path.read_text())
assert all(render_report['checkpoints'][checkpoint]['sha256'] == sources[panel]
           for panel, (checkpoint, _) in panels.items())
evidence = {panel: {
    (row['view'], row['mode']): row for row in render_report['checkpoints'][checkpoint]['renders']
} for panel, (checkpoint, _) in panels.items()}
images = []
submitted = {}
for view, mode in (('face_front', 'lookdev'), ('face_three_quarter', 'lookdev'),
                   ('face_front', 'clay'), ('face_three_quarter', 'clay'), ('face_side', 'clay')):
    rows = {panel: data[view, mode] for panel, data in evidence.items()}
    assert rows['A']['resolution'] == rows['B']['resolution']
    attachments = []
    name = view + '_' + mode
    submitted[name] = {}
    for panel, record in rows.items():
        path = Path(record['path'])
        assert sha256(path.read_bytes()).hexdigest() == record['sha256']
        attachments.append((panel, path))
        submitted[name][panel] = {'path': str(path.relative_to(base)), 'sha256': record['sha256']}
    sheet = compose_sheet(attachments, directory / (name + '.png'), tile=600, cols=2)
    assert sheet is not None
    images.append(sheet)
images.append(root / 'references/zelda/zelda_face_hair.png')
prompt = (
    'Blindly compare two matched, actual Blender facial sculpts of the same original young adult fantasy action RPG adventurer. '
    'Use the final image solely as a quality benchmark for clarity of form. Evaluate the face without scoring the provisional hair '
    'or clothing. Choose the stronger foundation for a sculptor to rebuild the socket-to-midface and mouth-to-cheek surfaces. '
    'Decide by portrait-scale anatomical clarity and stylization, with specific front, profile and three-quarter evidence. Compare '
    'the brow/root/cheek hierarchy, upper and lower eyelid wrap and canthi, forward nasal profile, upper vs lower lips, and broad '
    'chin and jaw. Recognize uncertainty when they look alike. Identify best features in each and whether transferring the '
    'stronger cervicofacial, upper orbital or oral structure from one to the other would be visibly worthwhile. '
    'Return only JSON with preferred_foundation (A, B, or tie), evidence_by_view, preserve_by_panel, highest_impact_rebuild, and confidence.'
)
model = 'openai/gpt-6.2-sol'
reply = invoke_opencode_gpt(model, prompt, files=images, timeout_sec=300, title='Tarin Vey blind decision on the retained face foundations')
failure = response_failure(reply, model)
with (directory / 'independent-foundation-review.json').open('x') as output:
    json.dump({'panels': panels, 'source_sha256_by_panel': sources, 'evidence': submitted, 'prompt': prompt,
               'render_report_sha256': sha256(render_path.read_bytes()).hexdigest(),
               'attachments': {path.name: sha256(path.read_bytes()).hexdigest() for path in images},
               'failure': failure, 'response': reply}, output, indent=2)
    output.write('\n')
if failure or not _extract_json(reply['text']):
    raise RuntimeError(failure or 'Native reviewer did not return a structured foundation decision')
print(reply['session_id'])
