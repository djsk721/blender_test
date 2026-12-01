# Apply the verified facial geometry

Open `ckpt_154` with SHA-256 `da8e1e060e03b227a2a726864513229630894ea81d7f1c11b60ffb8d349d633c` in native OpenCode with the character-artist, sculpting and retopology skills and Blender MCP. The approved scope for this iteration is `SM_BaseBody, SM_Eye_Seated_L, SM_Eye_Seated_R`. Use the Blender-tested geometry selected by the independent matched-view diagnostics.

Verify SHA-256 `3d903ea8504f1208ca8eb59002df72241c9c4f4cfb010512066163ae825d8fb1` for `face-native-c154-portrait-production-controls.json` found in `Path(bpy.data.filepath).resolve().parents[2]`. In `doc['SM_BaseBody']['Tarin_RefinedCheekAndOrbitalFoundation']`, read the 2228 native vertex identifiers with their exact signed world XYZ micrometre offsets. Add one editable relative key named `Tarin_RefinedCheekAndOrbitalFoundation`, adjust the existing Basis coordinates through the inverse world 3×3 after converting to metres and set the key value to 1. Verify that the modified mesh, key and displacements match the selected record.

Also apply the two full world matrices from `doc['eye_world_matrices']` to the two listed optics. The actual change is 1.82 mm along +Y with the original rotation, scale, X position, Z position, iris and UVs. Verify both exact matrices before returning.

Preserve topology, UVs, materials, all other meshes, prior keys and transforms, the original mouth seal, skin weights and fixed scene presentation. Capture nine Blender render views for three independent GPT-6.2 Sol reviews.
