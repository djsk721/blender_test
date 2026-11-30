# Execution and provenance for the anatomical guide work order

Use the verified checkpoint `ckpt_043` (`9360de99885249934041e14781f04fa692bee436ac9f5fb78bf73cb536c9f5ef`). The original direct asset author is this native Sol producer session. Scope production to the existing `SM_BaseBody` only and preserve both globe meshes bit for bit. No backup object should persist in the Blender scene. The existing saved checkpoint is the rollback, and native scratch arrays may be used to plan the new mesh.

Use the native Sol anatomy brief below as design direction. The specified silhouette, fixed scene and render camera views are already active. The two head libraries were inspected on read-only copies for anatomical relationships. No library import is permitted in the production code. Artistic depth targets must remain Tarin-specific. The housing frame and exact surviving skin stay fixed. The planner's seam-normal numbers are diagnostics and quality targets; do not reject a valid geometry save solely for a measured healthy corner with a normal delta consistent with the old anatomical fold. Keep a capture of old and new normals and contour measurements for review. Temporary expression checks can be performed on a disposable/reverted copy when an appropriate facial key already exists. The core assignment is an evaluated, neutral, editable face. The existing workflow controls actual acceptance and remains blind, with only anonymously labeled new renders and the benchmark references in each GPT review.

Three native transition disks are given below. Validate source topology and exact ordered boundary in Blender first. Protect both brows, the broad skin around nose, the external ears and scalp, the full body and all non-body meshes. The narrow sites below permit three workable local patches that share no source faces. The rim is irregular and may reverse near a polar angle. Use a constrained triangulated transition around structured inner strips or an equivalent explicit positive-winding collar. Do not ordinal-pair a jagged irregular outer ring with ordered inner rings. Use exact retained rim coordinates and outward-normal orientations. Match existing boundary derivatives from two outside rows, as checked in the real 40-edge lower patch. Interpolate from the actual frontmost original visible triangles for new UVs and neutral-to-key data, preserving exact original valid UV loops, material indices, weights, all existing relative keys and the evaluated body on fixed sites. Before any replacement compare strict planar triangle/strip winding and overlaps, then join and count each directed boundary edge. Validate exact kept positions and confirm all output body topology is closed and correctly wound.

The old face has too much lower projection. At Z1560 near X0 the retained chin was Y −89.04 mm and the latest lower-only candidate was Y −90.15 mm. The animation anatomy guide had center chin depth near Y −67 mm with its lip peak near Y −80 mm in the same normalization. Use relative shape: Tarin's jaw broad below the mouth can be slightly deeper behind the central lip to improve the labiomental turning plane; aim for a broadly supported chin near Y −83 to −87 mm across a wider, rounded pad, rather than more protrusion in the center. Preserve full jaw width above and restore breadth low. Put the actual closed mouth around Z1582–1584 mm, with joined corners and full skin crests primarily shaped in X/Z and Y. Aim for a natural gradient from central lips towards corners past X ±16 mm. Use the guide's rolling relative contours, keep real closed neutral lips, and hold jaw motion weights for rigging. Maintain the healthy weld from the lower-face experiment by solving depth with exterior derivative constraints.

For eye coverage, the retained full view measured approx 160 mm² at the intended narrow apertures. Preserve the real unchanged amber optics while building anatomically distinct upper and lower wrapping with broad support from the original outer rim. Use a shallow corneal overlap along the physical border and a smoothly continuous support surface. Verify all actual axes with the new skin and unchanged optical meshes: one silhouette region per eye where visible, no detached sclera or contradictory surrounding lid edges. Record local evidence from the exact Blender geometry. Produce through the existing native execution entry point and submit the same nine views for three fresh blind Sol reviews. Do not supply the reviewer with provenance or older reports.


## Native GPT design and visual reference notes

# Producer work order — Tarin Vey face rebuild

**Branch from `ckpt_043` and rebuild the facial support volumes before refining the feature edges.** Keep the existing cheek, nose, and jaw topology wherever it can carry the new forms. Replace only the two local eyelid bands and the mouth–chin patch with editable quad strips. This addresses the unsupported lids, slit mouth, and pointed chin without another whole-face weld. `ckpt_056` is the lower-face seam comparator, not the continuation source: its 818-face weld improved the median rim step from 6.64° to 4.05° without fixing the read. Use `ckpt_057` as regression evidence, not as a source of correction keys.

## Reference read

| Area | What the views show | Direction for Tarin |
|---|---|---|
| Eyes and cheeks | The stylized head has a tall aperture and broad lower orbital shelf that rolls into the cheek. The animation study has a much narrower opening, but its upper lid still has a visible edge and hood; the lower lid blends into the malar volume rather than tracing a separate ring. At \|X\| = 32 mm, the sampled openings span **21 mm** and **8.5 mm** respectively. | Use the animation study for aperture and globe wrap, and the stylized study for the broad cheek transition—not its exposed-eye proportions. |
| Nose and lips | Both guides turn the nose wings under into enclosed nostril shadows and blend their outer edges into the cheek. The stylized head makes the closed lip pads obvious from three-quarter; the animation study shows that a quieter contact line still reads when the lower lip rolls into a shallow break above the chin. In the animation study, the midline at Z1590 sits about **4.9 mm** ahead of Z1581, and the chin at Z1575 recovers about **1.8 mm** from that recess. | Keep Tarin’s broad, shallow-bridged nose. Give both lips volume rather than deepening the slit. Use relative profile relief, not the guides’ absolute Y coordinates. |
| Jaw and neck | The stylized profile shows a distinct under-chin turn; the animation profile carries a longer mandibular underside into the throat. The Tarin corrections add local relief without making the chin read as a broad terminal plane. | Carry width into two rounded chin corners, then turn under into the existing strong neck. Don’t thin the neck to reveal the jaw. |

Use the four Zelda images as a quality bar for clean shape hierarchy and legibility across views, not for likeness, eye size, ears, or palette. The six CC0 views are read-only anatomy studies at 64 mm globe spacing. Import neither head. First-hit jumps through an aperture or beneath the chin are visibility changes, not measurements of tissue thickness or surface slope.

## Build sequence

1. **Prepare and lock the baseline.** Save an editable `ckpt_043` branch with a hidden, single-user backup. Audit `GEO-body_male_stylized` in rest and evaluated states: transforms, active keys and modifiers, topology, UVs, weights, eye centers/radii, and frozen vertex IDs. Work in body-space millimetres, −Y forward and +Z up; do not apply global transforms or reuse the sharply localized face corrections. Lock both globes at their audited coordinates near X ±32 / Z1656 mm, plus the exact upper/lower body, neck below the jaw transition, ears, right brow scar, hair, attire, A-pose and 1.79 m top-of-hair height. Lock the review cameras, lighting, exposure and framing before editing. Keep existing texture resolutions and materials; budget roughly the `ckpt_056` lower-patch scale and no more than **2,000 net added runtime triangles** across the face.

2. **Block cheek, jaw and nose support on existing skin.** On a masked working duplicate, use broad Grab-style moves and low-strength Clay/Inflate at base density or Multires 0–1 to establish a single malar roll from lower orbit into cheek. Start with **1–2.5 mm** of forward support where the lower orbit is hollow; check oblique sections for a shelf, hollow or second ridge. Shape the broad alar turn and nostril return on existing loops; keep alar width within **±5%** of `ckpt_043`, and aim for **1–3 mm** of shallow dorsal convexity above the root-to-supratip chord. Judge the wings from three-quarter and below: no pinched groove, detached bulb or open triangle fan. Block both chin corners and the under-jaw turn now, with the lower neck pinned. No Dyntopo, remesh, or crease brush to manufacture definition.

3. **Fit the orbital strips to the existing globes.** Build a rounded lid margin and inner return, two upper support rows, one to two lower rows, and a full orbital transition into brow and cheek. Keep poles out of both canthi. In globe-centred sections normalized by the audited radius, target **8–10 mm** of central opening at \|X\| ≈ 32 mm and **150–185 mm²** of frontward visible globe per eye, measured on the same orthographic first-hit grid as the baselines. Start with **1.2–1.8 mm upper** and **0.8–1.4 mm lower** lid-margin thickness, measured in sections normal to the margin. Keep the upper hood, dark amber iris and rounded pupil readable; don’t move or scale the eyes to meet the area target. Reject daylight under the margin, globe penetration, or a detached lower rim in profile. Test a temporary blink before locking the strip.

4. **Build the mouth and chin as one local patch.** Use three deformation rows per lip, commissure flow toward the jaw, and separate chin and jaw loops. Carry the upper and lower rolls into the corners and turn them into the existing mouth interior, or a shallow local pocket if none exists. Keep the lips visually closed with a **0–0.3 mm** contact-line separation, no through-gap or interpenetration, and **3–5 mm** of lower-lip-to-labiomental relief at centre. Do not weld the opposing lip rows or paint in a line to rescue flat geometry. Keep menton near **Z1540 mm**. On the isolated front chin contour, target at least **15% more width than `ckpt_056` at menton +4 mm**, keeping the upper jaw width within **±3%** of `ckpt_043`. Confirm in profile that the underside turns into the unchanged throat without a notch.

### Join each strip to the actual mesh rim

Cut on existing edges outside the feature crease and retain the ordered rim IDs and at least two untouched exterior rows. Register the strip by landmarks and arc length, with **one-to-one boundary correspondence**; don’t circularize or resample the retained rim. Fit a local tangent plane from the exterior rows and use its inward cross-rim direction and local spacing to place the first interior row. Use a cubic Hermite collar over **3–5 rows**, matching position and tangent at the outer edge and joining to the sculpted inner rails. Fair only the free interior rows. Where the collar folds or bunches at a concavity, widen or reroute it rather than smoothing the landmark away. Weld by correspondence, not by global merge distance or custom normals.

## Independent review package

- **Geometry:** For each orbit, prove **one edge-connected patch and one genuine closed weld seam**: one connected seam cycle, degree two at every seam vertex, and exactly one retained and one replacement face on every seam edge. Distinguish this weld from the intentional lid aperture. Save normalized sections at the globe centre and toward both canthi with the inverse mapping to unchanged body coordinates. Report frontward areas for both eyes on the same grid; the former **~340 mm²** exposure must not recur.
- **Continuity and preservation:** Measure geometric face-normal steps on the exact welded edges: **median ≤4°, P95 ≤10°, max ≤20°**. Supply a heat map so a local failure like the old **88°** lower-cheek transition cannot hide in the median. Check base and evaluated meshes for folds, duplicate or internal faces, unintended boundaries and intersections. Verify zero position or connectivity changes on frozen geometry by mapped ID. Check local UV and weight continuity and test blink, lip seal/smile, and jaw open on a review copy.
- **Visual gate:** Submit matched clay and material face views—front, profile and three-quarter—beside `ckpt_043`, `ckpt_056` and `ckpt_057`, plus the unchanged full-body A-pose views. The reviewer must see supported hooded lids, a continuous cheek, distinct nose wings, two closed lip volumes and a tapered-square chin **in clay**, not just better seam statistics. Aim for **at least 72** on the same rubric as a meaningful gain over 66, with explicit independent face approval. Keep the existing output stages; carry forward UV/texture and rig checks, idle/walk/run and clearance sampling, Blender reopen, and clean GLB reimport. The producer submits evidence only; independent review owns approval and release.


## Blender-verified exact source cuts

### positive X eye

Source faces (453) as inclusive index ranges

`307,311-312,318,321-322,325-326,343,346,350,352,369,376,382-384,426,529-539,541-557,559,561-569,571-573,576-583,585-587,597-603,615,620-645,647-676,681-686,737,740-743,748,750,1271-1440,1823-1827,1829-1833,1837-1842,1845-1848,1851-1966`

Ordered perimeter (42)

`[363,381,812,817,591,679,687,704,692,684,702,706,683,695,605,589,590,374,431,376,442,372,380,720,1915,367,418,409,1927,365,368,399,364,629,481,613,600,593,615,594,370,710]`

### negative X eye

Source faces (453) as inclusive index ranges

`6557,6561-6562,6568,6571-6572,6575-6576,6593,6596,6600,6602,6619,6626,6632-6634,6676,6779-6789,6791-6807,6809,6811-6819,6821-6823,6826-6833,6835-6837,6847-6853,6865,6870-6895,6897-6926,6931-6936,6987,6990-6993,6998,7000,7521-7690,8073-8077,8079-8083,8087-8092,8095-8098,8101-8216`

Ordered perimeter (42)

`[6692,6710,7103,7108,6920,7008,7016,7033,7021,7013,7031,7035,7012,7024,6934,6918,6919,6703,6760,6705,6771,6701,6709,7049,8129,6696,6747,6738,8140,6694,6697,6728,6693,6958,6810,6942,6929,6922,6944,6923,6699,7039]`

### mouth and chin

Source faces (818) as inclusive index ranges

`204-206,208,214-218,220-231,233-240,246-254,259,272-280,289-293,296-297,302-303,389,392-393,397,399,401,407,416-421,470,479,481,646,688-701,734,736,738,1484-1690,1702-1717,1728-1822,6454-6456,6458,6464-6468,6470-6481,6483-6490,6496-6504,6509,6522-6530,6539-6543,6546-6547,6552-6553,6639,6642-6643,6647,6649,6651,6657,6666-6671,6720,6729,6731,6896,6938-6951,6984,6986,6988,7734-7940,7952-7967,7978-8072`

Ordered perimeter (40)

`[226,455,457,449,451,447,454,798,6783,6776,6780,6778,6786,6784,6555,6794,6788,6587,6588,6642,6882,6879,6876,6561,6624,6797,6791,799,462,468,295,232,547,550,553,313,259,258,459,465]`
