# V3.3 independent GPT silhouette review

## Archived review and model change

On 2026-11-29 KST, the checkout was at `0990adf` and no process was producing `v32-r10` or `v33-r4`. The `v33-r4` state still identified `ckpt_027` as its pending silhouette review. Its SHA-256 was `a57fb32aa9c6d2f55eac507887a63f2156b142add5d4722c7f1be9a417defa05`. The state, registry, four pending PNGs, approved reference originals and archived copies, goal, and plan all verified. All 29 saved `v33-r4` producer records matched their OpenCode prompt, response, session, and script digests. All 29 execution authorization records matched the corresponding Qwen scripts. [Gemini run state](../../output/zelda-v33-r4-gemini-high-gpu-20261127-214515/production_state.json)

The audit used `openai/gpt-6.2-sol` through fresh, isolated OpenCode CLI sessions. The generic vision preflight correctly identified the two test shapes and their positions. The comparison reviewed `ckpt_027` first, followed by six archived candidates. All seven sessions were distinct and used the same silhouette prompt digest, four approved reference JPG digests, four ordered 480 × 600 clay views, and the existing 75-point gate. Historical review records bind the raw PNG digests but omit the contemporaneous framing metadata, which is available for the pending candidate. The compared images are the archived renders, so separate render execution and noise can vary. [Vision preflight](../../output/v33-gpt-review-preflight/vision.json) · [Comparison manifest](../../output/zelda-v33-gpt-cold-review-20261129/comparison.json)

The audit uses a separate output directory for requests, raw responses, and review evidence. Its records identify both reviewer IDs and the source registry, state, and provenance digests. The archived Gemini run and its pending-review pointer remain intact. The comparison is diagnostic evidence and has no authority to advance a production gate. The V3 production resume path still requires the original reviewer identity. [Archive review command](../../scripts/review_harness_v3_checkpoints.py)

## Results

| Archive | Checkpoint | Earlier in-run Gemini score | Cold GPT score | GPT critical defects |
| --- | --- | ---: | ---: | ---: |
| v33-r4 candidate 04 | `ckpt_027` | Unscored | 64 | 0 |
| v33-r4 candidate 00 | `ckpt_002` | 54 | 66 | 0 |
| v33-r2 candidate 04 | `ckpt_031` | 73 | 67 | 0 |
| v32-r5 candidate 03 | `ckpt_021` | 64 | 64 | 0 |
| v32-r9 candidate 03 | `ckpt_019` | 64 | 70 | 0 |
| v32-r9 candidate 04 | `ckpt_025` | 65 | 67 | 0 |
| v33-r3 candidate 04 | `ckpt_025` | 60 | 62 | 0 |

Every initial GPT review failed the silhouette gate. GPT found major issues involving proportions, torso, and legs in all seven reviews. It also reported sleeve and arm issues in six, and repeatedly identified rear hair volume as a silhouette problem. The two `v33-r4` candidates had the same measured whole-body ratio of 7.20 heads and 21 meshes. The retained waist change in `ckpt_027` accounts for a visible regional difference, while its 64-point whole-view score is two points below the same-run baseline. [Pending-candidate GPT review](../../output/zelda-v33-gpt-cold-review-20261129/01/review.json) · [Baseline GPT review](../../output/zelda-v33-gpt-cold-review-20261129/02/review.json)

The `v33-r4` baseline was seeded from `v33-r2/ckpt_031`. Its six recorded measurement groups are identical to the seed candidate's. The corresponding render pairs differ by less than 0.006 mean RGB levels on a 0–255 scale. GPT gave these nearly identical inputs 66 and 67. The much larger discrepancies involving earlier Gemini results combine reviewer, protocol, and run differences. Together, the evidence supports a persistent visible issue in whole-character proportions and garment fit. The current samples cannot isolate reference interpretation, base-mesh limits, or Qwen capability because the producer and base-mesh strategy were shared. The silhouette views do not establish detailed facial likeness.

The two repeat reviews used identical prompt and attachment digests and new GPT sessions. The pending `ckpt_027` scored **64 then 68**. The best initial candidate, `v32-r9/ckpt_019`, scored **70 then 69** and remains the best-scoring diagnostic in the set. All four results recorded zero critical defects and failed the 75-point gate. The observed four-point spread for a fixed candidate shows why small score changes need corroborating evidence from the renders. [Repeat comparison](../../output/zelda-v33-gpt-cold-review-repeat-20261129/comparison.json)

## Reliability

- The previous sandbox suite reported 127 passes, 15 failures, and one skip. `uvx` logs show write-denied cache lock creation, and Xvfb logs show listener bind failures. With host access, all five failures outside the lifecycle and historical-reference groups cleared. The host non-lifecycle suite reported 131 passes, one failure, and one skip. [Host results](../../output/v33-gpt-reliability-20261129/host-suite.log)
- Eight lifecycle cases passed in a private Blender runtime, covering process reuse, idle stop, external-process protection, wrapper recovery, and backup restoration. The opt-in V3 live MCP test also passed with a generic fixture on a separate port. [Lifecycle results](../../output/v33-gpt-reliability-20261129/lifecycle.log)
- The two OpenCode reload cases passed against a private loopback server after correcting test-server authentication, the isolated Blender add-on settings, and explicit OpenCode config loading. The shared OpenCode service was outside those runs. The host retests cleared all 14 runtime failures across the separate invocations. [Crash and reload case](../../output/v33-gpt-reliability-20261129/reload-retry-suite.xml) · [Startup and discovery case](../../output/v33-gpt-reliability-20261129/reload-config-suite.xml)
- The historical fixture expects the original `images.jpg` with the SHA-256 recorded in `2c9f916:output/zelda_reference/inputs.sha256`. An exact-hash search of 4,723 image files in the workspace and archived uploads, plus 420 local Git blobs, found no match. The archived render and `.blend` files are also absent. A reproduction showed that an unrelated file with the same name could previously validate historical evidence because the loader supplied path-derived placeholder digests for absent artifacts. The loader now checks the recorded reference digest and uses hashes from actual artifact bytes. The original fixture test still fails and the new regression test checks both conditions. [Original baseline audit](../harness-v3-root-cause-analysis.md)
- The host non-lifecycle suite after the historical evidence fix recorded 134 passes, one skip, and the single historical fixture failure. [Latest host results](../../output/v33-gpt-reliability-20261129/host-suite-historical-integrity.log)
- Resume validation now checks the seed checkpoint and every digest recorded in production state. A regression test proves that a changed seed is rejected. A second test proves that the archived pending-review path leaves fixture state intact and rejects a changed stored render. Focused suites passed 61 tests with the live check opt-in skipped in that invocation.

## Production status

The inspected artifacts remain diagnostics. The silhouette gate is 75, modeling 80, materials 86, rigging and animation 65, and final release 85. No candidate in this audit earned silhouette approval. The latest checkpoint, reviewer migration evidence, and test logs are available independently of asset production.

## Archived silhouette and attachment review

Blender MCP opened three preserved `.blend` checkpoints and measured five joins on the evaluated scene. `codex/gpt-6.2-sol` reviewed the four archived views per candidate with the same prompt and reference files in sessions separate from Qwen's production sessions. The file digests for the source checkpoints, renders, references, and production records matched after the audit. The historical reviewed candidates have raw render digests, and only the pending candidate has archived framing metadata. [GPT comparison](../../output/zelda-v33-archive-audit-gpt/comparison.json) · [Blender MCP measurements](../../output/zelda-v33-archive-audit-mcp/report.json)

| Archive | Checkpoint | GPT score | Critical defects | Silhouette gate (75) |
| --- | --- | ---: | ---: | --- |
| v32-r9, highest score in prior GPT reviews | `ckpt_019` | 72 | 0 | Fail |
| v33-r4, baseline | `ckpt_002` | 67 | 0 | Fail |
| v33-r4, pending candidate | `ckpt_027` | 71 | 0 | Fail |

All three visual reviews found a small head relative to body height, insufficient rear hair volume, and a weak waist-to-hip transition. The four-point increase between the v33-r4 candidates equals the spread previously observed when reviewing the same archived candidate twice. [Prior repeat reviews](../../output/zelda-v33-gpt-cold-review-repeat-20261129/comparison.json)

Of the five measured joins, only the waist band and tunic panels differed between `ckpt_002` and `ckpt_027`. The maximum outward gap fell from 50.6 mm to 36.8 mm and the maximum inward distance fell from 49.8 mm to 37.0 mm. The share of samples within the diagnostic tolerance rose from 63.9% to 68.3%, and intersecting triangle pairs increased from 212 to 316. The two sleeve joins still had a 38.4 mm maximum outward gap, the boot-to-trouser join 44.8 mm, and the rear-hair-to-cap join 69.3 mm. These values are limited to the sampled regions and depend on the sampled surfaces. The 12 mm outward and 10 mm inward allowances apply to the attachment diagnostic. Intersections can occur at intentional garment overlaps. [Join bounds, sample counts, and intersections](../../output/zelda-v33-archive-audit-mcp/report.json)

### Candidate comparison by category

| Checkpoint | Silhouette and anatomy / 20 | Hair / 15 | Costume / 15 | Hands, boots and accessories / 10 | Estimated heads tall |
| --- | ---: | ---: | ---: | ---: | ---: |
| `ckpt_019` | 15 | 10 | 10 | — | 6.98 |
| `ckpt_002` | 14 | 9 | 8 | 5 | 7.20 |
| `ckpt_027` | 14 | 10 | 9 | — | 7.20 |

The dashes indicate categories omitted by the reviewer. The anatomical estimate uses the same `ANAT_Head` group in all three scenes. The later waist revision closes the largest gap by 7.3 mm compared with `ckpt_019`, while its maximum inward distance is 4.4 mm greater and tolerance coverage is lower at 68.3% against 70.9%. Its lower costume score and the mixed join results leave `ckpt_027` without a demonstrated overall advantage. `ckpt_019` remains the highest-scoring diagnostic, and `ckpt_027` documents a more compact local gap. [Independent review records](../../output/zelda-v33-archive-audit-gpt/comparison.json) · [World-space measurements](../../output/zelda-v33-archive-audit-mcp/report.json)

The recheck verified all 52 checkpoint hashes in the two source registries and all 47 distinct files bound to the three candidates' diagnostic reviews. It reparsed each stored raw GPT response to reproduce the score and assessment, verified the common prompt and attachment digests, and matched all three review session IDs to successful responses separate from the producer sessions.

### Fixed-camera recheck

Blender MCP opened each preserved `.blend` in an isolated runtime and rendered four clay views with the same orthographic camera transforms, world scale, studio lighting, 480 × 600 resolution, and eight Cycles CPU samples. Independent GPT sessions used the same prompt and four verified reference digests. The audit rehashed all 59 input and evidence files and reproduced the published scores from the raw GPT responses. [Fixed-camera comparison and evidence](../../output/zelda-v33-archive-fixed-camera/comparison.json)

| Checkpoint | Archived-render GPT / 100 | Fixed-camera GPT / 100 | Silhouette and anatomy / 20 | Hair / 15 | Costume / 15 | Hands, boots and accessories / 10 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `ckpt_019` | 72 | 70 | 14 | 11 | 9 | 5 |
| `ckpt_002` | 67 | 72 | 14 | 10 | 10 | 7 |
| `ckpt_027` | 71 | 67 | 13 | 10 | 9 | — |

All fixed-camera reviews reported zero critical defects and failed the 75-point gate. The rank changed between the two audits. `ckpt_027` tied `ckpt_019` on costume in the fixed-camera reviews and still had a lower holistic score. GPT described a pronounced inward waist break above a shallow hip flare on `ckpt_027`. The smaller local attachment gap therefore has no demonstrated overall silhouette advantage in either audit.

Under the common projection, whole-contour overlap between `ckpt_002` and `ckpt_027` was 99.1% to 99.6% across the four views, measured as the intersection divided by the union of the two opaque masks. Every changed mask pixel fell in the waist and hip height band from 0.84 m to 1.10 m. The controlled comparison reduces framing uncertainty and still combines visual changes with the variation of individual GPT judgments. [Bound contour measurements](../../output/zelda-v33-archive-fixed-camera/silhouette_delta.json)
