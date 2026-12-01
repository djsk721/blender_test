# Tarin Vey outer eyelid returns

Resume native `ckpt_119` with SHA-256 `a610882b40d111646cae9fbceb9a3e49c7bcadcba5270a680e2910b3e1d90dbc` using the existing OpenCode character-artist and sculpting Skills and Blender MCP. The latest blind reviews still see a dark notch where the outer skin should join around the globe. The anatomy is shaped to make the upper rim easier to read and to join the outer tissue without losing the amber gaze. At calibrated native stations, the expected lid return gave way to skin more than 10 mm behind the nearby surface. This measured fit joins the lateral skin through the outer corners and smooths its transition onto the temple and cheek. It covers 119 of 268 previously deep terminal samples with shallower surface tissue. The corneas, ambers, spacing, gaze and original oral closure are protected.

Read `face-native-c119-outer-canthal-bridge-controls.json` directly in the native Blender Python work. Its exact SHA-256 is `10423ce0c39ad0e822a275fd2bba185050651314f72221b0a45d6cb1524b9fcb`. Resolve it with `Path(bpy.data.filepath).resolve().parents[2] / 'face-native-c119-outer-canthal-bridge-controls.json'`, verify its bytes, and then parse them with `json.loads`. The precise native control table is:

```text
data["SM_BaseBody"]["Tarin_JoinedOuterCanthalTissue"] = 226 native vertex ID rows of signed WORLD XYZ integer micrometres.
```

All sibling keys are metadata. Add precisely the named editable key to `SM_BaseBody`, relative to the existing Basis. Initialize it from that Basis, transform each named world-space vector converted from micrometres to metres through the inverse object world 3×3, and set the new key to value 1.0. Preserve every prior key and active value, original topology, UVs, mesh weights, materials and other parts. Do not copy the rows by hand or open unrelated files. Keep original world transforms and use the nine existing locked production views. Score only through the three separate blind GPT-6.2 Sol review sessions in the native workflow. See `face-native-c119-outer-canthal-bridge-selection.json` for the measured outer canthus closure and shape validation.
