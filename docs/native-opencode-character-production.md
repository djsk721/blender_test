# Original character production with OpenCode GPT

The V3 `gpt-first` harness accepts a frozen original design and a manifest of visual benchmarks. It verifies that the configured model is registered in OpenCode and uses the same GPT ID for both roles. OpenCode launches a temporary producer session with the required native skills and their supporting files. The harness validates and records the exact Blender script from each producer response before sending it through Blender MCP.

## Run an original design

Prepare a UTF-8 design specification and a reference manifest with SHA-256 hashes and a purpose for each benchmark. Use an unused local Blender port and a new output directory. Select an authenticated OpenCode GPT model from `opencode models --standalone`.

```sh
python scripts/run_harness_v3.py \
  --production-profile gpt-first \
  --producer-model-id openai/gpt-6.2-astra \
  --asset-name Original_Adventurer \
  --prompt 'Produce the frozen original action RPG character design' \
  --design-spec /absolute/path/to/design-spec.md \
  --reference-manifest /absolute/path/to/reference-manifest.json \
  --run-dir /absolute/path/to/new-production-run \
  --blender-port 9887 \
  --animation-mode animated
```

The harness loads all 18 required skills through OpenCode and saves receipts under `native_skill_preflight/`. It produces a reference analysis and plan before starting Blender, then loads the relevant specialist workflows for each modeling step. Failed provider calls, missing skill receipts, technical errors, and insufficient visual evidence stop the dependent stage.

## Evidence and release

Each candidate uses fixed comparison framing and retains the rendered views, a Blender checkpoint, scene measurements, and separate technical validation. Three fresh OpenCode reviewer sessions receive the blind candidate ID, the frozen design, the render images, and the benchmark images. Reviewer sessions have tools disabled. Each independent result and its attachment hashes are stored with the candidate. A candidate must receive at least two passing judgments with no critical or major defect. The aggregate records the median, score spread, and verdict disagreements.

| Gate | Score floor |
| --- | ---: |
| Silhouette | 75 |
| Modeling | 80 |
| Materials | 86 |
| Rigging and animation | 65 each |
| Final release | 85 |

The final diagnostics directory contains the fixed views, facial close-ups, benchmark sheet, export validation, and three final reviews. The release directory is created after the final visual gate, clean GLB reimport, and checkpoint reopen. Source, permissions, model, session, image, script, and checkpoint evidence remains in the run directory.

The required workflows and their references are under [`.opencode/skills`](../.opencode/skills). The pack includes its [MIT license](../.opencode/skills/LICENSE) and [upstream release and revision](../.opencode/skills/UPSTREAM.json).
