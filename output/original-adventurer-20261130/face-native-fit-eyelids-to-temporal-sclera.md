# Tarin Vey curved sclera and fitted orbital lids

Open native checkpoint `ckpt_121` with SHA-256 `583ea94e47b7026bf8cd95c12b1cfd14ba2bb12b27821efa9ad04f1f0f4c4c9a` in the existing OpenCode character-artist and sculpting workflows with Blender MCP. Rebuild the transition from the mounted globes to the lid planes without changing gaze or eye spacing. The Blender study fits the eyelid cross-section to the actual curved lens. It seats both iris poles 1.93 mm posteriorly and rolls the lateral sclera gently into the side of the socket. Its attached visible eye surface is preserved. In pure profile the smaller globe exposure falls by at least 16.0 mm². The far eye retains at least 89.8 mm² of connected visible aperture in the test. Preserve the solved corner tissue, warm amber materials and fully sealed mouth.

Read exact file `face-native-c121-conforming-socket-and-scleral-roll-controls.json` in the native Blender Python code. Verify its SHA-256 `e4a8697a3178435b98784dea93e7ee6bb8f31ae3ae99359d79dc392f77a1b26b` and parse with `json.loads`. Resolve with `Path(bpy.data.filepath).resolve().parents[2] / 'face-native-c121-conforming-socket-and-scleral-roll-controls.json'`. These are the only available geometry tables.

```text
data["SM_BaseBody"]["Tarin_CurveFittedOrbitalLids"] = 417 original native vertex ID rows of signed integer WORLD XYZ micrometres.
data["SM_Eye_Seated_L"]["Tarin_TemporalConformingSclera"] = 834 original native vertex ID rows of signed integer WORLD XYZ micrometres.
data["SM_Eye_Seated_R"]["Tarin_TemporalConformingSclera"] = 834 original native vertex ID rows of signed integer WORLD XYZ micrometres.
```

Add exactly the named active key to each listed mesh relative to its existing Basis. Initialize from that Basis. Convert the vectors to world metres, apply each through the inverse object world 3×3, and set the new key to value 1.0. Use each eye’s full independent per-vertex table. Preserve every existing key, shape, transform, weight, mesh count, topology, UV map and material. The mesh scope is precisely the three named meshes. Do not transcribe arrays or open other inputs. Produce the established nine camera views. Only the subsequent three fresh independent GPT-6.2 Sol sessions assign the visual outcome. `face-native-c121-conforming-socket-and-scleral-roll-selection.json` records the measured transition and diagnostic renders.
