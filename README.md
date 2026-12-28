<p align="center">
  <img src="docs/assets/hero-banner.jpg" alt="Software Factory 4.7 architecture banner showing isolated worktrees, multi-agent workflow stages, and deterministic quality and security gates" width="840">
</p>

# Software Factory

A deterministic multi-agent software engineering workflow for OpenCode and Pi, with isolated Git worktrees, language-aware quality gates, and security scanners.

![Version 4.7](https://img.shields.io/badge/version-4.7-blue)
![License MIT](https://img.shields.io/badge/license-MIT-green)
![Runtimes](https://img.shields.io/badge/runtimes-OpenCode%202.3.2%2B%20%7C%20Pi-orange)
![Python 3.14+](https://img.shields.io/badge/python-3.14%2B-yellow)

The version 3.7 layout stays available at the annotated tag `v3.7.0`.

## 1. Project Description

Software Factory is a workflow kit for OpenCode and Pi. It runs a structured engineering pipeline: plan, build, verify, review, and ship. The pipeline uses isolated Git worktrees, strict least-privilege agent permissions, and deterministic Python 3.14+ and shell gates.

Why Software Factory:

- Strict role separation between the orchestrator, planner, builder, verifier, reviewer, and retro agents.
- Deterministic Python offload for gates and records (`factory-gate`, `factory-checks`, `factory-security`, `factory-workflows`).
- Per-language context filtering across 9 stacks.
- Worktrunk (`wt`) worktree isolation. The factory denies `git worktree`.
- Protected-path enforcement for CI pipelines, business rules, and factory state.

## 2. Install Process

### Prerequisites

- OpenCode 2.3.2 or newer, or Pi
- Python 3.14 or newer
- Git, `jq`, and Worktrunk (`wt`)
- `gh` or `glab` for shipping

The installer never installs external tools. If a tool is missing, it prints the install command for you to run.

### Fresh install

1. Clone this repository to a folder of your choice, for example `~/factory-kit`.
2. Preview the install, then apply it:

```bash
./install --dry-run
./install
```

See `docs/install.md` for the install options, including `--dry-run` and `--yes`.

### Initialize a target repository

From the `main` or `master` worktree of a target Git repository, run zero-parameter `factory-init`:

```bash
factory-init
```

Then start OpenCode or Pi in that worktree and run `/factory-status`.

### Uninstall

```bash
factory-uninstall --dry-run
factory-uninstall
```

## 3. How to Use the Factory

### Standard pipeline

1. `/factory <request>`: plan the request into a spec and numbered tasks with acceptance criteria.
2. `/factory-build <request> <task>`: implement the task in an isolated worktree with `factory-builder`, or `factory-builder-strong` for escalation.
3. `/factory-verify <request> <task>`: run `factory-verifier` with `factory-gate full` and record `APPROVE` or `CHANGES`.
4. `/factory-review <request>`: run the read-only review specialists against the request diff.
5. Ship: `factory-orchestrator` runs `factory-ship <request>` only after your explicit approval. There is no `/factory-ship` slash command.

### Standalone build and verify commands

- `/factory-build-standalone`: run `factory-builder` on a prompt or plan with `factory-gate fast`.
- `/factory-build-strong-standalone`: run `factory-builder-strong` standalone.
- `/factory-verify-standalone`: run `factory-verifier` standalone with `factory-gate full`.

### User-confirmed protected change flows (BRC and CIC)

Agents cannot edit business rules or CI pipeline files directly.

- Business rule change (`BRC-n`): approve with `factory-approve --brc`, then apply with `factory-run --apply-brc <request> BRC-n`.
- CI pipeline change (`CIC-n`): approve with `factory-approve --cic`, then apply with `factory-run --apply-cic <request> CIC-n`.

### Architecture

| Agent | Role | Boundary |
| --- | --- | --- |
| `factory-orchestrator` | Plans the request and dispatches stages | Coordinates. Ships only after user approval. |
| `factory-planner` | Writes the spec and tasks | Does not implement code. |
| `factory-builder` | Implements one task in a worktree | Runs `factory-gate fast`. |
| `factory-builder-strong` | Handles escalation and merge resolution | Same write boundary as the builder. |
| `factory-verifier` | Runs acceptance checks | Only this role runs `factory-gate full`. |
| `factory-reviewer` and `review-rules`, `review-bugs`, `review-history`, `review-score` | Review the request diff | Read-only. |
| `factory-retro` | Counts repeated failure patterns | Reads local factory records. |

## 4. Project Features

- 10 specialized OpenCode agents and slash commands for the standard pipeline, plus standalone build and verify commands.
- Hardened least-privilege permissions, including trailing denies against shell chaining, redirection, and dangerous Git flags.
- Per-language context filtering and best-practices skills for `python`, `java`, `js-ts`, `rust`, `go`, `web-ui`, `docker`, `helm`, and `k8s`.
- Deterministic quality and security gates: `factory-gate`, `factory-checks`, `factory-integrity`, `factory-security`, and `factory-load`.
- Worktrunk integration for isolated sibling worktrees, copy of gitignored vendored dependencies, and continued branches (`factory-continue`).
- `factory-stash`: a worktree-scoped stash wrapper. Direct `git stash` is denied.

### Supported languages and toolchains

| Stack | Default checks |
| --- | --- |
| Python | Pyright by default, Ruff, pytest, Hypothesis, mutmut |
| Java/Kotlin | Maven or Gradle, PMD, Checkstyle, Spotless, PITest, jqwik |
| JS/TS | `tsc`, ESLint or Biome, Jest or Vitest, StrykerJS, fast-check |
| Web UI | Playwright and `chrome-devtools-mcp` property checks |
| Rust | clippy, rustfmt, nextest, cargo-mutants, cargo-deny |
| Go | `go vet`, golangci-lint, staticcheck, `pgregory.net/rapid` |
| Docker | Hadolint and Trivy config |
| Helm | Helm lint and template checks |
| Kubernetes | kubeconform, kube-linter, and Trivy |

### Security and trust model

- The kit stores no credentials and sends no telemetry.
- `./install --dry-run` prints planned actions and changes nothing.
- Protected-path hooks require user confirmation (`BRC-n` and `CIC-n`) before business rules or CI pipelines change.
- Scanner output uses deterministic secret redaction.
- Smart-gate selects checks from the changed files. It skips `static.hygiene` for `docs-only` and `static-assets` changes, and runs it for code, test, config, container, infrastructure, and dependency changes.
- A repository can add a deterministic hygiene hook at `.factory/hygiene.py`. The gate runs it only after a terminal approval with `factory-gate --approve-hygiene`. Exit `0` is pass, exit `5` is warn, and any other exit or a timeout is fail.
- The design uses agent permissions and isolated worktrees. It does not add a sandbox.

## Documentation

| Guide | Topic |
| --- | --- |
| [docs/install.md](docs/install.md) | Install and upgrade |
| [docs/pi-runtime.md](docs/pi-runtime.md) | Pi runtime |
| [docs/models.md](docs/models.md) | Model discovery and selection |
| [docs/worktrunk.md](docs/worktrunk.md) | Worktrunk and project initialization |
| [docs/lang-context-filter.md](docs/lang-context-filter.md) | Per-language context filtering |
| [docs/ci-confirm.md](docs/ci-confirm.md) | CI pipeline change confirmation |
| [docs/branch-continue.md](docs/branch-continue.md) | New request on an existing factory branch |
| [docs/property-setup.md](docs/property-setup.md) | Guided property-testing setup |
| [docs/standalone-agents.md](docs/standalone-agents.md) | Standalone build and verify agents |
| [docs/path.md](docs/path.md) | PATH resolution |
| [docs/git-stash.md](docs/git-stash.md) | Git stash on factory branches |
| [docs/wt-copy-ignored.md](docs/wt-copy-ignored.md) | Copy gitignored vendored dependencies |
| [docs/migration-from-4.5.md](docs/migration-from-4.5.md) | Migration from version 4.5 |

The `tests/` directory contains the verification suites for this kit.

## Attributions

Software Factory includes or adapts work from Matt Pocock (`mattpocock/skills`) and Lauren Tan (`pstack`). It also credits ideas from Andrej Karpathy, the Claude Code `code-review` plugin, and OWASP, without copying their text. OpenCode, Pi, and Worktrunk are external runtimes and tools. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## License

Licensed under the MIT License. See [LICENSE](LICENSE) for the full text and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for third-party licenses and attributions.
