# Copy Gitignored Vendored Dependencies into New Worktrees

## What it does

When a project keeps its dependencies in a gitignored directory, such as `node_modules`, a new worktree starts without that directory. `factory-init` configures Worktrunk so that each new worktree gets a copy of those directories.

`factory-init` does this in the `main` or `master` worktree, on the first run and on each later run. The detection and the file merge are in the deterministic Python script `bin/factory_wt.py`. No agent and no model tokens are used.

## Detection

`bin/factory_wt.py` scans the repository root and its subfolders, up to 6 levels deep. It does not enter dependency folders, build output folders, or `.git`.

| Directory | Project marker in the same folder |
| --- | --- |
| `node_modules` | `package.json`, `pnpm-lock.yaml`, `package-lock.json`, `yarn.lock`, `bun.lock`, `bun.lockb` |
| `.venv`, `venv` | `pyproject.toml`, `requirements*.txt`, `setup.py`, `setup.cfg`, `Pipfile`, `uv.lock`, `poetry.lock` |
| `vendor` | `go.mod`, `composer.json`, `Gemfile`, `Cargo.toml` |
| `.bundle` | `Gemfile` |
| `deps` | `mix.exs` |
| `.pnpm-store` | `pnpm-lock.yaml` |
| `.yarn/cache` | `yarn.lock` |

A directory is selected only when all of these are true:

- Git ignores it (`git check-ignore`). A directory that is declared in `.gitignore` but not created yet also counts, when its project marker exists.
- Git tracks no file in it (`git ls-files`). A committed Go `vendor/` is never selected.
- When the directory does not exist yet, its project marker exists.

Build output (`dist`, `build`, `target`, `.next`, `coverage`) and secrets (`.env`, keys, certificates) are never selected.

When no directory is selected, `factory-init` writes nothing.

## Worktrunk configuration

Worktrunk reads the project config from `.config/wt.toml`. `factory-init` adds a `pre-start` hook there:

```toml
# factory-init: copy gitignored vendored dependencies into each new worktree.
[pre-start]
copy-vendored = "wt step copy-ignored --require-include"
```

`pre-start` runs once when Worktrunk creates a new worktree, and it blocks until it is done. So the copy is complete before `wt switch --create` returns. `wt step copy-ignored` copies from the primary worktree into the new worktree. It uses copy-on-write reflinks where the file system supports them.

By default, `wt step copy-ignored` copies all gitignored files. `--require-include` and `.worktreeinclude` limit the copy to the selected directories. `factory-init` writes `.worktreeinclude` with one anchored pattern for each selected directory, for example:

```
# factory-init: gitignored vendored dependency directories for wt step copy-ignored.
/node_modules/
/packages/web/node_modules/
/services/api/.venv/
```

If `.worktreeinclude` is removed later, `--require-include` copies nothing. It never falls back to copying all gitignored files, so `.env` and build output are not copied by this hook.

## Merge rules

- Existing keys, comments, and hooks in `.config/wt.toml` stay.
- `pre-start = "cmd"` (string form) becomes a `[pre-start]` table with `existing = "cmd"` and the new `copy-vendored` key. The command `cmd` still runs.
- A `[pre-start]` table gets the new key. A `[[pre-start]]` pipeline gets one more step before its first step, because a failing step stops the rest of a pipeline.
- When a `pre-start` or `post-start` hook already runs `wt step copy-ignored`, the hook is not changed. When that project also has no `.worktreeinclude`, none is created, because the user hook copies all gitignored files.
- Existing lines in `.worktreeinclude` stay. Only missing patterns are added. A user line that already covers a directory, such as `node_modules/`, is kept as is. A negation such as `!/node_modules/` is respected.
- When the project config has `[step.copy-ignored] include` (newer Worktrunk reads it in place of `.worktreeinclude`), the missing patterns are added to that list too. `include = []` stays unchanged.
- A file that is not valid TOML, or that is not a regular file, is not changed. The script prints the reason.
- A second run changes nothing.

`factory-init --check` shows what a run would change and writes nothing.

## Approval of the project hook

Worktrunk asks for approval of a new project hook on the first run. In a non-interactive run, `wt switch --create` stops with "Cannot prompt for approval in non-interactive environment" until the hook is approved. Approve it once in the project:

```sh
wt config approvals add
```

`factory-run` creates request worktrees with `wt switch --create` and does not pass `--yes`. `factory-reverse` uses `--no-hooks`, so it does not run this hook.

## Commit

`.config/wt.toml` and `.worktreeinclude` are project files. Review them and commit them to share the setup with each clone. `factory-init` tells you when Git tracks them.

## Notes

- Worktrunk documents that Python virtual environments contain absolute paths. A copied `.venv` can point to the old path. If a tool in the copied `.venv` fails, run the install command of the project in the new worktree.
- No agent runs `wt step copy-ignored`. Worktrunk runs the hook. The agent permission rules that deny `wt step` stay as they are.
