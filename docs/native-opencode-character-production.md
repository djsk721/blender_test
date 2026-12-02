# Character asset production with OpenCode

The default V3 profile uses the OpenCode model selected with `--model`. It runs Blender scripts through the target project's Blender MCP and records the producer session, native skill calls, script hashes, and Blender evidence. `--reviewer-model` optionally selects a vision-capable OpenCode model for independent visual review. The producer and reviewer can use different providers or the same model in separate sessions.

## Install and run in another project

From this repository, install the lifecycle wrapper, runner, and bundled production skills into a target OpenCode project. The target needs OpenCode with access to the selected model, Python 3.10+ with Pillow, and the Blender/MCP dependencies in the [installation guide](installation.md).

```sh
./scripts/install.sh --with-production /path/to/target/project
cd /path/to/target/project
opencode models --standalone
```

Set `PRODUCER_MODEL` to an ID listed by OpenCode, in `provider/model` form. To add independent review, set `REVIEWER_MODEL` to a vision-capable ID and pass `--reviewer-model "$REVIEWER_MODEL"`. The runner also accepts provider-defined variants in model IDs such as `provider/model#variant`.

```sh
python3 .opencode/orchestration/scripts/run_harness_v3.py \
  --model "$PRODUCER_MODEL" \
  --asset-name Marsh_Courier \
  --prompt 'Create an original stylized marsh courier with a rust-red rain cape and reed satchel' \
  --run-dir output/marsh-courier
```

The OpenCode profile defaults to a static character. Specify `--animation-mode rigged` or `--animation-mode animated` for motion deliverables. Choose a free local port with `--blender-port` when the default port, 9878, is in use. Use the same command at the source checkout with `python3 scripts/run_harness_v3.py`; add `--project-root /path/to/target/project` to use the target's MCP, skills, and provider settings directly.

## Design inputs

- A written `--prompt` works on its own. A `--design-spec` file can freeze a longer original design.
- Supply `--reference-manifest` to use approved images as the asset design. The manifest records each image's role, purpose, and SHA-256 digest. See the [manifest format and reference workflow](harness-v3.md).
- With both `--design-spec` and `--reference-manifest`, the written design establishes the asset identity and the images establish visual quality benchmarks.
- `FROM_SCRATCH` is the default geometry strategy. `BASE_MESH` requires a verified [anatomical source manifest and exact mesh name](base-mesh-architecture.md).

## Artifacts and review

Each run records its inputs, stage evidence, measured scene checks, render views, and checkpoints. Successful exports are reopened in Blender and the GLB is reimported into a clean scene for validation.

| Model selection | Output | Run report |
| --- | --- | --- |
| Producer only | `generated/<asset>.blend` and `generated/<asset>.glb` | `visual_review: SKIPPED`, `export_approved: false` |
| Producer and independent reviewer | `final/<asset>.blend` and `final/<asset>.glb` after approval | `export_approved: true` |
| A required technical or configured visual check fails | Diagnostic checkpoints and evidence | `status: BLOCKED` |

With independent review configured, each candidate receives three blind judgments from fresh OpenCode sessions. At least two judgments must pass and any critical or major reported defect prevents approval. Configured reviewer errors block approval and preserve the candidate evidence for diagnosis.

The explicit `gpt-first` and `legacy-qwen` profiles preserve the model policies of historical benchmark runs. Use `scripts/update.sh /path/to/target/project` from a newer checkout to refresh a production installation.
