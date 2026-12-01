# Tarin Vey temporal crop and nape fit

Open native Blender checkpoint `ckpt_125` with SHA-256 `4ab77d80120b857b5109e662661a0b1f4cf196fb11fa9c2d94686bb41c36fe73` in the existing native character-artist and sculpting workflows and Blender MCP. The head review flagged gaps and scalloping in the short temple hair near the ear. This carefully isolated fit reforms the wearing edge of the CroppedScalp mesh and adds coverage on 22 measured stations around the temple and rear-ear roots. The clamp keeps actual ear visibility constant across the side and three-quarter checks and preserves the crown height, asymmetrical hero curl, scalp outline, existing optics and native face entirely. Maintain all protected hair rolls, ears, body, rendered pose, lights and equipment.

Read `face-native-c125-temple-and-nape-controls.json` from native Blender Python using `Path(bpy.data.filepath).resolve().parents[2] / 'face-native-c125-temple-and-nape-controls.json'`. Verify SHA-256 `c7d0640fce0b90b810836357edf70a24af8e5fb6ee2de172eb94dbc131fd50e5`, then call `json.loads`. The single editable native table is:

```text
data["SM_Hair_CroppedScalp"]["Tarin_TempleCropAndNapeFairing"] = 547 native vertex ID rows of signed world XYZ integer micrometres.
```

Sibling keys are metadata. Add the named shape key relative to the existing Basis. Initialize it from Basis and add the world vectors converted to metres through the inverse object 3×3. Set it to 1.0. Preserve the entire previous shape stack, mesh identity, vertex ordering, vertex groups, transforms, parent, UVs and material. Scope the edit only to `SM_Hair_CroppedScalp`. Do not rewrite input data or read other inputs. Use the nine fixed Blender comparison views and three fresh independent GPT-6.2 Sol reviews. The Blender measurement summary is `face-native-c125-temple-and-nape-selection.json`.
