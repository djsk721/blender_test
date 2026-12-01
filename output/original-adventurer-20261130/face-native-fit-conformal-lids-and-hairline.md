# Conformal orbital tissue and cropped hairline correction

Use the native OpenCode character-artist and sculpting skills to apply the measured Blender data to `ckpt_128` with SHA-256 `4597360162562b1f64480185655c431cede895d8871fee514cdcefad1af3935c`. Transfer the exact on-disk tables from `face-native-c128-conformal-lids-and-hairline-controls.json`. Do not synthesize new geometry for this submission. Raise an error before editing if a table or digest is unavailable or mismatched.

Resolve the data path in Blender from `Path(bpy.data.filepath).resolve().parents[2] / 'face-native-c128-conformal-lids-and-hairline-controls.json'`. Verify SHA-256 `3056b15319cd99bff4aacab14228ec0ebd21df24b94283b9cfb5cd9383e9314c` and decode the UTF-8 bytes as JSON. The nested schema is:

```text
data['SM_Hair_CroppedScalp']['vertices_local_m'] = 5954 native XYZ point coordinates in metres.
data['SM_Hair_CroppedScalp']['polygons'] = 6048 ordered face vertex lists.
data['SM_Hair_CroppedScalp']['loop_uv'] = 24000 ordered loop UV pairs.
data['SM_Hair_CroppedScalp']['nearest_previous_vertices'] = one current vertex index per new vertex.
data['SM_BaseBody']['Tarin_ConformalOrbitalTissueAndCheekPlanes'] = 331 indexed rows of signed integer WORLD XYZ micrometres.
```

Replace only the cropped scalp's Mesh on the same existing object. Copy the original material and active UV name, apply the exact loop UVs and smooth shading, and transfer the original vertex-group weights using the exact supplied index mapping. Preserve its modifiers and other object properties. Preserve the departing source mesh as a fake user. The original three closed crown, brow, and nape rolls remain protected. This exact extension preserves 400 and 416 exposed isolated ear rays and has zero nonadjacent scalp intersections.

Give `SM_BaseBody` exactly one new relative shape key named `Tarin_ConformalOrbitalTissueAndCheekPlanes` from the original Basis at strength 1.0. For each supplied indexed row, convert the vector to metres and apply it through the inverse 3×3 object world matrix before adding it to the original Basis coordinate. Preserve all previous keys, gaze and optical geometry and materials. This measured sculpt reduces the lower-lid depth step from approximately 4.37 mm to 2.71 mm. Preserve the approved closed mouth, existing 3D objects and design. Use the nine original standard render angles and three independent GPT‑6.2 Sol reviews. See `face-native-c128-conformal-lids-and-hairline-selection.json` for diagnostic values.
