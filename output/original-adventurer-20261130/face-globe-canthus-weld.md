# Tarin Vey fitted orbital corners and lid tissue

Use technically valid `ckpt_051`, SHA-256 `84ebd82f78f0c9f7c8c43a98d74862e2238f40f7f04b25ba27849f9477d3378f`. This checkpoint has the rounded fitted globe surfaces and the broader chin and cheek sculpt. Preserve both existing eye meshes, iris color, pose, scalp, brow scar, nose, mouth, chin, and all other geometry. Preserve `ckpt_043` as the independently retained face. The only editable body area is the orbital skin patch around each existing globe. Do not add or rename objects. The independent reports attributed the dark wedge to the near inner corner, and they found the overall lower-lid turn abrupt.

The retained round globe candidate has a continuous central front visible height of about 12 mm at X ±32 mm. The front sample at X ±20 mm shows only a narrow partial opening. X ±24 mm is visible about Z 1651.5–1659 mm, X ±40 mm about Z 1651–1661 mm, and X ±44 mm around Z 1656.5–1657.5 mm. In the front review camera, the largest measured eye-to-adjacent-skin depth jump is under 0.7 mm. The near three-quarter eye had 48 sampled boundary steps above 2 mm with a maximum of about 12.9 mm. The decisive inner example is a visible globe point near (X 21.705, Y −53.087, Z 1655.511) mm next to skin hit farther back near (X 12.711, Y −43.867, Z 1655.657) mm. The far three-quarter eye has a different temporal gap example, with eye near (X −38.353, Y −53.681, Z 1661.300) mm and neighboring back hit near (X −44.816, Y −47.798, Z 1661.454) mm. The original globe fit at `ckpt_050` had no near-quarter boundary step above 2 mm. Do not move apparent dark regions by relighting. Rebuild the skin contact on the actual attached upper, lower and corner curves around the round globe, prioritizing the deficient near and far three-quarter angles.

The exact two 42-edge outer cycles below have been rechecked through Blender on this source. Both are simple projected polygons in XZ. Use their explicit original sides and measured 453-face disk cuts. Do not derive one side with arithmetic index offsets. The old cycles double back locally in polar angle. Keep the triangular transition between the fixed outer loop and smoothly ordered inner rings, and confirm consistently outward projected areas and matching rim incidence before committing. Use the new actual existing globe as the reference, with independent world-space BVHs. The inner joined skin rim should overlap the globe with a narrow controlled relative depth margin. Shape a convex upper lid edge that rolls over the spherical surface and extends a little downward over the center of the aperture. Aim for about 10–11 mm of clean front exposed height, with a separate lower lid and smoothly turned corners. The lower lid should read as a short shaped skin rim rather than a crease fading immediately into a cheek pad. Use a rounded, broad upper edge and a slightly lighter lower edge in form. At each actual canthus, extend continuous bordering tissue partly into the corner underlap without moving the nose, so that seen from the quarter there is skin in front across the join. Carry the near nasal tissue and far temple tissue into a continuous connected curve. Preserve a quiet crease above the upper edge. Add no floating ring or separate color seam.

Maintain a closed continuous body topology and smoothly sealed return behind the globe. Fit the new narrow inner strip to the globe curvature before transitioning outward toward the old cheek and brow surface with a smooth derivative. Build around the actual skin and globe positions rather than using a guessed sphere. For old fixed border points and their face-corner values, choose UV data that actually contains that vertex. In Python do not evaluate missing fallback entries as eager default arguments. Preserve original base and all shape-key coordinates at every unchanged vertex. A BMesh round trip of the unchanged source moved the evaluated pose by 154 mm until all raw and all key layer coordinates were explicitly restored. Copy correct blended raw and key-layer values for new vertices using safe copied arrays. Use no temporary evaluated RNA after clearing. Verify watertight winding and skin-face area before saving. Run the standard fixed views and independent reviews. Use actual front and quarter samples to verify continuity, absence of the dark wedge, and whether the sockets and eyelids read as joined anatomical volumes.

## Exact outer cycles and surface cuts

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
