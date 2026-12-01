from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json


root = Path.cwd()
folder = Path(__file__).resolve().parent
base = folder.parent.parent
inputs = {
    'source': folder/'saved-c140-malar-nasal-muzzle-validation.json',
    'atlas': folder/'c140-primary-planes-orbital-transitions.json',
    'gate': folder/'formal-primary-planes-review/face-gate-report.json',
    'evidence': folder/'formal-primary-planes-review/renders/evidence.json',
    'trial': folder/'native-c140-joined-lid-retune-validation.json',
    'blind': folder/'native-c140-joined-lid-retune-blind-review/independent-review.json',
    'design': base/'design-spec.md',
}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


data = {k:json.loads(v.read_text()) for k,v in inputs.items() if k != 'design'}
source = data['source']['saved_foundation']
assert digest(folder/source['file']) == source['sha256'] == data['atlas']['source_sha256']
assert data['atlas']['source_snapshot_sha256'] == digest(inputs['source'])
assert data['gate']['candidate_sha256'] == source['sha256'] == data['trial']['source_sha256']
assert data['gate']['design_spec_sha256'] == digest(inputs['design']) and not data['gate']['face_gate_passed']
assert data['blind']['validation_sha256'] == digest(inputs['trial'])
assert _extract_json(data['blind']['response']['text'])['visual_tie'] is True
names = {'face_face_front.png','face_face_three_quarter.png','face_face_side.png','face_material_face_three_quarter.png'}
views = [r for r in data['evidence'] if Path(r['path']).name in names]
assert len(views) == 4
details = next(r for r in data['trial']['study']['variants'] if r['label']=='source')['renders']
views += [r for r in details if r['view'] in ('eyes_three_quarter','eyes_far_quarter','orbital_profile')]
assert len(views)==7 and all(digest(Path(r['path']))==r['sha256'] for r in views)
images = [Path(r['path']) for r in views]+[root/'references/zelda/zelda_face_hair.png']
radius = (1,2,3,4,5,6,8,10,12,14,16,18,20)
sections = {}
for col in data['atlas']['measurements']['sections']['L']:
    rz = {p['distance_mm']:p['y_mm'] for p in col['profile']}
    sections[col['column']] = {
        'rim_world_mm':[round(v,2) for v in col['anchor_world_mm']],
        'outward_XZ':[round(col['outward_xz'][k],3) for k in (0,2)],
        'outer_boundary_mm':round(col['outer_boundary_projected_mm'],2),
        'surface_y_mm':[round(rz[t],3) if t in rz else None for t in radius],
    }
prompt = (
    'Load the named Blender skills. Sculpt a connected periorbital skin surface around original adult Tarin Vey. '
    'The seven Blender views show the exact source scene. The last image is a modeling quality benchmark only. '
    'Two blind trials reshaping the aperture and moving the globes tied, even with a 25 percent reduction in profile '
    'globe exposure. The independent reviewer still sees a short lower lid shelf breaking into the cheek and a padded '
    'upper rim breaking into the brow. There is now an actual Blender surface atlas across the dry and OUTER brow and '
    'cheek. Redesign the relief from the existing moving rim into the outside facial planes. Keep globes, wet rails '
    '7–12, narrow moving tip R6, brow scar, lips and nose silhouette absolutely unchanged. You may move the dry rails '
    '1–5 and the skin around and beyond rail 0. Make a visible dimensional improvement over the whole band, about '
    '1.5–3.5 mm at its widest meaningful change. Do not focus on the immediate rim or the corners alone. '
    'At left upper center c16 the Y profile is almost flat between radial r2 and r6, then moves anterior 3.4 mm in the '
    'next 2 mm and another 4.2 mm from r8 to r10. Retain a compact transition crease and a thin lid, remove the padded '
    'little plateau at r2–5 and make the brow-side return less sudden across r5–13. Do not warp the eyebrow/forehead. '
    'Left lower c44 moves posterior nearly 0.9 mm from r2 to r4, then anterior 1.1 mm from r4 to r6 and 2.74 mm from '
    'r6 to r8. Smooth the lower shelf into a continuous cheek plane. Bring the skin earlier into the turn and distribute '
    'the cheekward rise over several more mm. Part of the edit should extend past the registered outer ring into r14–19 '
    'where supported, without flattening the cheekbone or leaving an abrupt edge. Central and temporal lower directions '
    'take most of this treatment; the strong nasal bridge or alar side must stay. Soften the surface around the medial '
    'and temporal attachments with gentle angular falloff without altering the opening. Use a C1 or smoother depth '
    'profile with a restrained stylized shape. This is a broad primary form sculpt in world Y, no lateral drifts. '
    'Return strict JSON with rationale and operation_code implementing plan_tarin_orbital_transition(points, sites, '
    'allowed, pinned, strength) returning (offsets dictionary keyed by ID in world metres, diagnostics dict). points '
    'maps native vertex ID to world mathutils Vector. sites maps movable ID to (side, angle_rad, radius_mm, '
    'outer_boundary_mm), where angle 0 is the temporal corner, pi/2 upper middle, pi nasal corner, and -pi/2 lower '
    'middle. radius is projected XZ distance outward from the actual eye margin. Radii of the outer ring average 11–14 mm. '
    'sites coordinates interpolate the Blender atlas and describe each real vertex. The harness fades continuously near '
    'fixed neighbors. Only allowed and unpinned IDs may move. Use only math and mathutils. Set max offset at 3.8mm. '
    'The strengths are .72 and 1, and both should do visible enough work to be tested. Negative Y is anterior. '
    'Measured left cross-sections are below; bilateral native geometry is closely symmetric. '
    +json.dumps({'radiuses_mm':radius,'sections':sections},separators=(',',':'))
)
model='openai/gpt-6.2-sol'
response=invoke_opencode_gpt(
    model,prompt,files=images,skill_root=root/'.opencode/skills',
    skill_ids=('character-artist','stylized-style','sculpting','retopology'),
    producer_variant='medium',timeout_sec=450,title='Tarin Vey rebuild the eyelid-to-cheek and brow surface planes',
)
failure=response_failure(response,model)
recipe=_extract_json(response['text'])
with (folder/'native-c140-orbital-transition-response.json').open('x') as stream:
    json.dump({'source_file':source['file'],'source_sha256':source['sha256'],
               'inputs':{str(p.relative_to(base)):digest(p) for p in inputs.values()},
               'images':{str(p.relative_to(root)):digest(p) for p in images},
               'prompt':prompt,'response':response,'failure':failure},stream,indent=2)
    stream.write('\n')
if failure or not recipe or not isinstance(recipe.get('operation_code'),str):
    raise RuntimeError(failure or 'Native producer did not return the orbital transition sculpt')
print(response['session_id'])
