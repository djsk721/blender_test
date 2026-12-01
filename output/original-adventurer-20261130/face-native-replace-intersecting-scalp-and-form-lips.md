# Exact native Blender remesh and lip correction

Open `ckpt_125` with SHA-256 `4ab77d80120b857b5109e662661a0b1f4cf196fb11fa9c2d94686bb41c36fe73` using the native OpenCode character-artist and sculpting workflows. The next actual Blender submission must transfer the measured geometry from **the precise on-disk data package** `face-native-c125-clean-scalp-and-lip-controls.json`. Use the exact tables. Do not devise another fit, approximate rows, add decorative features, or replace other parts in this submission. This protects the proven removal of hundreds of hidden scalp intersections and the fully closed mouth. If the data is unavailable or mismatched, raise an error before editing the scene.

From the Blender Python script, resolve the data as `Path(bpy.data.filepath).resolve().parents[2] / 'face-native-c125-clean-scalp-and-lip-controls.json'`, verify its bytes against SHA-256 `792b55d8fd0d0e63ab9f6eef8481a5730cb0477769c54183aae5289d80ad1b81`, and decode them with `json.loads`. The audited nested data schema is below.

```text
data["SM_Hair_CroppedScalp"]["vertices_local_m"] = 5954 native local XYZ point coordinates in metres.
data["SM_Hair_CroppedScalp"]["polygons"] = 6048 face vertex lists, precisely ordered and oriented.
data["SM_Hair_CroppedScalp"]["loop_uv"] = 24000 loop UV pairs in those same polygon loops.
data["SM_Hair_CroppedScalp"]["nearest_previous_vertices"] = one original Native vertex ID per new vertex.
data["SM_BaseBody"]["Tarin_CupidBowAndCommissurePlanes"] = 291 vertex ID rows of signed integer WORLD XYZ micrometres.
```

The first operation replaces only the data on the existing `SM_Hair_CroppedScalp` object. Snapshot its material list, UV name, vertex group weights and original data. Create a new closed Blender Mesh with the supplied local metres and face lists by `from_pydata`, copy its materials, create the existing UV layer name, set all loop UVs, and use smooth shading. Assign the new mesh to the existing object without changing its name, parents, transforms or collection. Transfer any source vertex-group weights using the exact nearest-vertex list. Keep the old mesh data block with fake user so the original editable geometry and shape keys remain recoverable in the new file. The original saved source stays intact. The native remesh tested with zero self intersections and identical isolated ear coverage. The outer crown rolls and nape roll are protected.

Add only the precisely named `Tarin_CupidBowAndCommissurePlanes` to `SM_BaseBody`, relative to its existing Basis. Initialize from the Basis, convert its 291 world vectors to metres, apply them through the inverse object world 3×3, and set the value to 1.0. Do not change other keys or values. This analyzed lip crest, lower roll and cheek transition retain all 437 sampled rays across the closed mouth. Maintain every other existing part and use the original nine renders and three independent GPT-6.2 Sol reviews. See `face-native-c125-clean-scalp-and-lip-selection.json` for measured diagnostics.
