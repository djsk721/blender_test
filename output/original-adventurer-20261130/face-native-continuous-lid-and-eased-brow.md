# Tarin Vey continuous palpebral roll and eased brow

Use the original editable Tarin production checkpoint `ckpt_108`, SHA-256 `9524925aa499aabb3903890b4253477c81a4af289e87dc671df0a5e71bd79106`. Use native OpenCode character-artist and sculpting Skills and Blender MCP. Scope only `SM_BaseBody`. Preserve the 44-control medial turn, both original globe surfaces and amber gaze, ear details, healed scar, exact mouth closure, all earlier native keys and values, topology, UVs, shape registration, original cameras and commercial fantasy design. Keep the earlier source files and write a new checkpoint.

The dark inner area remains a visible issue in three-quarter, but repeatedly moving only the deepest part has left the entire lid rim to read as an abrupt slot. Build the full connected upper and lower skin contour, the outer cheek transition, and the forehead-to-bridge roll. Producer evidence `face-native-c108-continuous-palpebral-sculpt-study.json` compared four original constructions with five strengths each in actual Blender and rendered the strongest three distinct candidates. Use native selection `face-native-c108-continuous-lid-production-selection.json` for the real locked front, three-quarter and side images. This full-strength variant eases the central brow by about 3.0 mm and advances the nasal root about 1.16 mm with broad profile falloffs. At 32 mm lateral X the visible upper shoulder around 1.5–2.2 mm from its aperture moved approximately 1.7–1.8 mm anterior, the fold gathers into the orbital plane around 4.8–6.5 mm, and the lower roll moves about 0.1–0.2 mm at the corresponding depth while the lower cheek receives a wider softened transition. It preserved at least 100.30 mm² of connected far-eye area on the diagnostic grid, no detached islands or new orbital overlap faces, and a minimum local triangle area ratio of 0.7499. The matched diagnostic patch still shows the existing medial shadow, so visual approval requires the normal full independent reviews, not this prototype.

Apply the following tested 318 exact existing controls as a separately active Basis-relative Blender shape key. Explicitly copy the original Basis coordinate to every other point, then apply local vector displacements. Each row contains vertex ID followed by signed world X, Y, Z offsets in micrometres. Convert them to metres then use the inverse body world 3×3. Set the new key strength to 1.0, so native reproduction is deterministic. These are the actual native body displacements sampled from the original pose. The command may be implemented as Blender Python through the native workflow.

```text
8873,0,-5,0 8874,0,-2,0 8875,0,-113,0 8876,0,-53,0 8877,0,64,0 8878,0,-223,0 8879,0,-130,0 8880,0,-51,0 8881,0,-40,0 8882,0,-402,0
8883,0,-239,0 8884,0,-185,0 8885,0,-2,0 8886,0,-78,0 8887,0,-372,0 8888,0,-318,0 8890,0,280,0 8894,0,-3,0 8895,0,-226,0 8896,0,-107,0
8898,0,-110,0 8899,0,-312,0 8902,0,-177,0 8903,0,352,0 8904,0,-51,0 8905,0,-812,0 8906,0,-1829,0 8907,0,-1850,0 8908,0,-1756,0 8909,0,-654,0
8910,0,-52,0 8912,0,-89,0 8913,0,-144,0 8914,0,-159,0 8915,0,189,0 8916,0,-34,0 8917,0,-100,0 8918,0,-43,0 8938,0,-109,0 8949,0,-1,0
8950,0,-367,0 8968,0,-98,0 8969,0,-42,0 8976,0,-318,0 8979,0,154,0 9009,0,-761,0 9012,0,901,0 9013,0,-151,0 9032,0,456,0 9033,0,1717,0
9034,0,433,0 9059,0,426,0 9060,0,-173,0 9066,0,-678,0 9067,0,-911,0 9080,0,290,0 9096,0,76,0 9097,0,1608,0 9098,0,1250,0 9123,0,-210,0
9159,0,-1190,0 9160,0,1346,0 9161,0,10,0 9171,0,76,0 9172,0,-213,0 9173,0,363,0 9179,0,-280,0 9180,0,879,0 9181,0,41,0 9186,0,-613,0
9187,0,-305,0 9188,0,606,0 9189,0,-352,0 9190,0,-248,0 9191,0,-542,0 9196,0,353,0 9197,0,1265,0 9198,0,2969,0 9327,0,473,0 9332,0,1154,0
9333,0,361,0 9343,0,3000,0 9344,0,1686,0 9345,0,711,0 9398,0,505,0 9399,0,1700,0 9400,0,597,0 9401,0,-1265,0 9402,0,-1214,0 9403,0,-1764,0
9404,0,-1717,0 9408,0,-472,0 9409,0,-433,0 9410,0,171,0 9411,0,-317,0 9419,0,802,0 9420,0,2380,0 9421,0,2608,0 9422,0,2462,0 9423,0,1242,0
9424,0,883,0 9425,0,148,0 9426,0,-250,0 9464,0,-482,0 9465,0,164,0 9470,0,-1840,0 9471,0,-144,0 9472,0,-103,0 9473,0,-351,0 9474,0,-380,0
9475,0,-187,0 9476,0,-8,0 9477,0,-100,0 9478,0,-2,0 9569,0,209,0 9570,0,276,0 9571,0,345,0 9572,0,-511,0 9573,0,-215,0 9577,0,-325,0
9580,0,357,0 9581,0,917,0 9582,0,1266,0 9583,0,664,0 9584,0,1039,0 9585,0,319,0 9587,0,190,0 9588,0,-137,0 9721,0,-211,0 9726,0,-202,0
9727,0,-38,0 9728,0,-120,0 9732,0,22,0 9744,0,-293,0 9745,0,16,0 9898,0,-31,0 9902,0,-117,0 9903,0,-2,0 9905,0,-171,0 9906,0,301,0
9915,0,-8,0 9919,0,-78,0 9940,0,-16,0 9941,0,-122,0 9942,0,-120,0 9946,0,-117,0 9949,0,-120,0 9950,0,-4,0 9951,0,-81,0 9952,0,-58,0
9953,0,-36,0 9954,0,-1,0 9961,0,-107,0 9963,0,-106,0 9964,0,-129,0 10233,0,-149,0 10234,0,-14,0 10235,0,52,0 10236,0,-246,0 10237,0,-130,0
10238,0,-58,0 10239,0,-33,0 10240,0,-359,0 10241,0,-240,0 10242,0,-186,0 10243,0,-3,0 10244,0,-107,0 10245,0,-321,0 10246,0,-342,0 10248,0,278,0
10249,0,-10,0 10253,0,-223,0 10254,0,-107,0 10256,0,-10,0 10257,0,-240,0 10260,0,-85,0 10261,0,336,0 10262,0,-86,0 10263,0,-914,0 10264,0,-1850,0
10265,0,-1850,0 10266,0,-1746,0 10267,0,-645,0 10268,0,-62,0 10270,0,-50,0 10271,0,-132,0 10272,0,-134,0 10273,0,196,0 10274,0,-30,0 10275,0,-101,0
10276,0,-8,0 10296,0,-112,0 10307,0,-5,0 10308,0,-388,0 10326,0,-89,0 10327,0,-42,0 10334,0,71,0 10337,0,148,0 10351,0,-71,0 10367,0,-751,0
10370,0,901,0 10371,0,-144,0 10390,0,442,0 10391,0,1717,0 10392,0,433,0 10417,0,420,0 10418,0,-167,0 10423,0,-342,0 10424,0,-672,0 10425,0,-910,0
10438,0,287,0 10454,0,76,0 10455,0,1598,0 10456,0,1249,0 10481,0,-17,0 10517,0,-1190,0 10518,0,1348,0 10519,0,10,0 10529,0,147,0 10530,0,-200,0
10531,0,382,0 10537,0,-599,0 10538,0,871,0 10539,0,39,0 10544,0,-637,0 10545,0,-317,0 10546,0,684,0 10547,0,-616,0 10548,0,-204,0 10549,0,-513,0
10554,0,345,0 10555,0,1256,0 10556,0,2969,0 10685,0,436,0 10690,0,1142,0 10691,0,354,0 10701,0,3000,0 10702,0,1675,0 10703,0,702,0 10756,0,496,0
10757,0,1700,0 10758,0,560,0 10759,0,-1257,0 10760,0,-1278,0 10761,0,-1758,0 10762,0,-1724,0 10766,0,-472,0 10767,0,-437,0 10768,0,180,0 10769,0,-313,0
10777,0,800,0 10778,0,2374,0 10779,0,2600,0 10780,0,2455,0 10781,0,1231,0 10782,0,915,0 10783,0,243,0 10784,0,-247,0 10822,0,-688,0 10823,0,138,0
10828,0,-1840,0 10829,0,-125,0 10830,0,-103,0 10831,0,-344,0 10832,0,-379,0 10833,0,-203,0 10835,0,-89,0 10927,0,204,0 10928,0,388,0 10929,0,254,0
10930,0,-511,0 10931,0,-329,0 10932,0,-10,0 10935,0,-419,0 10938,0,362,0 10939,0,911,0 10940,0,1258,0 10941,0,657,0 10942,0,1190,0 10943,0,352,0
10945,0,29,0 10946,0,-153,0 11079,0,-222,0 11084,0,-163,0 11085,0,-40,0 11086,0,-119,0 11087,0,6,0 11090,0,18,0 11102,0,-400,0 11103,0,-144,0
11254,0,-29,0 11258,0,-96,0 11259,0,-3,0 11261,0,-189,0 11262,0,95,0 11271,0,-8,0 11275,0,-82,0 11296,0,-2,0 11297,0,-114,0 11298,0,-102,0
11302,0,-102,0 11359,0,-928,0 11360,0,-1190,0 11361,0,1151,0 11362,0,3000,0 11363,0,2999,0 11364,0,1561,0 11365,0,60,0 11398,0,-78,0 11399,0,-79,0
11400,0,-85,0 11401,0,-56,0 11402,0,-36,0 11403,0,-2,0 11410,0,-93,0 11412,0,-89,0 11413,0,-141,0 11417,0,-2,0
```

Reopen and validate actual world sections, whole orbital shape, physical lid contact, original optical areas and the stable closed mouth. Preserve all nine fixed pose renders and let GPT-6.2 Sol run the three independent complete reviews against the frozen Tarin design and Zelda images solely as quality benchmarks. Assess the geometry and overall visible shape together while keeping continuity between the cheeks and lid bands and the original facial expression.
