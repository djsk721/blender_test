# Tarin Vey eyelid surface over the retained globes

Use the newly retained `ckpt_043`, SHA-256 `9360de99885249934041e14781f04fa692bee436ac9f5fb78bf73cb536c9f5ef`. Its three visual scores are 66, 66 and 63. It preserves the measured chin taper and the verified scalp-to-ear correction. Scope this pass to the existing continuous skin of the two eyelids. Keep both actual `SM_Eye_Seated_L` and `SM_Eye_Seated_R` meshes, iris assets, scar, hair, face shape outside the orbital cuts, nose, lips and full body intact. Avoid replacing the globes or executing a lens search during the body topology edit. A prior script in this combined scope exited Blender before it could save a candidate. Inspect any camera exposure on copied mesh data before committing if practical. The pipeline will independently review all nine views afterward.

A read-only Blender sample of this exact checkpoint confirms zero strict projected crossings in either of the retained 42-edge orbital boundary cycles. The left and right aperture samples are almost identical. At |X| 32 mm the visible globe spans Z 1651.5–1660.5 mm. Over 0.5 mm vertically just below the opening, the exposed skin section goes from Y −57.466 to −53.211 mm, a roughly 4.26 mm depth change. Just above the opening it goes from −54.845 to −58.611 mm, a roughly 3.77 mm depth change. The skin continues into the deep eye pocket, reaching around Y −33 to −34 mm at central Z 1654–1656 mm. In the rendered aperture this abrupt lip reads as a cut edge. Preserve the roughly 9 mm central visible height, near end around |X| 20–22 mm, and outer join around |X| 42–44 mm. Build smoothly rolled skin across the foremost 1–2 mm of each existing margin, then extend its blend several millimetres into the outer cheek and brow. Distinguish a raised upper hood and a shorter, rounded lower rim. Fit visible support to the actual first-hit surface of the untouched globe, with a thin edge that meets the lens consistently. Carry the skin behind it into a closed, smooth shared return. The center pupil and exposed sclera should retain the recorded gaze and continuous coverage without a visible return ridge.

When rebuilding the skin, use the exact independently measured cut sets below. Both sets have 453 faces. Do not derive one set by mirroring or adding index offsets. The earlier inferred set substituted 12 wrong faces despite symmetry. Build both planned triangulations before committing. Projected outer cycles were verified simple, but briefly reverse polar order, so connect independent interior and exterior contours by constrained triangulation with a validated positive projected area rather than ordinal pairing. Match fixed outer coordinates and tangents. Ensure no foldovers at the inner or outer corners. A deliberately shaped eyelid contour matters more than a uniformly raised band. Use the captured outside faces to seed local UV and material continuity. At a triangle touching several fixed border vertices, select the UV record for each loop's actual vertex from an adjacent surviving boundary edge or a per-vertex fallback. A strip edge record provides values only for its own endpoints. Preserve vertex groups and initialize all editable shape-layer coordinates consistent with the measured pose. Keep the graph one closed manifold. On the final exact body, verify that posed positions outside the orbital cut are unchanged.

Focus the code on the two joined skin surfaces. Avoid eye rebuild, object replacement, materials changes, hard depth clamps, or repeated rendering inside the producer script. If a robust sectioned repair can achieve the same continuous contact and rounded transition without changing topology, use it and measure the clearance and gradient around the corners. Use actual camera evidence to assess the visible improvement in the standard independent reviews.

## Fixed index data reverified on the retained mesh

### +X orbit

Cut face indices as inclusive integer ranges (singletons are literal):
307,311-312,318,321-322,325-326,343,346,350,352,369,376,382-384,426,529-539,541-557,559,561-569,571-573,576-583,585-587,597-603,615,620-645,647-676,681-686,737,740-743,748,750,1271-1440,1823-1827,1829-1833,1837-1842,1845-1848,1851-1966

Ordered 42-vertex outer boundary:
[363,381,812,817,591,679,687,704,692,684,702,706,683,695,605,589,590,374,431,376,442,372,380,720,1915,367,418,409,1927,365,368,399,364,629,481,613,600,593,615,594,370,710]

Index-pair reversals in polar projection:
[{"vertex_pair":[812,817],"polar_turn_deg":1.948},{"vertex_pair":[591,679],"polar_turn_deg":3.849},{"vertex_pair":[481,613],"polar_turn_deg":1.903},{"vertex_pair":[594,370],"polar_turn_deg":2.365}]

### −X orbit

Cut face indices as inclusive integer ranges (singletons are literal):
6557,6561-6562,6568,6571-6572,6575-6576,6593,6596,6600,6602,6619,6626,6632-6634,6676,6779-6789,6791-6807,6809,6811-6819,6821-6823,6826-6833,6835-6837,6847-6853,6865,6870-6895,6897-6926,6931-6936,6987,6990-6993,6998,7000,7521-7690,8073-8077,8079-8083,8087-8092,8095-8098,8101-8216

Ordered 42-vertex outer boundary:
[6692,6710,7103,7108,6920,7008,7016,7033,7021,7013,7031,7035,7012,7024,6934,6918,6919,6703,6760,6705,6771,6701,6709,7049,8129,6696,6747,6738,8140,6694,6697,6728,6693,6958,6810,6942,6929,6922,6944,6923,6699,7039]

Index-pair reversals in polar projection:
[{"vertex_pair":[7103,7108],"polar_turn_deg":-1.948},{"vertex_pair":[6920,7008],"polar_turn_deg":-3.852},{"vertex_pair":[6810,6942],"polar_turn_deg":-1.903},{"vertex_pair":[6923,6699],"polar_turn_deg":-2.365}]
