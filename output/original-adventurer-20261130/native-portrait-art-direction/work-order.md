# Tarin Vey — Native Blender work order

**Direction: let the cheekbone carry the socket.** Build a broad cheek plane that turns into the temple and supports a recessed, rounded lid wrap. Carry that plane down into a softer cheek, then turn it again around the mouth. Tarin should look quietly alert: steady eyes, relaxed inner brows, closed lips with a slight lift at his left corner. Use the artworks only as a bar for readable planes and soft highlights.

### Branch decision

| Visible sheet | Shape evidence |
|---|---|
| **057** | The cleanest forehead-to-cheek transitions and clearest lip projection in profile. The front still reads flat through the cheek, and the nose hangs low. |
| **076** | The three-quarter cheek crest gives the orbit more structure, but the under-eye highlight isolates it as a pad. Take the crest placement, not the pad. |
| **080** | The brow and lower pad frame the eye more heavily without giving the lid a readable roll. The mouth still reads mainly as a line. |
| **081** | The same shelf and cheek-to-mouth blend remain in clay; the material view makes the eyes clearer without resolving those masses. |

**Branch from 057 for shape, c091 for editable geometry.** The 069/088/092/093 sheets aren’t visible here; the reported seating and seam fixes are engineering evidence, not shape evidence.

### Producer sequence

1. **Archive and baseline.** Keep the source `.blend` files untouched; deep-copy c091 into `COL_Tarin_FaceWork`. Record world landmarks, mesh counts, shape keys, UVs, weights and modifier state. Lock existing ortho front, right side and three-quarter cameras, crop, lights and exposure. Keep 1.79 m scale, adult proportions, chin/jaw silhouette, rounded ears, rightward hair sweep, warm umber, amber eyes and right-brow scar. No texture changes or base triangle increase on the preferred route.
2. **Separate correction from distortion.** On the copy, pin c091’s aperture, inner returns and all three repaired joins plus one support ring; feather over the next two rings. Keep both eye transforms and the coupled 2.10 mm seating as recorded, not as a new clearance target. If native IDs and connectivity match, blend toward 057 by vertex correspondence only outside that mask to retire the later shelf and lower-pad buildup. Otherwise use 057 as a visual target; no nearest-surface transfer across the sockets.
3. **Sculpt primary masses on the cage**, using Grab, Clay and soft Scrape with X symmetry. Targets are world-mm starting deltas from the reset cage; −Y is forward, +Z up. Over a **25–35 mm** falloff, ease the brow shelf **2–4 mm +Y** into forehead and temple. Set the cheek crest below and lateral to the outer canthus **3–5 mm −Y**; take the medial pad **2–3 mm +Y**, blending down toward the mouth corner and back toward the ear root. Keep the cheek-to-mouth turn broad, not a groove. Raise tip and alar floor **3–4 mm** over a **15–20 mm** falloff; keep alar width and the shallow bridge break.
4. **Resolve the roll and mouth.** Shape a convex upper lid into a recessed fold over **6–9 mm**; taper the lighter lower roll into the cheek over **8–12 mm**, without trenching either canthus. Build **1.5–3 mm** forward lip relief, fuller below, fading into the corners and chin over **10–15 mm**. Add corner asymmetry last. Use low subdivision for inspection; no global remesh. If loops pinch, redirect only the offending quad strip outside the protected joins; retain blink loops and three loops per lip. Preserve the exact source and patch boundary; transfer affected corner UVs, weights and key deltas locally and verify untouched data exactly.

### Before blind review

After primary and secondary passes, compare locked clay and unchanged-material sheets at full and thumbnail size. Maintain neutral gaze and far-eye occlusion in profile. In matched world sections, require **≥4 mm more crest-to-pad depth contrast** than the reset cage and one continuous lower-lid turn without a second bulge. Verify seating using c091’s measurement, unchanged seam connectivity, and zero unintended triangle intersections on evaluated skin, eyes and oral meshes. Require zero enamel first hits in all three views. Reopen the editable `.blend` and hand off sections, overlays and geometry logs.
