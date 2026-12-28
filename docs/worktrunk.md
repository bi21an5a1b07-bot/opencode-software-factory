# Worktrunk and Project Initialization

## Zero-parameter factory-init

Run `factory-init` with no parameters inside the `main` or `master` worktree of a project repository:

```sh
cd /path/to/project/main
factory-init
```

`factory-init` supports both layouts:

- A bare Git repository (`project.git`) with linked worktrees where `main/` or `master/` is a linked worktree.
- A standard non-bare clone with `main` or `master` checked out.
- Any subdirectory inside a `main` or `master` worktree.

`factory-init` refuses with an actionable error when run in a non-Git folder, a bare repository folder itself, a detached HEAD, a feature worktree, a non-default branch, or the factory repository itself.

## Worktrunk pre-start hook

Add this hook to `~/.config/worktrunk/config.toml` (merge it with your existing file):

```toml
pre-start = "factory-init --hook {{ worktree_path }}"
```

When Worktrunk creates a new feature worktree, `factory-init --hook` links `.opencode/opencode.jsonc` and sets up `.factory/` automatically. It does nothing in repositories where the factory is not enabled.

## Worktree-specific Git config

If a repository enables `extensions.worktreeConfig=true`, none of the four factory keys (`factory.main`, `factory.defaultBranch`, `core.hooksPath`, `factory.prevHooksPath`) may have a worktree-specific override in `config.worktree`. Remove any override with `git config --worktree --unset <key>` before running `factory-init`.

## Gitignored vendored dependencies

In the `main` or `master` worktree, `factory-init` also configures the project file `.config/wt.toml` and `.worktreeinclude` when the project has gitignored vendored dependency directories, such as `node_modules`. Then Worktrunk copies those directories into each new worktree. See `docs/wt-copy-ignored.md`.
