# Git stash on factory branches (version 4.6)

The user asked: "Agents should be allowed to run 'git stash *' commands on factory branches".

## What the factory does

- The literal command `git stash` stays denied for every agent. The hard policy
  `shell:git stash*` does not change. A policy deny wins over every permission.
- The builders (`factory-builder`, `factory-builder-strong`) can run `factory-stash`.
  This helper runs `git stash` only in a request worktree on a branch `factory/<request>`.
- `factory-orchestrator` works in the home checkout on the main branch. It cannot run
  `factory-stash`. The planner, the verifier and the review agents cannot run it.
- The built-in `plan` and `build` agents have no change in their permissions. They can
  start `factory-stash`, as they can start most commands. The helper then applies the
  same checks.

## Commands

Run these in the request worktree:

| Command | Result |
|---|---|
| `factory-stash` or `factory-stash push [-u] [-m MSG] [-- PATH...]` | Saves the changes that are not committed, with the mark `factory-stash <REQ>:` in the message. |
| `factory-stash save [-u] [MSG]` | Same as push. |
| `factory-stash list` | Lists only the stashes of this request. |
| `factory-stash show [STASH]` | Shows one stash of this request. |
| `factory-stash apply [--index] [STASH]` | Applies one stash of this request and keeps it. |
| `factory-stash pop [--index] [STASH]` | Applies one stash of this request and removes it. |
| `factory-stash drop [STASH]` | Removes one stash of this request. |

`STASH` is `stash@{N}` or `N`, as `git stash list` shows it. With no `STASH`, the
helper uses the newest stash of this request, not `stash@{0}`.

The helper refuses `clear`, `branch`, `create`, `store`, `--patch`, `--all`,
`--pathspec-from-file`, and the git options `-C`, `-c`, `--git-dir` and `--work-tree`.

## Checks in the helper

The helper stops and changes nothing when:

- the folder is the main worktree (its git dir is the common git dir), or it is `factory.main`;
- the branch is not `factory/<request>`, or HEAD is detached;
- `.factory/REQUEST` exists and names a different request;
- `.factory/REQUEST`, its folder, or `factory-homes` in the git folder is a symlink;
- the selected stash is not a stash of this request.

A stash is a stash of this request when its text is `On factory/<REQ>: factory-stash <REQ>: ...`,
or when `factory-run` made it for this request (`On factory/<REQ>: factory: <task> <run> run of <REQ> stopped ...`).

`apply` and `pop` stop when the stash holds a protected GitLab CI file (from
`factory-protected`) or a file under `business-rules/`.

## Shared refs/stash

All worktrees of a repository share `refs/stash`. So:

- `git stash clear` deletes the stashes of the user and of all requests. The helper refuses `clear`.
- `drop` and `pop` change the numbers of the other stashes. The helper checks the owner of
  the selected stash and checks again, just before it runs, that the stash at that number is
  the same commit.
- The helper holds a lock (`<git-common-dir>/factory-stash.lock`) while it works. A command
  `git stash` that the user runs in a terminal does not take this lock. If the user changes
  the stash list between the last check and the drop, the helper can drop a different stash.
  This race is small, but it is not zero.

## What is deterministic and what is not

Deterministic:

- Permissions: only the builders get `allow` for `factory-stash`. The allows have no
  leading wildcard. Denies after the allows stop redirects, chains, pipes, substitution,
  comments, backslashes, newlines, tabs, CR, `-C`, `-c`, `--git-dir` and `--work-tree`.
- The helper checks the worktree, the branch and the owner of each stash.
- The literal `git stash` stays denied by the policy for every agent.

Limits:

- The user can approve `/usr/bin/git stash ...` for a builder, because the base gives
  `ask` for that spelling (the deny matches only text that starts with `git stash`).
  This is the same as the base. A literal `git stash` in the user's own terminal is not
  limited by the factory.
- A program or script that runs `git stash` inside is not checked by the permissions.
- `plan` and `build` can start `factory-stash`. The helper checks still apply.
- When the kit is outside the home folder, the path forms `~/factory-kit/bin/factory-stash`
  and `$HOME/factory-kit/bin/factory-stash` are deny for the builders. Use `factory-stash`
  or the absolute kit path.
