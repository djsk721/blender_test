# Tarin Vey orbit rebuild with separate outer and inner constraints

Start from retained `ckpt_027`, SHA-256 `cad22fd278725df4ef6f2b054228e97af506107bec4268f8e339e4f369c03152`. This is an eyes-only repair. Preserve the retained closed mouth, lower face, brow scar, nose, ears, hair, clothes and height. Preserve every untouched vertex and face position and retain the original editable shape layers and material appearance. Keep the original gaze and amber eyes.

All three reviewers of candidate 27 still saw the openings as cutouts with weak corner and lower rim contact. The prior fully welded orbital candidate introduced almost 174-degree folds at both outer corners. Inspection of the authored construction showed ordinal interpolation between the fixed outer skin border and a new regular inner loop. Blender measurements show that the outer boundaries are simple in XZ, but each measured 42-edge outer cycle has four short reverse polar steps (up to about 3.85 degrees) about its eye center. Matching the vertices directly by angle or ordinal index can create inverted cells while both individual rings remain closed. A smooth shade or a watertight topology check cannot fix that geometry. A subsequent deep spherical globe recovered part of the main exposure but introduced a detached 6.16 square millimetre sclera island beyond the near outer corner in the benchmark three-quarter camera.

Use the exact two outside cycles and cut sets below. Construct smoothly ordered inner contours for the exposed aperture and tissue bands around it. Keep fixed outer skin positions. Use constrained planar connectivity between the irregular outside loop and the regular inner loops, for example a two-dimensional constrained Delaunay transition with explicit perimeter edges and explicit hole exclusion. Give all exterior faces strictly outward projected area and validate the final triangulation or quads without internal overlaps before creating geometry. Do not presume polar monotonicity of the outer loop or reuse direct loop pairing. A transition without folded cells should handle the reverse polar steps. Create a rounded upper hood and a tapered lower tissue roll across the inner bands, with clean corners where they meet. Example eye centers X ±32 mm and Z 1656 mm, aperture aims around 24–26 mm wide by 8–10 mm tall, with roughly 1–2 mm visible raised tissue margin and lower relief fading into the cheek over 4–7 mm. Build a closed back pocket that follows the same existing skin opening. Fit the new three-dimensional outer surface to the native surrounding depth and derivatives using a smooth blend across the transition. Protect skin saturation, preserve the scar, and preserve the actual variations between the upper brow, inside nose wall, lower cheek and outer temple. Avoid an absolute minimum clamp against an old surface, which previously created sharp discontinuities. Use exact original outside-edge material and UV from the surviving faces. Preserve active pose with consistent interpolation of editable key layers and inherited weights for each new vertex.

Keep the true corneal pole near Y −57 mm. Fit the upper lip of the eyelid rounded over the depth of each existing globe or a fitted shallow spherical cap, and seat a smaller rounded lower lid into it. If reshaping the two existing globe surfaces, do not widen or deepen them throughout their masked rear volume. Retain a closed smooth corneal shape, amber iris, aligned pupils, and plausible shaded sclera. The ideal near three-quarter result shows only one contiguous visible area per eye and no sclera fragment beyond the upper temporal corner. The baseline near-eye projection was about 130 square millimetres and the far about 54 in the fixed three-quarter view, making a reasonable starting exposure scale. The new far eye should still visibly wrap in profile and three-quarter. Keep measured coverage of the lid at the contact curve, using finite thickness from the existing closed skin. Try actual ray tests around the upper temporal curve and near/far eye in the fixed front, side, and three-quarter cameras after the edit, including the earlier detached island envelope on the +X eye near X 44.3–46.0 mm, Y −48.8 to −45.8 mm, Z 1658.9–1661.5 mm. Count any disconnected visible globe patch above two square millimetres as a defect to correct before submitting.

Confirm that the modified `SM_BaseBody` is still one consistently wound manifold with no degenerate faces. Preserve the two approved fitted external mesh groups as the harness requires. Report the before and after exposure and a crease or normal discontinuity check around the new temporal and nasal corners. Submit the normal nine renders for three independent face evaluations. Do not interpret a technical pass as face approval.

## Measured fixed skin boundary data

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
