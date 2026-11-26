# Harness V3.1: reference-guided Zelda quality improvement

## Baseline and diagnosis

Branch `feat/harness-v3-qwen-only`, starting at `4136dbb`. The historical controlled runs (`output/zelda-v3-controlled-*-20261126-191851/`) yielded 49/100 from scratch and 36/100 from the base mesh. Both failed the 75 silhouette gate.

- **BASE_MESH candidate 02:** `producer_2/asset.py` interpolated descending arm slices with `max(next_z - current_z, 1e-4)`. The negative denominator was replaced with a tiny positive one; interpolation ran far outside the segment. `measurement.json` shows `SM_Sleeve_R` reaching x = −160.7629 m. Prior guarded camera framing did not make that geometry usable; the review's zero was explicitly unreadable evidence, not a meaningful visual score.
- **FROM_SCRATCH candidate 01:** `producer_1/asset.py` composed two positive pivot translations when rescaling hair. All six hair meshes moved above the scalp; `SM_Hair_Cap` starts near z = 4.98 m. This caused the 5.2155 m measured scene height.
- Prior visual findings also pointed to anatomy drift, eye placement, broken sleeve/boot contours and narrow back-hair masses. Valid topology and successful execution did not establish visual quality.

## Changes in place, without replacing V3

- Evaluate world-space vertices and transforms before candidate rendering. Reject non-finite data, singular/inverted transforms, gross world bounds, grounding/height violations, isolated bounds clusters, and raw topology regressions on retained meshes. Bounds adjacency finds gross detachment but is not a surface-intersection or cloth-fit test.
- On failed edits, reload the verified checkpoint and compare a fingerprint of mesh data, connectivity, morph coordinates/values and world transforms. A failed restoration blocks more editing. The isolated live test mutates calibration mesh vertices and a transform in one edit, rejects the result, and asserts fingerprint equality after rollback.
- Keep one silhouette gate but build it in five scoped Qwen passes: body, head, pose, hair, and clothing. Each pass stores a diagnostic checkpoint and Blender measurements. Scope-specific prompts include real toolkit signatures and available anatomy/geometry evidence; all four approved references remain attached. A milestone is not a visual approval.
- Validate literal toolkit call signatures before dispatch. Reuse the established base-mesh anatomical landmarks, semantic deformation, limb posing, fitted garments, scalp-aware hair and fitted boots. Signed stylization parameters can now be validated strictly; toolkit utilities provide safe profile interpolation and a bounded world-anchor scale. Qwen still supplies all character parameters and authoring scripts.
- Reject altered, blank, incomplete four-view, or grossly misframed PNG evidence before review. Report render failure without a numerical score. Thresholds remain 75/80/86/65/85; the final evaluator and its floors are unchanged.

## Test evidence

`V3_LIVE_MCP=1 python -m pytest -q tests/blender_mcp/test_v31_quality.py tests/blender_mcp/test_v3_geometry.py tests/blender_mcp/test_harness_v3.py tests/blender_mcp/test_unit_lifecycle.py`: **40 passed**, including isolated MCP selection, fingerprint rollback and the descending-profile regression.

Compatible regression suite: **104 passed, 1 skipped, 1 failed** (`output/zelda-v31-regression-tests.log`). The failure is the unchanged `TestZeldaReferenceRegression.test_02_zelda_verified_evidence_fails_gate_a_and_blocks_downstream`; the historical fixture lacks a hashed approved reference observation. Host-wide shared-service lifecycle integration tests remain excluded; unit lifecycle tests were run separately with the focused suite.

## Live production rounds

Round 1 uses FROM_SCRATCH (the stronger baseline), port **19891**, animated mode, three visual corrections, 360 s model-call timeout, and eight CPU samples. Run: `output/zelda-v31-r1-from-scratch-20261126-201705/`. It uses the exact `docs/zelda-production-goal.txt` text and the four files pinned by `output/v3-inputs/zelda.json`. Producer: `strata/sc117-qwen38-abliterated-iq3_s`. Independent reviewer: `openai/gpt-6.2-sol`. No generated geometry from GPT or an external provider.

### Round 1 result — FROM_SCRATCH

GPT-6.2 scored **19 → 28 → 38 → 25** across four candidates; none passed 75. The [highest-scoring four-view render](../../output/zelda-v31-r1-from-scratch-20261126-201705/candidates/silhouette/02/silhouette_body_sheet.png) and [GPT review](../../output/zelda-v31-r1-from-scratch-20261126-201705/candidates/silhouette/02/review.json) show improved arm continuity and a fuller back hair mass, but squared sleeve caps, a barrel chest, absent boot shafts/cuffs, and weak garment breaks. All four reviews' referenced render/evidence SHA-256 values matched. The highest numerical score was **not** promoted: it had two critical defects versus one for the 28-point [retained checkpoint](../../output/zelda-v31-r1-from-scratch-20261126-201705/checkpoints/007_silhouette_candidate_01.blend), whose SHA-256 was verified as `73c22ed3f0b737c11e263a964dd360ac5e1a423c36f4a0e755633f07da8cbe1d`.

The head edit attempted to bisect the torso mesh, but Blender measured a 1.6419 m `SM_Head_*` region on a 1.642 m assembly. That invalid reference frame persisted into hair and clothing prompts. Also, the reviewer explicitly set the unassessed facial category to zero and referred to it as contributing no points. The Round 2 work order disallows that head-splitting approach, and the technical guard rejects a missing or implausibly tall head region before later passes. The reviewer is explicitly asked for a holistic silhouette score in the existing 0–100 range, without converting unassessed detail categories into zero-point penalties. The 75 cutoff and existing category floors remain unchanged. Round 1 and Round 2 are iterative runs, not a controlled A/B comparison.

### Round 2 — BASE_MESH

`output/zelda-v31-r2-base-mesh-20261126-204418/`, port **19892**, same goal/references, models, animated mode and budgets as Round 1. Switched to the approved `GEO-body_female_stylized` to avoid reconstructing and bisecting the anatomical scaffold. The aim is to spend Qwen's short edit budget on reference-specific shapes rather than rebuilding basic anatomical continuity.

GPT-6.2 scored **54 → 49 → 49 → 62**. All four candidates' render and source-reference evidence hashes matched. [Candidate 03](../../output/zelda-v31-r2-base-mesh-20261126-204418/candidates/silhouette/03/silhouette_body_sheet.png) was both the highest score and the selected checkpoint ([GPT review](../../output/zelda-v31-r2-base-mesh-20261126-204418/candidates/silhouette/03/review.json)). `checkpoints/009_silhouette_candidate_03.blend` independently verified against registry SHA-256 `c180b1a5cc18684e872f9edd58b0ea6f60c784b7a710b0c425561ce813fde944`. GPT found the head scale, tapered trousers and neutral stance usable, but ranked the shelf-like waistband, continuous sleeve taper, short boot shafts and narrow rear hair curtain as major defects. The result improved on the BASE_MESH baseline (36) but remained 13 points below the gate. Separately, the world guard stopped an edit with both eyes at z ≈ 2.6 m and restored the previous scene with matching before/after fingerprints. That failed edit never received a visual score.

### Round 3 — focused repair from verified Round 2 diagnostic

`output/zelda-v31-r3-base-mesh-repair-20261126-210929/`, port **19893**. `--silhouette-seed-run output/zelda-v31-r2-base-mesh-20261126-204418` starts a new run from a byte-verified copy of the best failed silhouette and matching plan. It imports no prior gate approval. The copied scene is rerendered and reviewed first. Corrections then ask Qwen to address apparel and hair in separate, measured passes, preserving resolved anatomy and avoiding a rebuild from scratch. The 75 cut and three-correction cap are unchanged. The original seed run is not modified. **43 focused tests passed** including the seed identity/no-approval checks and Blender MCP rollback.

No Zelda release is approved at this point.
