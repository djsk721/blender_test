# Tarin Vey upper eyelid fold and brow plane

Use the native Blender checkpoint `ckpt_121` with SHA-256 `583ea94e47b7026bf8cd95c12b1cfd14ba2bb12b27821efa9ad04f1f0f4c4c9a` with the existing OpenCode character-artist and sculpting workflows and Blender MCP. This source has the verified outer corner closure and aligned ambers. Independent visual review found that the upper lid still reads as part of the broad tissue above the globe. Sculpt the defined turning plane immediately above the eyelid. The selected Blender solution forms 0.95 mm of additional bilateral fold relief at the locked profile stations. It keeps the original lens locations and the preserved mouth shape. Maintained cheek and skin geometry may be rechecked with the actual saved source.

Read the exact `face-native-c121-supratarsal-plane-controls.json` from native Blender Python. Resolve the file with `Path(bpy.data.filepath).resolve().parents[2] / 'face-native-c121-supratarsal-plane-controls.json'`, verify its SHA-256 as `89f921b82687330bed220e7af176f34d62226b01e73a18c93968bbfe50135fea`, then parse with `json.loads`. Only the following table contains geometric indices.

```text
data["SM_BaseBody"]["Tarin_UpperOrbitalFoldAndBrowPlane"] = 138 original native vertex ID rows with signed WORLD XYZ integer micrometres.
```

Add precisely this editable value-1 shape key relative to existing Basis. Initialize it from the existing Basis. Apply each verified world vector in metres through the inverse object world 3×3 transform. Maintain all old keys and strengths, topology, transforms, UV maps, weights, materials, face accessories and costume. Do not transcribe arrays or open other inputs. The only approved mesh scope for this candidate is `SM_BaseBody`. Render the nine existing matched camera views through Blender MCP for adjudication by three fresh independent GPT-6.2 Sol sessions. The geometric and rendering evidence is recorded in `face-native-c121-supratarsal-plane-selection.json`.
