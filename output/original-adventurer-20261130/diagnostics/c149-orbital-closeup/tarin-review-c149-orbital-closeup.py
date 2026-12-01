from hashlib import sha256
import json
from pathlib import Path
from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt

base=Path('output/original-adventurer-20261130').resolve()
folder=base/'diagnostics/c149-orbital-closeup/ckpt_149'
image_names=('orbital_clay_eyes_front_detail.png','orbital_clay_eyes_left_front_detail.png',
             'orbital_clay_eyes_right_front_detail.png','orbital_clay_eyes_profile_detail.png',
             'orbital_material_eyes_front_detail.png','orbital_material_eyes_left_front_detail.png',
             'orbital_material_eyes_right_front_detail.png')
images=[folder/name for name in image_names]
images.append(Path('references/zelda/zelda_face_hair.png').resolve())
assert all(p.is_file() for p in images)
prompt="""Diagnose Tarin Vey's orbital construction from these actual high-magnification Blender study renders. Tarin is the original adult male fantasy adventurer in the images. The Zelda image is a benchmark for clear stylized anatomy only. Use names matching the input attachments when you cite evidence. Distinguish the apparent upper and lower lid rims, the crease between each lid and the adjacent skin, the inner and outer junctions, visible sclera and tearline, and expression and aesthetic coherence. Compare the frontal clay with the left and right obliques, the profile and the material views. Is the largest problem a narrow cutout, a heavy ridge, shallow socket, heavy near rim, disappearing far rim, scleral contrast, or a different specific visible issue? Say where a correction would help and what to verify in Blender. Explicitly mark surfaces that cannot be distinguished from projection or lighting, and do not infer a physical gap if it cannot be seen. Give up to three distinct proposed local geometry edits, with the strongest one first and possible risk to near and far iris visibility. Diagnostic only, without an acceptance score. Return JSON with dominant_issue, what_can_and_cannot_be_inferred, observations, recommended_edits and checks."""
model='openai/gpt-6.2-sol'
reply=invoke_opencode_gpt(model,prompt,files=images,timeout_sec=360,title='Tarin Vey enlarged orbital diagnosis')
failure=response_failure(reply,model)
with (folder.parent/'independent-enlarged-orbital-diagnosis.json').open('x') as handle:
    json.dump({'checkpoint':'ckpt_149','model_role':'independent diagnostic comparison only',
          'prompt':prompt,'submitted_images':{path.name:sha256(path.read_bytes()).hexdigest() for path in images},
          'provider':reply,'failure':failure},handle,indent=2)
    handle.write('\n')
if failure:raise RuntimeError(failure)
print(reply['session_id'])
