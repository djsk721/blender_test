# Apply the independently selected integrated eyelid and eye material correction

Use the editable `ckpt_159` with SHA-256 `b6c11f3ec7e4922f7dc8ba98ca58559dffb8cd179aa018c84cb353c0507c094e`. Native OpenCode with GPT-6.2 Sol loads character-artist, sculpting and retopology before returning the exact Blender script. The script uses the 1,074 stored geometric edits and applies the independently selected cheek shape, muted eye whites and softer catchlight to the two seated eyes. Keep all original eye geometry, eyes’ pose, face topology, closed seam, all previous shape keys, lighting, cameras, and all other objects and materials. The texture is a Blender-generated packed PNG from the current run and is identified by two verification hashes.

```python
import json
from array import array
from hashlib import sha256
from pathlib import Path
from mathutils import Vector

workspace = Path(bpy.data.filepath).resolve().parents[2]
raw = (workspace / 'face-native-c159-composite-eye-production-controls.json').read_bytes()
assert sha256(raw).hexdigest() == '5f982f59082660f98ee5e2a424114f4b180efe013c46d01157cea82c9296da0c'
d = json.loads(raw)
body = scene.objects['SM_BaseBody']
name = 'Tarin integrated facial planes and eyelids | C160'
values = d['SM_BaseBody'][name]
assert len(values) == 1074 and not d['eye_world_matrices']
basis = body.data.shape_keys.reference_key
assert body.data.shape_keys.use_relative and name not in body.data.shape_keys.key_blocks
inverse = body.matrix_world.to_3x3().inverted()
local = {int(i):inverse @ (Vector(v) * 1e-6) for i,v in values.items()}
key = body.shape_key_add(name=name,from_mix=False)
assert key.name == name
key.relative_key = basis
for i,vertex in enumerate(key.data):
    vertex.co = basis.data[i].co + local.get(i,Vector())
key.value = 1.0
for i,vertex in enumerate(key.data):
    assert (vertex.co - basis.data[i].co - local.get(i,Vector())).length < 7e-7
optics = d['eye_material']
png = workspace / optics['packed_png']
encoded = png.read_bytes()
assert sha256(encoded).hexdigest() == optics['png_sha256']
texture = bpy.data.images.load(str(png),check_existing=False)
texture.colorspace_settings.name = 'sRGB'
texture.pack()
assert texture.packed_file.data == encoded
pixels = array('f',[0.]) * len(texture.pixels)
texture.pixels.foreach_get(pixels)
assert sha256(pixels.tobytes()).hexdigest() == optics['pixel_sha256']
slots = [scene.objects[eye].material_slots[0] for eye in d['eye_material_targets']]
base_eye = slots[0].material
assert all(s.material == base_eye for s in slots)
copy = base_eye.copy()
copy.name = 'Tarin amber eye enamel with muted ivory'
shader = next(n for n in copy.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
shader.inputs['Base Color'].links[0].from_node.image = texture
shader.inputs['Roughness'].default_value = optics['roughness']
shader.inputs['Specular IOR Level'].default_value = optics['specular_IOR_level']
for slot in slots:
    slot.link = 'OBJECT'
    slot.material = copy
bpy.context.view_layer.update()
```

The existing Blender MCP production workflow saves the edited scene and supplies all nine fixed render views to three fresh independent GPT-6.2 Sol sessions.
