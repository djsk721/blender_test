# Tarin Vey retained mouth backing closure

Carry these four points when starting from the already repaired mouth of `ckpt_105`, `ckpt_108`, `ckpt_111`, or `ckpt_112`. For work seeded by `ckpt_103`, first transfer and verify the saved 87-point combined C104/C105 mouth key from `face-native-reconstructed-eye-cheek-and-brow.md`. The raw C103 mouth has 51 strictly measured crossings and uses a different seam. The later mouth already fixed those crossings, but leaves 11 missing foreground samples in the fixed fine lattice at a shallow upward angle. Directly comparing the same camera rays on all five saved scenes distinguished the inherited gap from the orbital sculpt.

Use the native Blender work order and existing connected skin object `SM_BaseBody`. Each field is one original vertex ID and its world X,Y,Z motion in micrometres. Use the inverse world 3×3 to map this to the local Basis-relative coordinate. Add one new active shape key, initialise all other controls from Basis and retain the original topology, lips, UVs and other keys.

```text
8855,0,0,95 9381,0,0,76 9202,0,0,88 8869,0,0,36
```

Blender MCP replayed this exact rounded table in memory on every affected saved source. All 11 fixed rays hit the backing at shallow depth again. The seven guarded views, containing 49,049 local samples per source, showed no newly exposed depth gap. No new nonadjacent mesh overlap or motion outside the four controls was found. The three associated evidence hashes and each reopened checkpoint measurement appear in `face-native-mouth-four-control-closure-selection.json`. Verify these observations again against the next actually saved candidate. The face acceptance gate still requires a successful independent review.
