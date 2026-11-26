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

Results and any strategy change will be recorded from actual checkpoint, render and review evidence. No Zelda release is approved at this point.
