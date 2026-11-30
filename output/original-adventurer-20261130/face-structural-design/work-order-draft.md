# Tarin Vey — Anterior Face Rebuild Work Order

**Rebuild the face from the clean native skin, not from the last eye weld.** Resculpt the brow, orbit, cheek, nose, mouth and jaw as one continuous volume on Tarin’s existing body mesh. Preserve the contiguous head, neck and body, all production object names, the approved 1.79 m A-pose silhouette, hair, ears, costume and palette. This is a modeling checkpoint for independent review, not asset approval or authorization to begin rigging, texture work or export.

### Art direction

Use the Zelda sheets only as benchmarks for readable planes, clear feature hierarchy and consistency across angles. Tarin’s prior face establishes identity and silhouette; the retained face and last weld show what not to carry forward: eyes that read as inserts at three-quarter, a bulbous nose isolated from the cheeks, and a nearly straight mouth seam on a blocky lower face.

Aim for an alert, composed young adult. Give him a firm brow shelf that turns into recessed sockets, a high cheek plane that supports the lower lids, and a broad nose with a shallow bridge bump and alae that blend into the cheeks. Raise and shape the mouth on a shallow, rounded muzzle: a defined upper lip, fuller lower lip and soft corners that turn back into the cheeks. Separate the chin pad from the lower lip with a shallow break, then carry its rounded-square corners back into the jaw and neck. The right-brow scar stays small and pale; it should interrupt the brow without competing with the eyes.

### Landmark targets

Approximate world-space mm; forward is **−Y**. Treat the proposed depths as blockout targets, not measurements of the source. Preserve the outer silhouette if a target conflicts with it.

| Feature | Front | Side / depth |
|---|---|---|
| Brow and eyes | Pupils X ±32, Z 1656. Inner/outer canthi X ±16–17 / ±47–49; opening 10–12 high. Brow crest Z 1673–1679. | Seat globes under the brow. The cornea can crown within the opening; peripheral sclera must disappear behind both lid returns. |
| Cheek and nose | Cheek apex X ±52–58, Z 1632–1640. Alae X ±19–21. Tip Z 1614–1617. | Cheek apex Y −65 to −70. Nose tip Y −93 to −96 (retained: −97.4). Bridge bump 1–2 forward of the local root-to-tip slope. |
| Mouth | Central seam Z 1583–1585, up 4–6 from retained; corners X ±25–27. | Central seam Y −77 to −81; corners turn back 8–10. Keep the lower lip distinct in profile without projecting it past the upper lip. |
| Jaw and chin | Jaw corners X ±44–49, Z 1562–1570; chin shoulders X ±17–21. Chin base Z 1540. | Chin pad Y −69 to −74 around Z 1552; roll the underside back into the existing throat rather than leaving a vertical chin wall. |

### Native Blender construction

1. **Checkpoint and isolate.** Save a versioned rollback and make a single-user working duplicate. Record raw mesh, Basis, relative-key parents, masks and drivers, and the approved shape-key mix **before modifiers**. Confirm vertex correspondence; never use a subdivided or posed mesh as an index source. Lock the comparison cameras and lights before editing.
2. **Reset the whole anterior region.** Start the brow-through-chin core from the verified clean native coordinates, including original sockets and lips. Blend to the approved pose across several quiet perimeter loops at the forehead, temples/preauricular cheek and under-jaw. Lock the outer loops, ears, cranium, neck and body. In native Edit/Sculpt Mode, use broad Grab and Clay forms first: establish cheek width and jaw taper, then brow/orbit depth, nose-to-cheek transition and muzzle projection. Only then resolve lid thickness, canthi, alae, lip rolls and chin crease. Fit the existing eye objects as complete globes inside the built sockets; no lens plates or separate lid strips.
3. **Make the remodel the neutral.** If native loops hold, retain vertex order, UVs and groups. Zero legacy facial deltas in the rebuilt core and feather that removal through the transition. Reconstruct each key from its actual relative parent; account for surviving contributions in the transition so the evaluated neutral matches the sculpt without double application. Keep non-face keys and drivers intact. If native loops buckle or cannot form proper returns, retopologize **only** the anterior region: continuous blink rings, at least three mouth loops, and a jaw flow into the existing neck. Replace the old faces and weld one-to-one at the locked border. Explicitly map untouched vertices and their data; do not reuse old key indices on new topology. No overlay shell or whole-body remesh.

### Evidence for review

- **Geometry:** Report landmark and mesh-count deltas. Verify one closed skin, intact native recesses, clean normals, no duplicate or intersecting faces, and no change outside the edit boundary. Section medial, central and lateral lid contacts: check continuous returns and no daylight, exposed rims or globe breakthrough. Remeasure both quarters against 6.3/12.5 mm using the same diagnostic; lower numbers alone do not qualify.
- **Visual:** Compare matched clay and existing-material views in front, profile and both three-quarters, plus full-body silhouette overlays. In clay with eyes hidden, the socket and cheek must already read as connected anatomy. With eyes visible, neither quarter may read as an insert. The lips and chin must separate in clay without tint or a dark seam.
- **Distinguishing test:** The changed brow-to-cheek and nose-to-jaw volumes must be evident across angles with the legacy facial layers out of play. If the visible improvement is confined to the lid edge or chin, it is another patch.

*The four workflow skills loaded; access to their staged reference files was denied.*
