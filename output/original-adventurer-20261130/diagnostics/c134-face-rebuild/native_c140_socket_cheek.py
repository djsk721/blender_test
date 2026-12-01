from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json


root=Path.cwd()
folder=Path(__file__).resolve().parent
base=folder.parent.parent
inputs={
    'source':folder/'saved-c140-dorsal-lower-planes-validation.json',
    'atlas':folder/'c140-dorsal-socket-cheek-atlas.json',
    'gate':folder/'formal-dorsal-lower-planes-review/face-gate-report.json',
    'render_receipt':folder/'formal-dorsal-lower-planes-review/renders/evidence.json',
    'prior_rounding':folder/'native-c140-medial-rounding-blind-review/independent-review.json',
    'prior_orbital':folder/'native-c140-orbital-transition-blind-review/independent-review.json',
    'design':base/'design-spec.md',
}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


data={k:json.loads(p.read_text()) for k,p in inputs.items() if k!='design'}
saved=data['source']['saved_foundation']
assert digest(folder/saved['file'])==saved['sha256']==data['gate']['candidate_sha256']==data['atlas']['source_sha256']
assert data['atlas']['source_snapshot_sha256']==digest(inputs['source'])
assert data['gate']['design_spec_sha256']==digest(inputs['design'])
assert not data['gate']['face_gate_passed']
last=_extract_json(data['prior_rounding']['response']['text'])
assert data['prior_rounding']['panels'][last['preferred_candidate']]=='source'
assert _extract_json(data['prior_orbital']['response']['text'])['visual_tie'] is True
views={'face_face_front.png','face_face_side.png','face_face_three_quarter.png',
       'face_material_face_front.png','face_material_face_three_quarter.png'}
renders=[r for r in data['render_receipt'] if Path(r['path']).name in views]
assert len(renders)==5 and all(digest(Path(r['path']))==r['sha256'] for r in renders)
images=[Path(r['path']) for r in renders]+[root/'references/zelda/zelda_face_hair.png']
atlas=data['atlas']['measurements']
cheek=[[round(n,2) for n in s['world_mm']] for s in atlas['malar_grid']['L']
       if round(s['world_mm'][0]) in (20,28,36,44,52,60) and round(s['world_mm'][2])%8==0]
radiuses=(2,4,6,8,10,12,14,16,18,20,22)
orbital={}
for s in atlas['sections']['L']:
    if s['column'] in (0,8,12,16,20,24,28,32,40,44,48,52,56,60):
        dep={p['distance_mm']:p['y_mm'] for p in s['profile']}
        orbital[s['column']]={
            'origin':[round(q,2) for q in s['anchor_world_mm']],
            'depth':[round(dep[r],2) if r in dep else None for r in radiuses],
        }
prompt=(
    'Load the required native Blender skills. Resculpt a broad, coherent orbital socket and malar plane on original '
    'adult Tarin Vey. The five Blender portraits show the exact current source. The last image is only a quality '
    'benchmark. Local aperture, lid shell, inner-corner rounding, and color trials have all failed to improve the '
    'portrait. An earlier mostly Y-only relief along the rings also tied. The judges describe a heavy upper ridge, '
    'a lower rim disappearing into the cheek, and a high cheek wedge beside the nose. This time alter the primary '
    'three-dimensional structure, roughly 30–44 mm across each cheek and socket, including the upper cheek-to-temple '
    'transition. Keep the identity, measured amber eyes, eye aperture, brow scar, nose and mouth. '
    'Move the prominent anterior wedge of the upper medial cheek into a flatter malar plane and carry some mass '
    'laterally and slightly up into the zygomatic/temporal turn. A peak 3.5–5.5 mm cheek depth change plus 1–2 mm XZ '
    'redistribution is appropriate where broadly blended. Avoid hollowing the nose-side eye wall, a closed eye or a '
    'sharp cheek streak. Shape the orbital depression, narrow the protruding upper lid body from R3–5, and retain a '
    'small continuous front lower-lid width around the globe. Start the turn out of the lower rim earlier but let it '
    'attach to the new broader cheek without a ledge. Resolve the inner and outer dry joins with that wider surface, '
    'not isolated dots or creases. Maintain deliberate, adult, non-cosmetic forms. Affect both sides coherently. '
    'The source wet contact rails 7–12, actual eyes, brow scar support, and nose and lip region are pinned. '
    'Return strict JSON with rationale and operation_code implementing plan_tarin_socket_cheek(points, sites, allowed, '
    'pinned, strength), returning (dict of native vertex IDs to world metre vectors, diagnostics dict). points maps all '
    'native IDs to world Vector. sites only includes registered dry/near-orbit sites with rows (side, angle radians, '
    'outward radius mm from original rim, outer boundary mm). Angle 0 temporal, +pi/2 upper, pi nasal, -pi/2 lower. '
    'Outer cheek vertices may lack sites; use world XYZ for them. Edit only allowed and unpinned IDs. Smoothly fade '
    'toward nasal midline, preserved brow scar, lower lip and jaw. Bounds 7 mm offset and 2.6 mm in XZ. Strength .72 or 1. '
    'Use math and mathutils only. Do not change topology, materials or the globe transforms. Blender independently '
    'checks exact wet points, iris visibility, face crossings, and normals. Negative Y is anterior. The malar array '
    'has world [X,Y,Z] mm and the orbital arrays show Y depth at increasing radius. '
    +json.dumps({'radii_mm':radiuses,'orbital_left':orbital,'left_malar':cheek},separators=(',',':'))
)
model='openai/gpt-6.2-sol'
response=invoke_opencode_gpt(
    model,prompt,files=images,skill_root=root/'.opencode/skills',
    skill_ids=('character-artist','stylized-style','sculpting','retopology'),
    producer_variant='medium',timeout_sec=450,title='Tarin Vey resculpt the orbital socket and malar plane together',
)
failure=response_failure(response,model)
recipe=_extract_json(response['text'])
with (folder/'native-c140-socket-cheek-response.json').open('x') as stream:
    json.dump({'source_file':saved['file'],'source_sha256':saved['sha256'],
               'inputs':{str(p.relative_to(base)):digest(p) for p in inputs.values()},
               'images':{str(p.relative_to(root)):digest(p) for p in images},
               'prompt':prompt,'response':response,'failure':failure},stream,indent=2)
    stream.write('\n')
if failure or not recipe or not isinstance(recipe.get('operation_code'),str):
    raise RuntimeError(failure or 'Native producer did not return the socket and cheek sculpt')
print(response['session_id'])
