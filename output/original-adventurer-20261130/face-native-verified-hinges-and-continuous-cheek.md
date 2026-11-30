# Tarin Vey measured eyelid seam repair and cheek transition

Use actual Blender checkpoint `ckpt_090` (SHA-256 `5f8cd0fb2bce01f48925d4916ce5ab04bf8e1b8eb91b968e4086c9fcb5fad8e9`) with native OpenCode character and sculpt skills and Blender MCP. Scope `SM_BaseBody` only. The prior independent scores were 68, 66 and 65. All reviewers still see a pinched or projecting lid and a raised lower orbital pad. The latest specific seam key was literally identical to Basis. Produce real edits. Preserve current optics and color, the verified scleral cover that eliminated all detached glints, taper of the jaw, scar, silhouette, all outside topology, UVs, original source keys and their values. Preserve the narrower upper-lip landmark, the measured high cheek and the underlying design. Keep the inactive c089 trial keys inactive. Do not bake or erase any old data. Use separate editable deltas for the proven seam changes and the visible cheek shape.

## Transfer the tested cheek-side socket corrections onto the real mesh

Use the exact current evaluated source vertex coordinates. Apply the bench-tested Blender world-space millimetre deltas below with the inverse object's world 3x3 transform as a new additive relative key with Basis as parent. Check indices and current coordinates against the supplied snapshot or live sampled meshes. The deltas are not moves of the eye surfaces. Keep all three inherited edge endpoint pairs fixed. Compare current vs simulated native face polygon normals and actually reevaluate after writing the key. Do not run a generic search that can silently choose an empty candidate. Scope the correction to the proven indices. On this fixed mesh small changes in evaluated triangulation of a source polygon are permitted, but actual connectivity, vertex inventory and UVs must remain exact. Report registered normals, signed widths and explicit nonzero displacement.

The joint simulation `face-native-outer-seam-support-relaxation.json` found a combined solution with **nine edited native controls**, no new nonadjacent crossings, no new neighboring folds under the measured test, and **identical visible area and zero islands through all eight meaningful cameras** on a 0.15 mm perspective grid. A one-control change to each outer hinge failed because it moved the folds to its neighboring faces. The final list deliberately includes those supporting vertices.

- Outer L [10461,10521] changed from 101.09° to 22.49° in the in-memory Blender simulation. The moved free rows occupy 0.359 mm into the inherited patch.
- Outer R [9106,9166] changed from 100.26° to 20.42° in the in-memory Blender simulation. The moved free rows occupy 0.323 mm into the inherited patch.
- Inner R [8788,8789] changed from 104.41° to 28.88° in the in-memory Blender simulation. The moved free rows occupy 0.510, 0.887 mm into the inherited patch.


| Native control | Saved source world XYZ (mm) | Apply world ΔXYZ (mm) |
|---:|---|---|
| 8787 | (-45.164246, -44.508982, 1663.988829) | (-0.108983, 0.036135, -0.104547) |
| 8933 | (-43.539725, -48.380025, 1660.929322) | (0.038765, -0.035033, 0.085235) |
| 9575 | (-45.066789, -44.603873, 1662.198544) | (-0.111949, 0.036545, -0.106215) |
| 9580 | (-44.998568, -45.930732, 1663.101315) | (-0.527937, 0.175845, -0.508547) |
| 11558 | (17.394211, -57.295874, 1646.262884) | (-0.528138, 0.208519, 0.431061) |
| 11561 | (16.519204, -57.275530, 1647.458553) | (0.003627, -0.001706, -0.007272) |
| 11725 | (-17.771011, -57.470497, 1646.524072) | (0.013905, 0.004131, 0.015020) |
| 11730 | (-19.791765, -55.936571, 1647.166491) | (0.789711, 0.115741, -0.185013) |
| 11848 | (19.422354, -55.949584, 1647.053719) | (-0.310428, 0.171810, 0.211835) |

Apply this list directly. This is a proven successful solve of the three joints before production, and the final after-shape needs to maintain their improvement. The simulated protected face areas retained at least 54.9% of their starting area. They have coherent normals and preserve the approved silhouette. Measure native skin after the actual key before and after the separate cheek edit.

## Form an uninterrupted low lower lid and cheek transition

The reviewers are reacting to an actual reversal of lower-lid depth across the native skin sections. At X32 mm the source exposed lower rim is around Y−59.43/Z1648.6. Immediately below, Z1647 is Y−58.05, before the cheek goes forward again to Y−59.33/Z1644.6 and −60.35/Z1642. X29 has the same reversal (Y−59.00 at Z1648.6, −57.71 at Z1647, −58.96 at Z1644.6); X38 is shallower and lower at Z1647.8 (−57.08 vs lower rim −58.24 around Z1649.4). This creates a narrow isolated bulb and a second shadow. Build one visibly connected lower support plane, not another ridge. Use per-X specified section targets and physically interpolated derivatives, with central practical curves below. Do not displace the actual free edge or hidden globe cap.

- At X32 preserve the contour at Z1650.2/Y−58.10. Retain a fine rounded rim and taper into the cheek. A useful starting section across Z1648.6,1647.8,1647.0,1646.2,1645.4,1644.6 is Y about −59.18, −59.30, −59.44, −59.61, −59.77, −59.95 mm. Couple the last station to the original forward face around Z1642/Y−60.35. Keep adjacent tangents calm.
- At X29 use a comparable self-matched progression around Y−58.9 → −59.15 → −59.45 → −59.7 down from rim Z1648.6 to Z1644.6. At X38 keep the lower margin and use a gentler oblique gradient from about Y−58.19 around Z1649.4 through −58.35 at Z1647.8 to −58.8 around Z1644.6. Make continuous width from X26 to X43 and correct both sides with independently measured support. The actual mature cheek plane peaks laterally around X52/Z1634; preserve that broader cheek and keep the lower lid substantially quieter. Transition into it over connected exterior rows.
- Use only first-hit surface neighbors and forward facing shell. Hoist/smooth the low region under the true margin. If required shift the outer rounded crest rearward by up to 0.35 mm away from the contact edge to avoid layering another ledge. The second substantial change must be visible in fixed front and oblique clay. Do not overinflate it or flatten the whole orbit. Preserve the high curved upper hood and calibrate both canthi to the original contour, without adding isolated holes or scleral glints. Maintain the intentionally lower thickness of the lower lid and two readable different arcs.

The requested physical section targets are guides on real exterior surface position, not generic weight applied blindly to underlying vertices. Derive actual projected lower margin and supporting native curvature from Blender. Build a smooth interpolant/differentiable field through those visible sections with meaningful continuous normal turns and the original natural taper. Protect exact controls of the repaired joints and their major faces from this second key, or prove two edits compose correctly. Confirm the final expression of the seam repairs, both eyes' connected opening and pose. Preserve about 168–175 mm² main frontal eye opening per side, around 128–131 mm² on each near quarter, stable iris registration and no disconnected eye pixels. Measure at actual cameras: focus `(.00001372396946,.008266426623,1.640435379744)` m; front `(0,-.906681132317,.004317529202)`, mirrored quarter `(±.598409547329,-.670944037914,.008635058403)`, mirrored side `(±.906681132317,0,.004317529202)`. No lens or light changes. Capture the normal nine native Blender renders for three independent GPT-6.2 Sol reviews.
