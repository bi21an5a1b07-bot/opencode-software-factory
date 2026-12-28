# Per-language LLM context filtering

Software Factory 4.6 limits the coding standards and skill catalog loaded into the LLM context
for each repository.

## How it works

1. General coding standards live in `standards/coding-standards.md`. Per-stack standards live in
   `standards/langs/<stack>.md` (`python`, `java`, `js-ts`, `rust`, `go`, `web-ui`, `helm`,
   `docker`, `k8s`).
2. Multi-language skills (`rule-properties`, `validation-properties`, `concurrency-load`) keep a
   language-neutral core skill plus per-language skills (`*-python`, `*-java`, `*-js-ts`,
   `*-rust`, `*-go`). `ui-properties` is gated on the `web-ui` stack. Nine per-stack `best-practices-<stack>` skills (one for each canonical stack) are also gated per stack.
3. `factory-init` runs `bin/factory-langs write <worktree>`, which writes per-repo OpenCode
   configuration to `.opencode/opencode.json` (git-excluded via `.git/info/exclude` alongside
   `.opencode/opencode.jsonc`).
4. `.opencode/opencode.json` loads only `standards/coding-standards.md` plus the active stack
   files into `instructions`, and denies every unused stack-filtered skill in `permission.skill`.

## Commands and overrides

- `factory-langs detect [DIR]`: print stacks detected from repository files.
- `factory-langs show [DIR]`: print active stacks (including any `.factory/languages` override).
- `factory-langs set <LIST|auto|none> [DIR]`: write `.factory/languages` and refresh
  `.opencode/opencode.json`. Supports comma-separated stack names, `+stack` / `-stack` modifiers,
  `none` (general only), and `auto` (clear override).
- `factory-init --langs <LIST> [DIR]`: set explicit stacks during initialization (useful before
  code exists in a new repository).

## Upgrades and user customizations

Re-running `factory-init` or `factory-langs write` refreshes only the managed standard paths and
managed stack-filtered skill denials in `.opencode/opencode.json`. Any user keys, user
instructions, or user skill rules in `.opencode/opencode.json` stay intact.
