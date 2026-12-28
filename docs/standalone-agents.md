# Standalone Build and Verify Agents

You can run `factory-builder`, `factory-builder-strong`, and `factory-verifier` outside the full `/factory` pipeline. Standalone mode does not create or require tasks, specs, claims, tickets, git notes, request branches, worktrees, or handoffs to any other factory process (orchestrator, planner, reviewer, or ship).

## When to use standalone mode

Use standalone mode when you work directly with OpenCode `plan` or `build` and want factory build quality or independent factory verification without starting a full `/factory` request.

Use the normal `/factory` pipeline when you want multi-task planning, Worktrunk request branches, user-approved tasks, git note verdicts, and `factory-ship`.

## Exact commands and prompts

### Flow 1: OpenCode plan -> factory-builder -> factory-verifier

1. Use OpenCode's `plan` agent to design the change.
2. Invoke the factory builder without creating a task:
   - Slash command: `/factory-build-standalone Implement the plan above.`
   - Strong builder option: `/factory-build-strong-standalone Implement the plan above.`
   - Direct agent or mention: switch to `factory-builder` (or mention `@factory-builder`) and start your message with `STANDALONE MODE: Implement the plan above.`
3. Verify the completed work:
   - Slash command: `/factory-verify-standalone Verify the changes against the plan above.`
   - Direct agent or mention: switch to `factory-verifier` (or mention `@factory-verifier`) and start your message with `STANDALONE MODE: Verify the changes against the plan above.`

### Flow 2: OpenCode build -> factory-verifier

1. Complete your edits with OpenCode's `build` agent (committed or uncommitted in the working tree).
2. Pass the result to the factory verifier without creating a task or handing off to other factory processes:
   - Slash command: `/factory-verify-standalone Verify the build changes against these requirements: <requirements>`
   - From `build` as a subagent: tell `build` to invoke `@factory-verifier` in `STANDALONE MODE` to verify the changes and return the verdict and findings.
   - Optional explicit base ref: tell the verifier to run `factory-standalone check --role verifier --base <ref>`.

## Gate modes and scope computation

- `factory-builder` and `factory-builder-strong` run `factory-gate fast` and `factory-checks`. They remain denied `factory-gate full`.
- `factory-verifier` runs `factory-integrity`, `factory-checks`, and `factory-gate full` (fail-fast). Because a standalone verification evaluates the entire change at once, running `factory-gate full` keeps the full test suite and property checks active.
- Without `.factory/TASK_START`, `bin/factory-standalone check` computes the base deterministically from:
  1. `--base REF` if given,
  2. the upstream tracking branch (`@{u}`),
  3. `factory.defaultBranch` or `.factory/BASE`,
  4. `origin/main`, `origin/master`, `main`, or `master`,
  5. `HEAD` as a fallback.
- Scope covers both commits in `Base..HEAD` and uncommitted working tree changes (staged, unstaged, and untracked files outside `.factory/`).
- `factory-reverse` requires a request worktree and `.factory/TASK_START`, so standalone verify skips it and lists it under `Not verified`.
- If the repo has no `.factory/BASE` and no `factory.defaultBranch` (no `factory-init`), the check prints `BaseConfigured: no` and the commands `factory-standalone exec factory-integrity`, `factory-standalone exec factory-checks`, and `factory-standalone exec factory-gate fast|full`. `exec` accepts only these exact argument lists: `factory-integrity`; `factory-checks`, with `--list`, `--json`, or both; `factory-gate fast`; `factory-gate full`; `factory-gate --report ac`. It refuses a path as the tool name, a leading `--`, and any other argument. `exec` runs that one tool with the computed base as `factory.defaultBranch` for that child process only. It writes no file and no git config. It refuses any other tool and refuses when pipeline state is active.
- Locks and claims are read in this worktree and in the factory homes of this repo: `.factory/MAIN`, `.factory/HOME`, the main worktree of the common Git folder, each home in `<git common dir>/factory-homes/`, and, for a bare layout, each linked worktree listed in `<git common dir>/worktrees/*/gitdir`. The script reads these files and does not run `git worktree`.
- The check also refuses: detached HEAD at the tip of a `factory/*` branch, a `GIT_DIR`, `GIT_WORK_TREE`, `GIT_COMMON_DIR`, `GIT_INDEX_FILE`, or `GIT_OBJECT_DIRECTORY` override that points to another repo, a dangling `.factory/ACTIVE` symlink, a lock or claim that is a directory, any truthy `FACTORY_PIPELINE` value, and task files (other than the seeded `TEMPLATE.md` and `T-contracts-1.md`) or approved task files in this worktree or a home.

## Least privilege and pipeline protection

- In standalone mode the builder and the verifier start no subagent. The standalone verifier reviews the diff against standards and requirements itself. This overrides the general reviewer steps (step 4) of the verifier prompt, which stay for the normal pipeline only. This rule is prompt-level: the verifier keeps its permission to start `factory-reviewer`, because the normal pipeline uses it.
- `factory-verifier` stays read-only for product code. In standalone mode it edits nothing, commits nothing, writes no git notes, and writes no `.factory/handoff/` files.
- Only narrow read-only shell commands are added for `factory-builder`, `factory-builder-strong`, and `factory-verifier`:
  - `factory-standalone check` with only these argument forms: none, `--json`, `--role builder`, `--role verifier`, `--role builder --json`, `--role verifier --json`, and each of `check`, `check --role builder`, and `check --role verifier` followed by `--base REF`
  - `factory-standalone report-template`, with or without `--role builder` or `--role verifier`
  - `factory-standalone exec factory-integrity`, `factory-standalone exec factory-checks`, `factory-standalone exec factory-checks --list`, `factory-standalone exec factory-checks --json`
  - builder and builder-strong: `factory-standalone exec factory-gate fast` only
  - verifier: `factory-standalone exec factory-gate fast`, `factory-standalone exec factory-gate full`, `factory-standalone exec factory-gate --report ac`
  - the same commands with the installed kit path `~/factory-kit/bin/` in front (the installer replaces it with the real kit path)

These allow rules are before the shell deny rules, so a later deny still wins (last match wins). Deny rules at the end refuse any command that names `factory-standalone` and contains a redirect (`>`, `<`), `;`, `&`, `|`, a backtick, `$(`, `#`, or a newline. The builder stays denied `factory-gate full`, also through `factory-standalone exec factory-gate full`. The builder and builder-strong have no allow rule for any other gate mode through `exec`, so a quoted, escaped, glob, or variable mode such as `fu""ll` or `$MODE` is not allowed. Deny rules at the end also refuse a command that names `factory-standalone` and contains `$`, a double quote, a single quote, a backslash, `{`, or `[`. Other argument orders, for example `--json` before `--role` or `--json` with `--base`, are ask, not allow. A literal glob character in a `--base` value cannot be refused by a glob rule; `check` only reads the value as a git ref and refuses a value that starts with `-` or contains `..`.
- `factory-orchestrator` is explicitly denied `*factory-standalone*`.
- `bin/factory-standalone check` deterministically refuses (exit 2) when active pipeline state exists in the current branch or worktree (`factory/*` branch, `.factory/REQUEST`, `.factory/ACTIVE`, `.factory/TASK`, `.factory/TASK_START`, `.factory/HOME`, active lock or claim for this worktree, or `FACTORY_PIPELINE=1`).
- Prompt-level boundaries (not enforced by OS sandboxing): the agent must respect the `STANDALONE MODE` trigger only when explicitly requested by the user and must avoid creating ad-hoc files or handing off to other agents.
