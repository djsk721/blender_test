# Tarin Vey upper and lower eyelid return

Use actual saved Blender `ckpt_099`, SHA-256 `5d168b8c378c47651cade099cefa4356267d356a2436e91a81b524f76b86d754`, in the existing native OpenCode character-artist and sculpt workflow with Blender MCP. c099's measured shoulder fit transferred exactly and left eye visibility intact. The three independent visual reports still say the lids end abruptly or look like shallow cutouts in gray. Work on the actual eyelid rows across both eyes, including their undercut continuation over the real globe. Scope `SM_BaseBody` only. Preserve all older keys, materials, topology, UVs, iris settings, 2.10 mm exact measured optical position, tip lift, c097 labial profile and chin, hair, scar, scale, studio, cameras, clothing, original silhouette and pose.

## Transfer a topology-aware upper and lower cross-section

Native Blender traced the exact original eight eyelid rows of **48 vertices each per eye** in `face-native-paired-eight-lid-row-map.json`, plus two original fixed boundary loops per eye. From outside in, these are blend, crease, crest, palpebral shelf, visible rim, first and second inner-return rows, and deeper socket drop. They are all connected to the old single closed body. The earlier patches modified parts of these rows using world-space masks without always respecting their exact continuation. This test uses their true topological pairing. Reprofile the actual connected soft tissue from the crest through the palpebral shelf and over the existing globe, closing on the inner returns. Keep the physical row-5 contact rim and row-8 deeper return unchanged. Define the relative depths and radial order of each continuous row without moving the whole globe or shifting an isolated face.

In `face-native-anatomical-lid-return-study.json` an in-memory solve re-shaped **313 actual controls** across layers 2, 3, 4, 6 and 7. It introduced a more coherent upper surface crease and thinner lower shelf, moves the two hidden-side return rows along the real eye geometry, and protects the three positive seams. The direct solution moves existing vertices in all three axes with about 1.07 mm maximum posterior depth and up to 0.75 anterior, near quarter 128.49 mm² and far 92.57 mm², no new steep edges, no new nonadjacent face intersections, a minimum local original face area ratio around 0.655, and no detached sclera. Apply this solution through a new editable shape key at value 1 on the real live body. Keep current body native topology 11,896 verts / 12,149 polygons, exact common vertex/key order, and the present paired eye geometry, even if the profile can be improved further at a later stage.

The following rows are exact native vertex IDs followed by signed **world X,Y,Z offsets in micrometres**. Divide each offset by 1,000,000 for metres, then transform the world vector through the inverse of the body object's world 3×3 into local coordinates before adding it to the Basis coordinates for the new key. Each line is a space-separated group of id,dx,dy,dz numbers. Copy the table as supplied without re-solving or substituting coordinates. This representation is rounded to the nearest .001 mm, tolerance <.002 mm per native verified control. Read actual applied geometry back from Blender and report the real key name, active count, delta and optics. Keep all three repaired edges [10461,10521], [9106,9166], [8788,8789] and their incident skin exact and retain the states of previous keys.

```text
8614,1,-20,-1 8624,66,66,-103 8634,100,-70,-86 8644,9,-90,-48 8645,0,-141,0 8646,0,128,0 8654,116,-133,-71 8655,75,120,-94 8657,5,-58,-49 8665,0,37,0
8666,0,352,0 8676,18,-96,-126 8742,-57,63,-87 8764,7,-164,-39 8777,14,206,-132 8786,0,249,0 8797,-18,256,-126 8819,-31,172,-56 8897,5,4,-5 8898,3,7,-3
8900,0,-17,0 8903,28,21,-35 8904,13,61,-19 8906,6,-139,-9 8907,0,-54,0 8909,30,173,-56 8910,12,-255,-27 8912,78,50,-120 8914,16,-307,-44 8964,0,84,0
8971,0,870,0 8988,8,136,-127 9060,-1,-20,-2 9169,-20,85,56 9181,-38,120,154 9183,2,185,-3 9186,-11,169,83 9405,1,-21,-2 9420,62,187,-135 9460,-55,182,-99
9465,-62,202,-115 9466,0,-451,0 9468,0,-319,0 9472,0,158,0 9473,-29,20,-35 9567,0,133,0 9569,85,160,-126 9572,0,-416,0 9573,0,524,0 9576,111,16,-120
9577,12,-200,-47 9578,0,-338,0 9582,101,-74,-82 9583,113,9,-115 9716,0,-31,0 9935,4,316,-2 9937,-30,148,79 9941,2,228,-4 9945,-5,159,84 9946,0,219,-4
9948,0,400,0 9949,13,106,161 9953,-2,180,-2 9956,0,161,0 9960,49,54,48 9963,33,23,20 9967,9,6,4 9998,74,130,-123 10008,31,119,-130 10009,8,54,-47
10010,0,1044,0 10018,3,194,-132 10040,-5,-106,-49 10147,0,-142,0 10158,0,175,0 10224,7,325,-134 10226,-1,27,-50 10227,0,904,0 10230,0,193,-130 10231,-2,391,-135
10232,0,259,0 10234,-14,403,-137 10235,-6,40,-49 10236,0,237,0 10237,0,860,0 10239,-30,120,-133 10241,-8,61,-47 10242,0,316,0 10243,0,1068,0 10245,-54,71,-138
10246,-7,16,-45 10247,0,111,0 10249,-73,154,-132 10250,-4,-50,-43 10252,0,56,0 10255,-53,40,-84 10256,-69,111,-115 10258,-7,-187,-39 10259,0,-734,0 10260,0,71,0
10263,-40,29,-59 10264,-7,-202,-25 10265,0,-468,0 10266,0,25,0 10269,-31,26,-42 10473,3,11,3 10522,-4,15,-50 10523,0,927,0 10524,-13,206,-132 10539,-55,58,-96
10541,0,-481,0 10677,-4,5,2 10750,-3,286,-4 10752,56,76,95 10753,-4,313,-1 10755,49,114,93 10758,-3,75,0 10760,12,77,19 10761,-1,-18,0 10815,-63,77,130
10820,0,115,160 10821,0,210,-5 10825,11,164,83 10827,36,122,152 10828,0,167,0 10920,-70,72,-105 10923,-59,226,-119 10924,-16,-372,-44 10927,0,-108,0 10929,-13,61,-19
10930,0,-68,0 10931,0,23,0 10932,-5,4,-5 10933,-3,7,-3 10934,0,-13,0 11073,30,201,-121 11075,2,21,-50 11246,0,205,0 11259,-30,318,-139 11265,-52,246,-142
11267,0,678,0 11288,-27,15,-33 11290,-4,-93,-10 11292,0,-172,0 11295,-5,4,-6 11406,-35,-19,-3 11407,0,-28,1 11471,12,141,83 11472,-1,264,-3 11475,33,134,69
11476,-2,214,-4 11478,98,99,128 11481,50,110,97 11482,0,506,0 11485,0,257,0 11486,58,40,86 11489,28,18,34 11490,0,-7,0 11492,6,2,6 11493,0,-7,0
11519,-5,3,6 11523,-28,20,37 11525,0,-30,0 11527,-63,50,91 11529,0,44,0 11531,-48,70,83 11533,0,364,0 11535,-57,86,91 11537,0,520,0 11538,-115,91,118
11543,0,427,0 11545,0,431,0 11549,0,168,85 11551,-1,206,-4 11553,0,308,0 11554,17,149,82 11556,36,51,88 11557,-2,162,-2 11559,39,65,79 11560,5,-46,0
11562,23,38,28 11563,0,-195,0 11565,14,18,11 11566,1,-102,4 11570,0,-40,0 11589,5,4,-6 11590,0,-31,0 11591,27,17,-32 11592,32,29,-42 11593,4,-93,-10
11596,52,64,-74 11597,7,-181,-25 11598,0,14,0 11599,56,50,-88 11600,0,-745,0 11601,71,170,-132 11602,0,-543,0 11604,46,76,-96 11606,5,33,-46 11607,0,-160,0
11608,0,841,0 11610,32,317,-137 11611,0,297,0 11613,15,401,-137 11615,6,38,-49 11616,0,252,0 11617,0,909,0 11620,4,391,-137 11621,4,23,-50 11622,0,896,0
11625,-6,141,-94 11626,-9,286,-132 11628,1,31,-50 11629,0,231,0 11630,0,898,0 11632,-13,121,-91 11634,-2,10,-50 11635,0,188,0 11636,0,682,0 11639,-29,95,-77
11640,-39,225,-111 11642,0,46,0 11643,0,328,0 11644,-47,77,-61 11646,-9,-127,-48 11647,0,-144,0 11648,0,409,0 11650,-12,-250,-47 11651,0,306,0 11652,-60,82,-113
11654,0,85,0 11655,-74,60,-105 11656,-12,-269,-27 11659,-6,-139,-9 11663,-1,-19,-1 11698,0,-40,0 11700,-31,24,19 11701,-13,18,11 11703,-1,-106,4 11704,0,-67,0
11708,-53,69,46 11709,-24,52,28 11711,-2,-177,5 11712,0,-79,0 11714,-40,95,100 11716,-5,-33,0 11717,0,-6,0 11720,-42,115,145 11721,-20,138,79 11723,1,214,-2
11724,0,258,0 11727,-17,154,82 11729,0,111,0 11731,-26,132,155 11733,1,250,-2 11734,0,346,0 11738,-18,112,161 11739,-6,163,85 11741,1,216,-4 11742,0,348,0
11746,-8,113,162 11747,-1,156,85 11749,1,203,-5 11750,0,411,0 11754,11,108,159 11755,5,160,85 11757,0,226,-4 11758,0,397,0 11761,62,76,129 11763,0,424,0
11765,145,38,69 11767,0,404,0 11769,26,134,82 11770,0,439,0 11774,52,59,87 11775,-4,209,-3 11777,24,181,47 11778,0,20,0 11783,0,-12,0 11810,-2,11,3
11811,0,-11,0 11814,-12,78,19 11815,1,-17,0 11818,-26,181,48 11819,3,88,0 11822,-47,122,90 11823,4,223,-3 11826,-49,119,94 11829,4,282,-4 11830,0,441,0
11831,-145,50,74 11832,-33,142,70 11834,-13,141,82 11835,1,259,-3 11837,-15,107,158 11838,0,390,0 11842,6,147,85 11843,0,386,0 11844,24,133,155 11845,-1,247,-2
11849,39,72,88 11851,58,27,65 11852,0,-27,0 11854,2,-184,5 11857,0,-148,0 11859,4,5,2 11860,0,-28,1 11884,0,-82,0 11886,56,26,-70 11888,0,-194,0
11892,53,66,-95 11893,3,-31,-43 11894,0,262,0
```

## Refine the zygomatic side plane with a separate edit

After the lid key is applied, the plain lateral cheek still lacks a deliberate side plane in the latest three independent reports. Keep original C094 forward crest high at X≈49/Z1634 and the tapered-square native jaw width. Tighten the existing lower zygomatic side transition using a subtle **medial X** component ~0.6–1.25 mm at abs X55–65 and Z1609–1627, blended over 10–16 mm of surface. Quarter view should show a proper turn into the side face, without creating a detached ridge or changing the cheek's outer silhouette. You may add +Y up to .45–.65 mm in the lower band if it helps smooth the connected plane. This should distinguish three-dimensional plane orientation from the already-tried anterior pad Y boosts. Keep the region well below the true thin lid shelves and preserve positive anatomical depth, stable skin normals, original jaw width, current rounded lips, nose, collar and ears. Give the new side plane its own editable key. Keep the tested lid key and its actual saved result, and reduce the cheek dose alone if necessary to preserve anatomy and geometry.

Use the standard native fixed view pipeline for all nine images and three fresh independent GPT-6.2 Sol reviewers. Preserve real original iris materials, gaze and visibility and keep the front/quarter aperture free from detached enamel. Keep both near oblique around 126–132 mm², far ≥90–91, frontal roughly 166–174, side stable. Preserve protected source data and verify the saved geometry. Native camera focus `(.00001372396946,.008266426623,1.640435379744)` m with front `(0,-.906681132317,.004317529202)`, mirrored quarters `(±.598409547329,-.670944037914,.008635058403)` and mirrored profiles `(±.906681132317,0,.004317529202)`.
