# V3: reference-guided character production

This page documents the V3 Qwen profile. For the default model-selectable OpenCode profile, use the [current production guide](native-opencode-character-production.md).

V3 supports two geometry strategies in the same reference-guided character pipeline: `FROM_SCRATCH` (default, no base inputs) and `BASE_MESH` (verified anatomical starting mesh). Legacy workflows remain available. The producer is locked to `strata/sc117-qwen38-abliterated-iq3_s`. Select a reviewer with `--reviewer-model-id` or `BLENDER_V3_REVIEWER_MODEL_ID` and independently verify vision support before launch. The example uses `openai/gpt-6.2-sol`. No automatic fallback is used. Reviewers cannot submit executable asset code. The execution path records the producer session and hashes the exact source before dispatch. Static Python checks are diagnostics and policy guardrails, **not** a sandbox for arbitrary untrusted Python.

The following historical Cordelia Vasko example expects a reference manifest and production brief in `references/cordelia_vasko/`. Restore those benchmark inputs from their original source before running this example in a dedicated tmux session from the project root.

```bash
goal=$(cat references/cordelia_vasko/goal.txt; printf x)
python3 -u scripts/run_harness_v3.py --production-profile legacy-qwen \
  --model strata/sc117-qwen38-abliterated-iq3_s --prompt "${goal%x}" \
  --run-dir output/cordelia-v3-new-run --asset-name Cordelia_Vasko \
  --reference-manifest references/cordelia_vasko/manifest.json --animation-mode animated \
  --geometry-strategy BASE_MESH \
  --base-mesh-manifest assets/approved_base_meshes/blender_human_base_meshes/provenance.json \
  --base-mesh-name GEO-body_female_stylized \
  --blender-port 19989 --max-stage-corrections 3 --render-device CPU \
  --reviewer-model-id openai/gpt-6.2-sol
```

Use a fresh run directory and an unused port. `--render-device CPU` selects CPU rendering and software viewport. The harness snapshots original references byte-for-byte and keeps a digest link from each bounded attachment to its source. Both Qwen and the reviewer receive pixels through `opencode run --file`. Pixel support was checked with synthetic colored shapes. Provider errors block approval even if the CLI returns zero.

Use `--geometry-strategy FROM_SCRATCH` and omit both `--base-mesh-*` arguments for an empty scene.

Check the [base library workflow](base-mesh-architecture.md) before selecting a name. Missing inputs, digest mismatches, non-mesh objects and inexact names stop preflight. Qwen's first silhouette edit must call `load_approved_body()` and change its vertex geometry. The executor records the loaded object's source, compares before/after body topology, and enforces body continuity across later edits. Independent review, not a successful import or shape hash change, determines whether the character matches.

Qwen analyzes the references, then owns the locked design and scripts. Independent silhouette approval precedes separate face, hair and costume phases. The combined modeling gate precedes materials, which precede rigging and then animation. Legacy aggregate score cutoffs are retained (75 silhouette, 80 modeling, 86 lookdev, 65 motion, 85 final with the frozen rubric/category floors). Face, hair and costume have separate phase progress checks. Only the workflow captures, reloads, and exports candidates; no interactive production edits are required. Each review iteration saves source, execution record, scene measurements, checkpoint, and render evidence. Reviews of regressions are kept, but corrections continue from the selected candidate. A failed or unavailable gate never approves release.

For a controlled regional experiment, use `--silhouette-seed-run` with a completed matching diagnostic run, a fresh directory and port, and `--silhouette-repair-region` to select one implicated region. The new run independently reviews the seed and limits each segmented correction to the chosen region. The experimental region is recorded in the new run identity and must match on resume.

Use `--reviewer-model-id codex/gpt-6.2-sol` to select an authenticated Codex CLI as the reviewer. It uses an isolated read-only session, and any tool activity invalidates the review. When moving a diagnostic between reviewer transports, use a fresh seed run with `--allow-reviewer-change`. The harness records both reviewer identities and performs a fresh review before it applies corrections.

For recovery, inspect `production_state.json` and `checkpoints/registry.json`. With the same goal, models, reference manifest, geometry strategy, exact approved base source (if applicable), port, mode, asset and budget, repeat the command with the recorded `--resume-checkpoint` path; the stage is derived from the ledger. Restore the files matching the recorded hashes; do not modify manifest metadata to make a different source pass. If review was interrupted after a checkpoint and renders were recorded, the pending evidence is rehashed and reviewed rather than promoted automatically. There is no checkpoint-based resume before any candidate has been saved. Do not copy an arbitrary `.blend` into the registry or resume a historical diagnostic run as an A/B arm.

The root causes and baseline test failures are tracked in [the V3 audit](harness-v3-root-cause-analysis.md).
