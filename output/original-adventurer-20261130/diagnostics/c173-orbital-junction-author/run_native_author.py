import json
from hashlib import sha256
from pathlib import Path
from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt

root=Path.cwd()
base=root/'output/original-adventurer-20261130'
probe=base/'face-native-c173-portrait-mark-attribution-study.json'
measure=json.loads(probe.read_text())['ckpt_173']
source=base/'production-02/checkpoints/173_face_candidate_161.blend'
assert sha256(source.read_bytes()).hexdigest()==measure['sha256']
sample=base/'diagnostics/c171-foundation-reintegration-verified'
images=[sample/f'registered_paired_face_structure_moderate_detail_{name}.png' for name in ('eyes_three_quarter','eyes_far_quarter')]
images.append(base/'production-02/candidates/face/161/renders/face_face_three_quarter.png')
images.append(root/'references/zelda/zelda_face_hair.png')
out=base/'diagnostics/c173-orbital-junction-author'
out.mkdir(exist_ok=True)
known={}
for view,labels in measure['form']['records'].items():
    for name,data in labels.items():
        if 'scar' in name:
            continue
        simple={int(pid):{'ids':rec['vertices'],'samples':rec['samples'],
                           'maximum_neighbor_normal_angle_degrees':round(rec['maximum_neighbor_normal_angle_degrees'],1)}
                for pid,rec in data['supported_body_polygon_faces'].items()}
        known[name]={'surface_mm':[round(a,3) for a in data['center_sample']['body_hit_mm']],
                     'center_polygon':data['center_sample']['body_polygon'],'polygons':simple}
prompt=(
    'Load character-artist, sculpting and retopology as native skills first. This is original Tarin Vey saved C173. The first two actual clay renders '
    'show visible angular short marks attached to orbital patch junctions. The right brow scar at far-quarter image x245 y191 is intentional and must not move. '
    'Blender rays confirm the four other regions hit SM_BaseBody only. The most noticeable one on the far-quarter image at x333 y368 is a seam between '
    'the orbital patch and nasal sidewall. Ray-attributed normals in the neighborhood differ by over 100 degrees. Similar partly pinched seams occur '
    'at the outward lower cheek and outward orbit. Main hierarchy and primary form were created in the current working model. '
    'Now remove these short notches by a careful native local surface fit over the real mesh neighborhood in its local tangent frame. '
    'Preserve the existing curvature at the wider falloff, broad nose and malar support, all wet/contact rails and optical transforms, actual active scar support, '
    'mouth closure and wrapped upper/lower positions. A simple global Y flattening was tried previously and is excluded. Use an anchored local affine/quadratic surface, '
    'a constrained geodesic angular normal fit or similar principled compound normal method. Fit surrounding native vertices, including the surface on both sides of the seam. '
    'Near the natural lower orbit broad cheek turn, avoid creating a new crease. Broad large shape design remains the same as C173. '
    'Actual pixel-center samples and immediately visible polygons are '+json.dumps(known,separators=(',',':'))+'\n'
    'Return strict JSON with operation_code, targeted_surface_changes, technical_risks, and visual_disproof. operation_code defines '
    'plan_orbital_junction(points, adjacency, zones, locked, scale), returning an (edits,labels) pair. points[int] is an evaluated world-metre Vector. adjacency '
    'maps each int to neighbors. zones maps label to {"center":Vector metres,"normal":Vector from actual ray,"seed_vertices":set of ints,"radius":float metres}. '
    'locked contains original wet and posterior rows and actual physical scar anchors; do not move these. Respect zone support radius and do not move any vertex outside a '
    'zone. Each edit is a WORLD METRE OFFSET Vector, not a destination. Work at two strengths 1.0 and .65 with an absolute maximum 2.4 mm, returning clear labels. '
    'Use about 100 clear lines of pure Python. No mutations, no Blender data handles, no I/O. The independently selected result still needs full new visual review. '
    'The fourth attached image is a stylization quality benchmark only.'
)
model='openai/gpt-6.2-sol'
skills=('character-artist','sculpting','retopology')
answer=invoke_opencode_gpt(model,prompt,files=images,skill_root=root/'.opencode/skills',skill_ids=skills,
                           producer_variant='high',timeout_sec=350,title='Tarin Vey anchored orbital junction curvature repair')
failure=response_failure(answer,model)
with (out/'native-author-response.json').open('x') as f:
    json.dump({'ckpt':'ckpt_173','source_sha256':measure['sha256'],'attribution_sha256':sha256(probe.read_bytes()).hexdigest(),
               'response':answer,'failure':failure,'prompt':prompt,
               'attachments':{str(p.relative_to(root)):sha256(p.read_bytes()).hexdigest() for p in images}},f,indent=2)
    f.write('\n')
if failure:
    raise RuntimeError(failure)
print(answer['session_id'])
