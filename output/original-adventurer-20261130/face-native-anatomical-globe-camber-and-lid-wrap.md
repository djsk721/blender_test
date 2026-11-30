# Tarin Vey rounded globe surfaces and tangent eyelid contact

Open original editable `ckpt_116`, verified SHA-256 `94e069ba2cfde6a19ca3d13c14df74ec6501d72a515a8105db9a9652e7e9d0fa`. Apply the measured native optical and tissue refinement using OpenCode character-artist and sculpting Skills and Blender MCP. Use three exact editable shape keys, scoped to `SM_BaseBody`, `SM_Eye_Seated_L`, and `SM_Eye_Seated_R`. Keep the gaze, eye spacing, painted amber iris crowns and original mouth and jaw. The current depth curve is much flatter vertically than horizontally. This fit reshapes the existing detailed optical shell with more even curvature while blending the existing upper and lower lid into the margins and at both canthi. The selected matched Blender study measured upper depth steps near 1.5 mm turning into about 0.65 mm and the corner steps turning from 1.7–1.8 mm into approximately 0.4 mm. The visible far eye retained more than 114 mm² in the ray study.

**Read the exact native offset values from the project output file.** Its name is `face-native-c116-cambered-optics-and-lid-controls.json` and its complete file SHA-256 is `9ee7bcd1b93fbdec991c6ef1345d293e3e9ed55c719c183ddd4936035ca2f99a`. Use `Path(bpy.data.filepath).resolve().parents[2] / 'face-native-c116-cambered-optics-and-lid-controls.json'` from the registered checkpoint; verify SHA-256 on the file bytes before `data = json.loads(raw_bytes)`. The document root carries metadata. The native vertex tables are exactly the following nested values.

```text
data["SM_BaseBody"]["Tarin_CamberedLidContact"]             201 rows
data["SM_Eye_Seated_L"]["Tarin_AnatomicalGlobeCamber"]        552 rows
data["SM_Eye_Seated_R"]["Tarin_AnatomicalGlobeCamber"]        552 rows
```

For each row the object key is the existing vertex index and the value has three signed world XYZ integer micrometres. Convert to metres and apply through the inverse world 3×3 to the new local key coordinates. Explicitly use the original reference Basis for the key and copy every unmentioned point from it. Preserve all previous native values, all optical UVs, eye transform and rotation, the painted textures and shape topology, vertex groups, and native material assignment. The iris pole at native index 832 and rear pole 833 on both eyes remain exact and do not get a nonzero offset. Do not transcribe the arrays or execute another script file.

Check actual settled position deltas, nondegenerate native triangles, absence of newly introduced nonadjacent intersections, mouth closure, and that the nine standard images use the original fixed framing. Keep all other inventory, including ear and hair forms, exactly as in the registered source. The geometry-and-camera evidence appears in `face-native-c116-cambered-optics-and-lid-selection.json`. Send the saved comparison images to the required three fresh independent GPT-6.2 Sol reviewers.
