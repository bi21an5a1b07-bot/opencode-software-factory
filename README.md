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

Then run `factory` in that worktree to start `factory-orchestrator`, the default agent. Write your request to it in plain language.

### Uninstall

```bash
factory-uninstall --dry-run
factory-uninstall
```

## 3. How to Use the Factory

### Talk to the orchestrator

Open the base worktree of your initialized repository, for example `main`, and run:

```bash
factory
```

This command starts OpenCode or Pi with `factory-orchestrator`, the default agent of the repository. Use `factory --runtime opencode` or `factory --runtime pi` to select a runtime. The current branch is the base of each new request.

Write all your requests to `factory-orchestrator` in plain language. It coordinates the other agents and asks you for decisions. You do not need slash commands. For example:

- `Add an export of the order list to CSV.`
- `The login page does not show an error after a wrong password. Please fix it.`
- `Continue on factory/login-timeout and add a warning one minute before the session ends.`

For a follow-up, `factory-orchestrator` uses `factory-continue` to start a new request on the same branch if that branch is complete, pushed, and not merged. See [docs/branch-continue.md](docs/branch-continue.md).

### Flow of one request

```mermaid
flowchart TD
    A["You write a request to factory-orchestrator"] --> B["Intake and your confirmation"]
    B --> C["factory-planner writes the spec and tasks"]
    C --> D["You approve each task and protected change"]
    D --> E["factory-run creates one worktree with wt"]
    E --> F["factory-builder builds the task and runs factory-gate fast"]
    F --> G["factory-verifier runs factory-gate full"]
    G -->|"CHANGES"| F
    G -->|"APPROVE, more tasks"| F
    G -->|"APPROVE, last task"| H["factory-sync and final review"]
    H --> I["factory-orchestrator shows the end report"]
    I -->|"You accept"| J["factory-ship opens a merge request or pull request"]
```

1. **Intake and clarification.** `factory-orchestrator` and `factory-planner` check if the request is a small change (`factory-rules --lane`). For a full request, `factory-orchestrator` names the request with you and asks questions about your requirements. It then shows a summary of the request. Reply `yes` to continue.
2. **Plan and split.** `factory-planner` writes a spec with acceptance criteria and splits it into ordered tasks. `factory-rules --plan-check` checks the plan for duplicate work and task size.
3. **Approve tasks.** `factory-orchestrator` shows you each task with `factory-approve --show`. Approve each task in the permission prompt of your runtime. Approve business-rule and CI changes at this point too.
4. **Create the worktree.** `factory-run --start <request>` uses Worktrunk (`wt`) to create one branch, `factory/<request>`, and one worktree. `factory-run --apply-docs` commits the agreed glossary and decision records to it.
5. **Build.** `factory-orchestrator` writes a handoff with `factory-run --handoff` and starts `factory-builder` for the next task. The builder implements the task, runs `factory-gate fast`, the task tests, and `factory-checks`, and commits the change. For an escalation or a merge conflict, `factory-builder-strong` does the work after you confirm its permission prompt.
6. **Verify the task.** `factory-verifier` writes acceptance tests and runs `factory-checks` and `factory-gate full`. It also starts `factory-reviewer` to read the task diff. The verdict is `APPROVE`, `CHANGES`, or `BLOCKED`. On `CHANGES`, the builder reworks the task, or `factory-planner` splits it. After two `CHANGES` verdicts, `factory-orchestrator` asks you what to do.
7. **Next task.** After `APPROVE`, `factory-orchestrator` repeats steps 5 and 6 for the next task. All tasks use the same branch and run one after another.
8. **Sync and review the request.** `factory-orchestrator` runs `factory-sync <request>` to merge the latest target branch into the request branch. If the sync changes the branch, `factory-verifier` verifies it again. If `.factory/load.txt` exists, `factory-verifier` also runs the load tests. Then `factory-orchestrator` runs `factory-review <request>`. The read-only agents `factory-review-rules`, `factory-review-bugs`, and `factory-review-history` review the full request diff. `factory-review-score` scores the findings.
9. **Fix review findings.** If the first review keeps any findings, `factory-planner` writes one fix task. `factory-builder` builds it, and `factory-verifier` verifies it. A second review then checks the result. You can stop this fix in chat.
10. **End report.** `factory-orchestrator` shows you the tasks, verdicts, changed files, target branch, review results, and points that need your attention. It also writes the body of the merge request.
11. **Ship.** Tell `factory-orchestrator` in chat that you accept the branch. It runs `factory-ship <request>`, and you confirm the permission prompt to approve the push. `factory-ship` pushes only `factory/<request>` and opens a merge request on GitLab or a pull request on GitHub. You merge it on the remote.

A small change uses one task and no spec. `factory-orchestrator` asks at most three questions, and you still approve the task. The final review of a small change runs only if the change is high-risk.

### User-confirmed protected change flows (BRC and CIC)

The planner drafts each business-rule change (`BRC-n`) or CI pipeline change (`CIC-n`). `factory-orchestrator` shows you the draft and runs `factory-approve --brc BRC-n --code <code>` or `factory-approve --cic CIC-n --code <code>`. Confirm the permission prompt in OpenCode or Pi to approve. The approval applies only to the draft that you saw.

You can also run the approval in your own terminal at the base worktree and type `yes`:

- Business rule change: `factory-approve --brc BRC-n`
- CI pipeline change: `factory-approve --cic CIC-n`

After the worktree exists, `factory-orchestrator` runs `factory-run --apply-brc <request> BRC-n` or `factory-run --apply-cic <request> CIC-n`. These commands commit the approved changes to the request branch. See [docs/ci-confirm.md](docs/ci-confirm.md).

Two approvals need your own terminal:

- Optional hygiene hook: approve `.factory/hygiene.py` with `factory-gate --approve-hygiene`.
- Dropped review findings: if the end report lists `HIGH DROPPED` findings, read them and run `factory-review <request> --seen <round>`. `factory-ship` waits for this step.

### Advanced: manual control

You can use optional slash commands for manual control. The commands are in `opencode/commands/`.

- `/factory-status`: show the active agent and the state of the requests.
- `/factory-spec`: ask `factory-planner` for a spec and tasks.
- `/factory-build`, `/factory-verify`, `/factory-review`: start a build, a verification, or a review manually.
- `/factory-build-standalone`, `/factory-build-strong-standalone`, `/factory-verify-standalone`: build or verify outside the full pipeline. See [docs/standalone-agents.md](docs/standalone-agents.md).

### Architecture

| Agent | Role | Boundary |
| --- | --- | --- |
| `factory-orchestrator` | Clarifies the request and dispatches stages | Coordinates. Ships only after user approval. |
| `factory-planner` | Writes the spec and tasks | Does not implement code. |
| `factory-builder` | Implements one task in a worktree | Runs `factory-gate fast`. |
| `factory-builder-strong` | Handles escalation and merge resolution | Same write boundary as the builder. |
| `factory-verifier` | Runs acceptance checks | Only this role runs `factory-gate full`. |
| `factory-reviewer` and `review-rules`, `review-bugs`, `review-history`, `review-score` | Review the request diff | Read-only. |
| `factory-retro` | Counts repeated failure patterns | Reads local factory records. |

## 4. Project Features

- 10 specialized OpenCode agents that `factory-orchestrator` coordinates from your plain-language requests, plus optional standalone build and verify commands.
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
