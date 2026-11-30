# Tarin Vey forward medial eyelid volume

Use the original editable `ckpt_108`, SHA-256 `9524925aa499aabb3903890b4253477c81a4af289e87dc671df0a5e71bd79106`, through native OpenCode character-artist and sculpting workflows and Blender MCP. The independently rejected full lid and jaw sculpts remain archived. Use the previous eye and mouth geometry where those traits occurred in the baseline. Scope this operation only to `SM_BaseBody`. Keep the fitted Amber eyes, ears, hair, muzzle, chin, body and costume, UVs and materials. This option remodels the deep end surface of the medial lid and tapers the correction in native edge distance around it.

The actual baseline dark patches land on surface triangles whose median tracked depth behind their adjacent globe hits is about 7.9 mm. Earlier surface-only orientation changed the normal yet left a dark line. This local option fills the physical setback with a broad geodesic blend of the actual connected skin. In Blender it advanced the fixed positive and negative X crop ray hits by median 1.742 and 1.735 mm. The same locked three-quarter clay pixels below gray 32 fell from 17 of 204 to 1 of 204 across the full selected region. The prototype retains connected visible globes, zero newly exposed globe pixels among locked test rays and zero new deep shell penetrations at the tested depth. This is diagnostic evidence only. The saved scene must be opened and rendered from actual native geometry and three independent visual reviews decide the result.

Place the tested 167 controls in a single active, editable, Basis-relative key. Explicitly copy from Basis for every other control. The four integers per token are original mesh point index and signed world X,Y,Z displacements in micrometres. Convert from micrometres to metres, then use `body.matrix_world.to_3x3().inverted()` to obtain the local delta. Apply every row once. Preserve the rest of the body key stack, deform groups, painted iris, meshes and all evidence framing. Confirm the precise controls are present and active using real evaluated Blender geometry. Use native technical and three-session blind visual validation on the result.

```text
10014,1327,-2250,180 10013,1216,-2061,165 10015,1141,-1934,155 10004,1035,-1754,140 10025,1069,-1812,145 10012,1000,-1694,136 11417,855,-1450,116 11300,801,-1358,109
10003,1015,-1720,138 10024,1017,-1723,138 10005,850,-1440,115 11399,735,-1246,100 10232,668,-1132,91 10023,829,-1405,112 10026,903,-1530,122 10016,582,-987,79
10002,797,-1350,108 11296,515,-873,70 10260,514,-871,70 11410,516,-875,70 10036,299,-506,40 9994,223,-378,30 10947,426,-722,58 10946,475,-806,64
11298,378,-641,51 10246,393,-666,53 10932,377,-640,51 10234,348,-590,47 10233,368,-623,50 11297,330,-560,45 10035,336,-570,46 9993,325,-551,44
10276,309,-524,42 10945,352,-596,48 10931,310,-526,42 10244,315,-534,43 10235,305,-516,41 11302,283,-479,38 10231,354,-600,48 10034,342,-579,46
10277,254,-431,34 10262,256,-435,35 10248,252,-426,34 10006,485,-822,66 10017,153,-259,21 11398,340,-577,46 9992,291,-494,40 10263,222,-377,30
10037,118,-201,16 9995,38,-64,5 10929,238,-404,32 11303,199,-337,27 10930,204,-346,28 10027,467,-792,63 11404,197,-333,27 10261,158,-268,21
10351,153,-260,21 10253,154,-261,21 10423,149,-253,20 10822,133,-225,18 10236,172,-291,23 10240,107,-181,14 10928,110,-186,15 10943,68,-116,9
10823,60,-102,8 9982,51,-87,7 10007,163,-276,22 11411,3,-6,0 10264,3,-5,0 10529,36,-60,5 10045,77,-131,10 10834,89,-151,12
11299,39,-66,5 11412,93,-158,13 10350,19,-33,3 10927,22,-37,3 10783,13,-22,2 10273,30,-50,4 10784,6,-9,1 10833,18,-31,2
10008,1,-1,0 10056,1,-2,0 10038,36,-60,5 10028,129,-218,17 8666,-1014,-1718,138 8665,-816,-1383,111 8667,-1065,-1805,144 8677,-334,-566,45
9950,-718,-1218,97 8655,-1216,-2062,165 8874,-689,-1168,94 9968,-821,-1391,111 9944,-750,-1271,102 8654,-972,-1647,132 8676,-347,-588,47 8668,-897,-1521,122
8656,-1327,-2250,180 9588,-458,-777,62 8678,-293,-496,40 8873,-381,-646,52 9949,-365,-618,49 9940,-446,-756,60 9587,-343,-581,46 8875,-351,-594,48
8645,-1018,-1725,138 8902,-473,-802,64 9589,-410,-695,56 9961,-522,-885,71 9942,-338,-572,46 8886,-300,-508,41 8877,-285,-484,39 9574,-360,-610,49
8876,-309,-524,42 9941,-294,-498,40 9571,-243,-412,33 8644,-798,-1353,108 8904,-240,-408,33 8890,-232,-393,31 8918,-275,-467,37 8888,-365,-619,50
9946,-246,-416,33 8687,-79,-134,11 8878,-189,-320,26 9573,-287,-487,39 8657,-1140,-1932,155 8679,-114,-193,15 8919,-219,-372,30 8903,-150,-254,20
8993,-140,-238,19 9570,-126,-214,17 8669,-465,-789,63 8646,-1040,-1762,141 9947,-164,-277,22 9963,-99,-167,13 9572,-181,-307,25 9476,-99,-167,13
8905,-201,-340,27 8635,-330,-559,45 9065,-118,-200,16 9955,-198,-336,27 9171,-32,-55,4 9569,-30,-51,4 8895,-143,-242,19 8915,-34,-58,5
8634,-296,-501,40 9464,-114,-194,16 9475,-25,-42,3 8992,-14,-25,2 8882,-82,-140,11 9585,-55,-93,8 8698,-1,-2,0 8680,-34,-58,5
8647,-854,-1447,116 8636,-231,-392,31 9943,-21,-36,3 9465,-49,-82,7 8670,-128,-218,17 8658,-582,-987,79 8659,-153,-259,21 8648,-486,-824,66
8637,-43,-73,6 8624,-53,-90,7 9425,-5,-9,1 8906,-1,-2,0 9962,-3,-6,0 8649,-162,-275,22 8650,0,-1,0
```

The exact before and after crop and original diagnostic files are retained in `face-native-c108-medial-canthus-volume-selection.json`. Keep the native layout and camera lighting.
