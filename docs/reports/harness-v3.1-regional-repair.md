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
