# Installation Guide

## Prerequisites

- Linux host with `python3` (>= 3.10), `uv`/`uvx`, `blender`, and `Xvfb`
- `MCP for Blender` addon installed in Blender
- Optional: `nvidia-smi` for GPU health checks and VRAM monitoring

## Fresh Installation

```bash
git clone <REPOSITORY_URL> opencode-blender-mcp-lifecycle
cd opencode-blender-mcp-lifecycle
./scripts/install.sh /path/to/target/project
```

### Installer Flags

- `--dry-run`: Print planned changes without writing files
- `--force`: Overwrite an existing unmanaged `.opencode/mcp/blender/` directory or conflicting `mcp.servers.blender` registration (after creating a backup)
- `--reset-config`: Replace existing `.opencode/mcp/blender/config.json` with repository defaults
- `--no-validate`: Skip post-install syntax and config validation
- `--with-production`: Install the portable OpenCode production runner, Blender MCP, and bundled production skills
- `--with-orchestration`: Install `blender_orchestration/` and `scripts/benchmark_preflight.py` into `<target>/.opencode/orchestration/`
- `--with-policy`: Install `.opencode/AGENTS.md` if missing; if an existing `.opencode/AGENTS.md` is present, preserve it untouched and write `.opencode/AGENTS.blender-skills.md` instead
- `--merge-policy`: Safely back up an existing `.opencode/AGENTS.md` and append/update a delimited `BLENDER-SKILLS MANAGED POLICY` block
- `--skills-source <dir>`: Copy an OpenCode-compatible skills tree (validated to include `blender-director/SKILL.md` and shared `references/`) into `<target>/.opencode/skills/`

### Installing the OpenCode Production Runner

```bash
./scripts/install.sh --with-production /path/to/target/project
```

The [production guide](native-opencode-character-production.md) covers model selection and the generated artifacts. Existing project skills are preserved. A conflicting file is backed up when explicitly replaced with `--force`.

## Installing into Nightfall Survivors (Future Example)

To install into `/home/jhkim/tools/survivor-game-3d` later:

```bash
cd /path/to/opencode-blender-mcp-lifecycle
./scripts/install.sh /home/jhkim/tools/survivor-game-3d
cd /home/jhkim/tools/survivor-game-3d
opencode reload
opencode mcp list
```

## Updating an Existing Installation

```bash
cd /path/to/opencode-blender-mcp-lifecycle
git pull
./scripts/update.sh /path/to/target/project
```

- Preserves custom settings in `<target>/.opencode/mcp/blender/config.json` while deep-merging any newly added default keys (use `--reset-config` to reset).
- Creates a rollback backup under `<target>/.opencode/mcp/.backups/`.
- Refreshes the runner and bundled skills for projects installed with `--with-production`.
- Does not terminate active Blender processes unnecessarily.

## Uninstalling

```bash
cd /path/to/opencode-blender-mcp-lifecycle

# Preview what will be removed
./scripts/uninstall.sh --dry-run /path/to/target/project

# Remove managed files and the managed 'blender' server entry
./scripts/uninstall.sh --yes /path/to/target/project
```

Add `--purge-runtime` if you also want to remove `.opencode/mcp/blender/runtime/` logs and backups. Unrelated `opencode.json` settings, other MCP servers, project-owned skills and agents, user files, and generated assets are preserved.
