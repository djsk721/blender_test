# V3.1 regional silhouette repair

## Verified starting artifact

Read the [V3.1 quality report](harness-v3.1-quality-improvement.md) and verified the retained `ckpt_011` from `output/zelda-v31-r3-base-mesh-repair-20261126-210929/`. Its `011_silhouette_candidate_03.blend` digest is `398447a20d1bc7c96a30b68f5c39dd3016250505746d93d464c4f102052b3131`, matching both the registry and production state. The review is GPT-6.2's failed 65-point silhouette verdict. Rehashed the review's render and image attachments, all four original references and their review copies, and all 12 Qwen script files against their provenance and authorization events. The goal file matches the approved goal byte-for-byte. The original run remains unchanged.

## Repair workflow

Fresh CPU-only run from the failed diagnostic, with no inherited approval. Before each localized edit Qwen receives the current four-view Blender sheet, an affected-region crop, the four approved references, measured world landmarks and the relevant object bounds. The inherited body and neutral pose are fingerprint-locked during repair. Candidate regions are boots, sleeves, fitted waist and rear hair, routed from the independent full-view defects. Each proposed edit gets its own before/after GPT review using reference and render attachments; reject unchanged, regressed, or unverified proposals and reload the last retained checkpoint. No regional decision can pass the full silhouette gate. Previously rejected edits retain their reports, scripts and renders for analysis.

The boot fitter has a tested opt-in integrated cuff: a rolled profile on the shaft itself instead of a separately positioned mesh. Blender MCP validated the generic fitter on a stock approved-library fixture: two connected components for the pair of boots, no non-manifold edges, and invalid dimensions rejected before deleting the existing result. The focused suite reports **44 passed**, including region evidence parsing and live body-lock rollback. The full-character thresholds are unchanged.

## Production

Round 1: `output/zelda-v31-regional-r1-20261126-221550/`, port 19894, animated mode, 8 CPU samples, 360-second stage timeout and at most three correction passes. Producer `strata/sc117-qwen38-abliterated-iq3_s`; reviewer `openai/gpt-6.2-sol`. The prior 65-point candidate is a diagnostic seed only.

**Round 1 complete: 61 → 61 → 65 → 65.** The silhouette gate failed; no downstream stage ran. The registry retained [candidate 02](../../output/zelda-v31-regional-r1-20261126-221550/checkpoints/012_silhouette_candidate_02.blend), SHA-256 `589f33b45b4ba3bce9c681a0c81e4cae428145475c15d99fa84602be6ae36af9`. The checkpoint digest and all image digests in its [independent review](../../output/zelda-v31-regional-r1-20261126-221550/candidates/silhouette/02/review.json) matched. The waist hem improved, but the waist layering, elbow breaks, boots, and rear hair still did not pass the full review.

Round 1's regional evidence identified a repeated tradeoff: all three boot repairs made the shafts and cuff placement more continuous, but also made the toe contour worse. The second waist repair was independently retained. Two hair decisions were conservatively rejected as unverified because GPT supplied observations grouped by view instead of in a single string. Reading the saved responses confirms both actually reported regressions: better taper but lost width or depth. No historical decision was changed.

For Round 2, the regional parser accepts non-empty observations as text, a list of view observations, or a view-to-text mapping. Prior findings are carried forward with their evidence hashes. The generic boot fitter exposes a bounded foot-only fullness control; the generic `taper_mesh_bands` helper can narrow an existing hair mass while pinning its attachment and retaining its topology. **44 focused tests passed**, including live taper, cuff, and rollback checks. Round 2 started sequentially from the verified Round 1 diagnostic at `output/zelda-v31-regional-r2-20261126-225502/` (port 19895), with no inherited approval.

Round 2 (`output/zelda-v31-regional-r2-20261126-225502/`) evaluated Candidate `00` (`ckpt_002`, `002_silhouette_candidate_00.blend`, SHA-256 `43a3489546657c4f9036f332fb89c21c00f447da7e9f25c8786aae86f6bf43f9`) at `66.0` and Candidate `01` (`ckpt_007`) at `66.0` under `openai/gpt-6.2-sol`, before blocking during Candidate `02` hair/full review on OpenAI HTTP 429 (`usage_limit_reached`, `silhouette: NOT_VERIFIED`).

## Round 3 — Gemini Reviewer/Supervisor + Qwen Producer

In commit `ea04765` on `feat/harness-v3-qwen-only`, active V3 review/supervision switched from OpenAI GPT to Gemini (`agy/gemini-4-neon-medium` via isolated `agy --print --mode plan --output-format json`), while Qwen (`strata/sc117-qwen38-abliterated-iq3_s`) remained the sole character designer and Blender Python author. Generic toolkit fixes included vertical-spine `sculpt_tapered_ribbon` orientation, 4-tuple `taper_mesh_bands` depth scaling, `create_fitted_boots` inner-gap clamping + tailored sole/instep rings, `extract_sleeve_from_arm` cuff/taper controls, `create_fitted_waist_belt` diagonal wrap, and `create_flared_skirt_from_waist` front split & lateral flare weighting (`44 passed, 1 skipped` unit tests; `V3_LIVE_MCP=1` live geometry test passed).

Round 3 (`output/zelda-v31-regional-r3-gemini-20261126-233906/`, port 19896, `--allow-reviewer-change`, `--max-stage-corrections 3`) seeded from Round 2 `ckpt_002`:

- **Score progression (Gemini `agy/gemini-4-neon-medium`)**: **`26.0 -> 46.0 -> 54.0 -> 54.0` (`EXHAUSTED`, threshold `75.0`)**.
- **Best reviewed checkpoint**: [012_silhouette_candidate_02.blend](../../output/zelda-v31-regional-r3-gemini-20261126-233906/checkpoints/012_silhouette_candidate_02.blend) (`ckpt_012`, SHA-256 `482f2489a9d28743acd754f132198726d3c582ebeda21e52177dfd86c787238e`).
- **Regional gains retained**: Continuous knee-to-ankle boots (`01/boots` + `02/boots` `IMPROVED`, boot defect reduced from `CRITICAL` to `MINOR`), tapered waist-length back hair replacing the rear egg balloon (`01/hair` `IMPROVED`), diagonal waist sash + front-split hip peplum (`02/waist` `IMPROVED`), and smoother flared cuffs replacing spiky wrist cones (`02/sleeves` `IMPROVED`).
- **Remaining systemic blocker preventing `>= 75.0`**: Every Gemini review flagged **`D1` (`CRITICAL`, `region="proportions"`)**: the inherited `SM_BaseBody` reads `~5.5` heads tall (`height_m=1.6558`) instead of `~6.8` heads tall with longer legs and slimmer/smaller head, yet `repair_seeded_silhouette` lacks a `proportions` batch and sets `protect_body=True`, freezing `SM_BaseBody`'s vertex coordinates across all seeded repairs. Additional remaining issues in Candidate `02`/`03`: projecting crown braid ridge + remaining occiput lump (`SM_Hair_NapeGather`) + narrow mid-back hair drape, bulbous detached shoulder seams without a clear mid-arm elbow break, rigid A-line peplum flare, and `03/waist` exhausting 4 technical retries on non-imported `KDTree`/BMesh syntax errors.

## Round 4 & Round 5 Generic Fixes

In commit `dc4cbcc`, `repair_seeded_silhouette` gained a `proportions` batch (`protect_body=False`) plus coherent assembly reproportioning (`bmo.reproportion_character_assembly`). Round 4 (`output/zelda-v31-regional-r4-gemini-20261127-003241/`, port `19897`, `--max-stage-corrections 3`, seeded from Round 3 `ckpt_012`):

- **Score progression (Gemini `agy/gemini-4-neon-medium`)**: **`32.0 -> 48.0 -> 46.0 -> 47.0` (`EXHAUSTED`, threshold `75.0`)**.
- **Best reviewed checkpoint**: [008_silhouette_candidate_01.blend](../../output/zelda-v31-regional-r4-gemini-20261127-003241/checkpoints/008_silhouette_candidate_01.blend) (`ckpt_008`, SHA-256 `5b4cd8300a967c3dc920e86ccf985ce056dee234d42d0c21a752f860e40eba4c`).
- **Candidate `01` gains**: `proportions` (`IMPROVED`, `height_m=1.699`, `5.93` heads tall), `boots` (`IMPROVED`), `sleeves` (`IMPROVED`, trimmed bulbous shoulder balls), and `waist` (`IMPROVED`, hip-hugging peplum + belt pouch) all passed Gemini regional QA (`01/hair` rolled back).
- **Root-cause blockers identified from Round 4 renders & Qwen scripts (fixed for Round 5)**:
  1. `inspect_anatomical_regions` sliced arm vertices by percentile count rather than spatial X-span, skewing `elbow_L` toward the wrist (`0.490m` vs `~0.34m`), which misplaced the mid-forearm two-tier sleeve flare. Fixed via spatial X-span slicing `[sh_x, tip_x]`.
  2. `reproportion_character_assembly` called `apply_semantic_stylization` (`Basis`-resetting), snapping `SM_BaseBody` back on repeat calls (`02`, `03`) while shifting newly rebuilt sleeves/garments upward. Refactored to apply deltas incrementally across evaluated `Basis`/shape keys with an optional `target_heads_tall` target.
  3. Boot toe/heel coverage left bare foot contours visible in Candidate `01` despite slim shafts; `create_fitted_boots` now enforces explicit `[toe_front_y, heel_back_y]` and lateral foot bounds plus `cuff_flare` and `heel_height` step parameters.
  4. Expanded `regional_inventory` (`waist` bodice/bolero tokens; `hair` eye/shoulder landmarks) and documented `Object.closest_point_on_mesh` and `bt.build_sculpted_hair_sheet` signatures in `work_orders.py`. Verified with `44 passed, 1 skipped` unit tests and live MCP `test_live_exact_mesh_selection`.
