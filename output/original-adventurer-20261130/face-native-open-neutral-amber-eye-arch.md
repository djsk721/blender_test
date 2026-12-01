# Tarin Vey neutral eye arch

Use native `ckpt_121` with SHA-256 `583ea94e47b7026bf8cd95c12b1cfd14ba2bb12b27821efa9ad04f1f0f4c4c9a` through the existing Blender MCP and OpenCode character-artist and sculpting workflows. The visual reviews describe a pinched gaze and eyelids that flatten into the cheek. The present geometry adjusts the upper and lower curvature to a higher readable neutral arch, with its corner skin returns and recessed mounted ambers preserved. The diagnostic frontal aperture area grows by approximately 16.2% at the smaller increase of the two eyes. The original iris centers and materials stay fixed. Preserve the underlying face, eyelid corners, brows, scar and mouth. This is Tarin's original independent anatomy.

Read `face-native-c121-eye-arch-proportion-controls.json` directly from native Blender Python via `Path(bpy.data.filepath).resolve().parents[2] / 'face-native-c121-eye-arch-proportion-controls.json'`. Verify its bytes against SHA-256 `44b21a6c7328a5d98cc8f2218aa2d1f7e944eff2cfd652473a9a4f26e685c5c4` and parse with `json.loads`. Use the following precise native body table.

```text
data["SM_BaseBody"]["Tarin_OpenNeutralEyelidArch"] = 293 native vertex ID rows of signed integer WORLD XYZ micrometres.
```

All sibling keys are metadata. Add precisely this one editable key relative to the existing Basis, initialize it from the existing Basis, apply the verified world vectors in metres through the inverse object world 3×3, and set its value to 1.0. Preserve all existing editable keys and strengths, topology, skin weights, transforms, UVs and materials. Do not transcribe arrays or open other inputs. Keep all other meshes as authored and scope only `SM_BaseBody`. Render the nine fixed comparison views in Blender MCP and let the three independent GPT-6.2 Sol sessions assign the visual outcome. See `face-native-c121-eye-arch-proportion-selection.json` for measured visibility and mesh state.
