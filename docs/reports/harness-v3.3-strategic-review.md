# V3.3 silhouette benchmark audit

## Last recorded run

The `zelda-agy-v32` tmux server was unavailable on 2026-11-29. The saved Antigravity conversation (`27bc9b70-50df-4ad3-b6e9-0b75e6e54f74`) identifies the unfinished task as the audit of `v33-r4`, which stopped at 22:49 KST on 2026-11-27. No production process for `v32-r10` or `v33-r4` was active when checked.

`v33-r4` used `strata/sc117-qwen38-abliterated-iq3_s` as producer and `agy/gemini-4-neon-high` as independent reviewer. The run completed four whole-character reviews, scoring **54 → 52 → 50 → 52** with **2 → 3 → 4 → 4** critical defects. Candidate `01` retained two regional edits in its working copy, but the lower full-view score and additional critical defect kept `ckpt_002` as the best reviewed diagnostic. The fifth full-view review ended with a provider quota error. Its `0.0` field is the `NOT_VERIFIED` placeholder, so it has no measured score. The silhouette threshold is **75**, and the production report records `export_approved: false`. [Iteration report](../../output/zelda-v33-r4-gemini-high-gpu-20261127-214515/iteration_report.json)

The two four-view sheets show that candidate `04` brought the lower tunic closer to the hips while leaving the major silhouette features visibly similar. Regional QA retained only the waist edit in that candidate. The sleeves were judged unchanged, and the proportions, boots, and hair reviews returned `NOT_VERIFIED`. [Baseline renders](../../output/zelda-v33-r4-gemini-high-gpu-20261127-214515/candidates/silhouette/00/silhouette_body_sheet.png) · [Candidate 04 renders](../../output/zelda-v33-r4-gemini-high-gpu-20261127-214515/candidates/silhouette/04/silhouette_body_sheet.png) · [Waist decision](../../output/zelda-v33-r4-gemini-high-gpu-20261127-214515/candidates/silhouette/04/waist/decision.json)

`production_state.json` records `ckpt_027` as the pending full-view review of candidate `04`. The checkpoint SHA-256 is `a57fb32aa9c6d2f55eac507887a63f2156b142add5d4722c7f1be9a417defa05`. The pending checkpoint, all four pending PNGs, the best reviewed checkpoint, and the production plan matched their saved SHA-256 digests. The initial quota error reported a reset around 16:47 KST on 2026-12-03. This estimate comes from the November 27 response. [Production state](../../output/zelda-v33-r4-gemini-high-gpu-20261127-214515/production_state.json) · [Pending review](../../output/zelda-v33-r4-gemini-high-gpu-20261127-214515/candidates/silhouette/04/review.json)

## Run history

The table uses the promoted, independently scored checkpoint in each run. The two incomplete runs have a saved review and a ledger left at `RUNNING` without a final iteration report.

| Run | Best reviewed checkpoint | Score | Critical defects | Outcome |
| --- | --- | ---: | ---: | --- |
| v32-r5 | `ckpt_021` | 64 | 0 | Gate failed |
| v32-r6 | `ckpt_002` | 52 | 1 | Incomplete ledger |
| v32-r7 | `ckpt_002` | 42 | 2 | Reviewer quota exhausted |
| v32-r8 | `ckpt_016` | 55 | 2 | Gate failed |
| v32-r9 | `ckpt_019` | 64 | 0 | Gate failed |
| v32-r10 | `ckpt_002` | 54 | 0 | Incomplete ledger |
| v33-r1 | `ckpt_002` | 61 | 0 | Gate failed |
| v33-r2 | `ckpt_031` | 73 | 0 | Gate failed |
| v33-r3 | `ckpt_002` | 56 | 0 | Gate failed |
| v33-r4 | `ckpt_002` | 54 | 2 | Reviewer quota exhausted |

The first cold comparison reviewed the earlier candidates with Neon Medium and without prior-candidate context. `v32-r5/03` received **52 with 1 critical defect** and `v32-r9/03` received **54 with 1 critical defect**, both below their in-run score of 64. `v32-r9/04` received **54 with 0 critical defects**. The approximate 64-point plateau is therefore specific to in-run scoring. [First cold comparison](../../output/zelda-v33-baseline-eval/comparison.json)

The second cold comparison presented the same candidate render sheets to Neon Medium and Neon High. Each cell gives the total out of 100 and the number of critical defects.

| Candidate | In-run score and critical defects | Cold Neon Medium | Cold Neon High |
| --- | --- | --- | --- |
| `v32-r9/03` | 64 / 0 | 48 / 1 | 48 / 2 |
| `v33-r2/04` | 73 / 0 | 62 / 0 | 48 / 4 |
| `v33-r3/04` | 60 / 2 | 54 / 0 | 48 / 3 |

Every cold review failed the silhouette gate. Medium assigned the unchanged `v32-r9/03` checkpoint 54 in the first cold comparison and 48 in the second. The runs were separate, so that six-point difference does not isolate its cause. Within the second comparison, the models disagreed substantially even on the same sheets. [Second cold comparison](../../output/zelda-v33-calibration-eval/comparison.json)

## Production findings

- **Anatomy and proportions.** From `v32-r9/03` to `v33-r2/04`, measured torso shoulder width increased from 0.2784 m to 0.2939 m, hip width decreased from 0.3243 m to 0.2696 m, and thigh span decreased from 0.2971 m to 0.2426 m. Estimated height increased from 6.98 to 7.20 heads. The recorded review findings on head, shoulders, and torso show why the whole assembly still warrants evaluation after individual measurements improve.
- **Face and hair.** The runs stopped at the silhouette stage, so the dedicated facial-likeness gate was never evaluated. Full-body reviews continued to flag rear hair volume and contour across the comparisons, despite a similar rear-hair span of about 0.36 m. Width captures only one part of the observed silhouette.
- **Costume and geometry.** `v33-r3/04` reduced the measured boot ankle-to-calf ratio from 0.7581 on `v33-r2/04` to 0.6484. Its cold whole-character scores still failed, and both tiers reported boot and sleeve defects. In `v33-r4`, the locally retained silhouette edits did not yield a higher completed full-view score. A regional verdict captures the effect in its review scope.
- **Bottleneck.** The strongest observed production issue is the combination of proportions and garment volumes across the whole character. Reviewer calibration independently limits interpretation of small score changes. These runs share the same producer and base mesh strategy, so they cannot establish either an intrinsic model ceiling or a base-mesh ceiling.

The generic harness can use a single-variable experiment on an original humanoid fixture to isolate assembly fit. Hold the base, model IDs, render settings, views, and rubric fixed. Compare repeated reviews of the same render sheets before evaluating interventions. Use a single assembly change per paired comparison and preserve measurements and critical defect counts alongside the whole-character score.

An independent GPT review of the pending checkpoint and the historical comparison set is recorded in the [V3.3 GPT review](harness-v3.3-gpt-review.md).
