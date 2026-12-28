# Pi Runtime Support (Software Factory 4.7)

Software Factory 4.7 supports both OpenCode and Pi (`https://pi.dev/`) from one shared source of truth.
Agent prompts, slash commands, skills, language standards, and security policies are compiled from the same kit files for both runtimes.

## Prerequisites

Software Factory never installs external tools. Install these tools yourself before you use the Pi runtime:

- Node.js 22.19 or newer
- Pi CLI (`@earendil-works/pi-coding-agent`):
  - Managed installer: `curl -fsSL https://pi.dev/install.sh | sh`
  - Direct npm install: `npm install -g --ignore-scripts @earendil-works/pi-coding-agent`
- Core kit tools: Python 3.14+, Git, Worktrunk (`wt`), and `jq`

## Install and Runtime Selection

Run `./install` from the kit root:

```bash
./install --runtime opencode   # OpenCode only
./install --runtime pi         # Pi only
./install --runtime both       # Both OpenCode and Pi
```

When `--runtime` is omitted:

1. If only OpenCode is on `PATH`, the installer configures OpenCode.
2. If only Pi is on `PATH`, the installer configures Pi.
3. If both OpenCode and Pi are on `PATH`, non-interactive mode (`--yes`) configures `both` with `opencode` as default. Interactive mode asks which runtime is the default for `bin/factory` (defaulting to `opencode` on upgrades from 4.5 or 4.6).

Pass `--default-runtime opencode|pi` to set the default runtime explicitly. The active runtime configuration is stored in `~/.config/factory/runtime.json`.

## Installed Layout for Pi

All rendered machine-local files live under `${XDG_CONFIG_HOME:-$HOME/.config}/factory/rendered/pi/`:

- `policy.json`: compiled from `opencode/factory.jsonc` with relocated kit paths and merged `extra-permissions.json` rules.
- `models.json`: resolved model IDs from `models.json` plus optional `models-pi.json` overrides.
- `agents/factory-*.md`: system prompts for all 10 factory roles.
- `prompts/factory*.md`: 20 slash-command prompt templates.
- `extension-sha256.txt`: SHA-256 manifest of the pure TypeScript extension files.

Global symlinks under `${PI_CODING_AGENT_DIR:-$HOME/.pi/agent}/`:

- `extensions/factory` -> `<kit>/pi/extensions/factory`
- `prompts/factory*.md` -> `~/.config/factory/rendered/pi/prompts/factory*.md`
- `skills/<skill>` -> `<kit>/skills/<skill>`

Installing the extension globally ensures security enforcement runs in every mode (interactive, print, and JSON) without relying on project trust files.

## Model Configuration

When `--runtime both` is active, Software Factory uses one shared `~/.config/factory/models.json`.
If provider IDs differ between OpenCode and Pi, create an optional `~/.config/factory/models-pi.json` with only the overridden roles.
Use `factory-models discover --runtime pi` to parse `pi --list-models` table output.

## Launching Pi and Headless Runs

Start the orchestrator in a target repository base worktree:

```bash
factory --runtime pi
```

Runtime selection precedence: `--runtime` flag > `.factory/runtime` > `~/.config/factory/runtime.json` > auto-detect.
`bin/factory` refuses `-ne` and `--no-extensions` when launching Pi so the security policy extension cannot be disabled.

For scripted runs and `factory-eval`, use the headless wrapper:

```bash
factory-pi-run --agent factory-builder "Implement task T-1"
```

## Security Parity and Differences

The pure TypeScript extension under `pi/extensions/factory/` enforces all 15 Software Factory security controls:

- `policy.ts`: blocks `codemode`, denies `edit_protected_control_plane` (including `.pi/*` and `.factory/checks.txt`) for all agents, prompts with fail-closed confirmation for `edit_protected_repo` on builders, blocks shell metacharacters on read-only reviewers, denies `factory-gate*` / `factory-checks*` / `factory-integrity*` chaining, denies secret `read` patterns, denies `rg --no-ignore` and `rg --unrestricted` (while allowing `rg --hidden`), and blocks injected `FACTORY_*` environment variables.
- `path-guard.ts`: sanitizes `PATH` from `~/.config/factory/path.sh` and strips blocked `FACTORY_*` environment variables.
- `subagent.ts`: runs subagents as isolated `pi --mode json -p --no-session` child processes with `AbortSignal` cleanup, max 4 concurrent subagents, verifier model-family separation, and per-call confirmation for `factory-builder-strong`.
- Confirmations are never persisted: Pi has no Always-allow database, and headless calls without an interactive UI fail closed.

## Uninstall

Run `./install --remove` or `factory-uninstall` to remove all Pi and OpenCode symlinks created by the kit.
