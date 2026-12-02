# Blender production documentation

Start with the [native OpenCode GPT production guide](native-opencode-character-production.md) for a fresh original character run. It covers reference manifests, model selection, validation, and release evidence.

## Setup and operation

- [Installation](installation.md) and [configuration](configuration.md)
- [Blender MCP lifecycle](blender-mcp-lifecycle.md) and [GPU safety](gpu-safety.md)
- [Approved Blender base meshes](base-mesh-architecture.md)
- [Benchmark modes and reference policy](benchmark-policy.md)
- [Recovery from a failed or interrupted run](autonomous-production-recovery.md)

## Design and quality checks

- [OpenCode skill routing and Blender MCP](orchestration-architecture.md)
- [Character visual QA](character-visual-qa.md)
- [Production stages and quality gates](production-quality-pipeline.md)
- [Benchmark quality evaluation](benchmark-quality-evaluation.md)

## Earlier workflows and reports

- [V3 Qwen production workflow](harness-v3.md) and [GPT-supervised Qwen production](supervised-production.md)
- [V3 root-cause analysis](harness-v3-root-cause-analysis.md) and [V3 validation](harness-v3-validation.md)
- [Production reports](reports/) and [benchmark prompts](benchmarks/)

Historical reports describe the runs they were written for. Find the current run's checkpoint registry, renders, validation, and reviewer receipts in its own `output/` directory.
