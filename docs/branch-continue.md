# New request on an existing factory branch

Version 4.6 adds `factory-continue`. It lets you start a new feature or bug-fix request on an
existing factory branch (`factory/<request>`) after all tasks of the prior request are complete and
the branch is pushed (for example after you tested the merge request on a dev cluster). You do not
need to merge the branch into `main` or `master` first. This is allowed, and it is not scope creep.

## Commands

Run them in the home (the folder where you started OpenCode).

```sh
factory-continue --status [REQ|factory/REQ]   # read-only: the state of each factory branch
factory-continue --check REQ [--label NAME]   # read-only: the plan of the new cycle, or the refusal
factory-continue REQ [--label NAME]           # start the new request cycle on factory/REQ
factory-continue --base                       # read-only: the base commit of the current request
```

## States

| State | Meaning | Next step |
|---|---|---|
| `READY` | The prior cycle is complete and pushed, and the branch is not merged. | `factory-continue REQ` |
| `ACTIVE` | The current cycle is in progress (open tasks, or no approved task yet). | Continue that cycle. |
| `NOT_PUSHED` | All tasks are done, but HEAD is not on the remote branch. | Ship or push the branch first. |
| `BEHIND_REMOTE` | All tasks are done, but the local branch is behind the remote branch. | Fetch and fast-forward the local branch to the remote branch first. |
| `MERGED` | The branch is merged into the main branch (a merge commit, a squash merge, or a rebase merge). | Start a new branch with `factory-run --start`. |
| `BUSY` | A subagent lock, uncommitted changes, or a merge in progress. | Finish, commit or resolve first. |
| `NO_REQUEST` | The branch has no request file or no worktree. | Use another branch. |

`factory-continue main` and `factory-continue master` are refused: a new request on the main branch
starts a new branch.

## What `factory-continue REQ` does

1. It copies the state of the prior cycle to `.factory/history/REQ/cycle-<n>/`: the request file, the
   approved tasks, specs, task drafts, runs log, understanding, handoffs, review files, and the gate
   and checks results. It moves the live copies of the prior tasks and specs of REQ out of the live
   folders. No git commit is changed, and the branch is not wiped.
2. It writes `request_base=<HEAD>` and `cycle=<n+1>` in `.factory/requests/REQ`. The per-cycle keys of
   the prior cycle (review rounds, run counters, ship record) stay only in the archive.
3. It removes the gate and checks results in the worktree, so `factory-gate full` runs again for the
   new request. `factory-sync REQ --check` prints `NOT DONE` while HEAD is still the request base.
4. It writes one row in the decision log (`factory-log`).

The branch keeps its name `factory/REQ`, so the request name stays REQ. The new cycle uses the spec
ID `SPEC-REQ`. The task IDs `T-REQ-<n>` continue after the prior cycles: the status prints the next
task number.

## Scope

When the request file has `request_base=`, the scope checks compare with that commit:

- `factory-integrity` (with no BASE argument)
- `factory-review` (the review diff)
- `factory-gate` (the changed files of the business rule tests, and the mutation diff)
- `factory-checks` (the checks that use the base commit)
- `factory-run` (the done tasks, the done list, and the measure base)

So the commits of the prior request are not flagged as out of scope or as scope creep. The full
branch diff against the merge request target stays available for the merge request: `factory-ship`
and `factory-sync` still use the upstream of the base branch.

## Parallel requests

`factory-continue` creates no branch and no worktree. It uses `wt list` to find the worktree of the
branch, and it respects the claims of parallel requests (`factory-parallel check`). Other requests on
their own branches do not change. It never uses `git worktree`.
