# Guided property-testing setup (version 4.6)

## factory-init --properties

Run this command in a project repository or worktree:

```sh
factory-init --properties
```

The command detects the languages of the project from their build files:

| Build file | Language | Property library |
| --- | --- | --- |
| pyproject.toml, setup.py, setup.cfg, pytest.ini | Python | hypothesis |
| package.json | JavaScript or TypeScript | fast-check |
| package.json with a web UI framework (React, Next, Vite, Vue, Nuxt, Svelte, Angular, Remix, Astro, Solid and others) | web UI | bombadil |
| pom.xml, build.gradle, build.gradle.kts | Java or Kotlin | jetCheck |
| Cargo.toml | Rust | proptest |
| go.mod | Go | rapid (pgregory.net/rapid) |

For Go, only a `require` line or a line in a `require ( ... )` block counts. Lines in
`exclude`, `replace` or `retract` blocks, `// indirect` lines and comments do not count.

The command prints the state of each library: OK when it is installed, MISSING when it is not.

On a terminal, the command steps through each missing library:

1. It prints the install command. It never installs a tool.
2. It waits. Install the library in another terminal, then press Enter to check again, or type `s` to skip.
3. It checks again and prints PASS or "still MISSING".

When the project has a JS/TS web UI and `.factory/bombadil.txt` does not exist, the command offers
to configure Bombadil. It asks for the local app URL, the browser mode (`own` for headless Chrome,
or `session` for an authenticated tab) and an optional spec path. It shows a preview of
`.factory/bombadil.txt` and writes the file only after you answer `y` to "Write ... ? [y/N]".
The default is N. After it writes the file, it runs `factory-rules --ui --preflight` and prints
the result. The setup does not fail when Bombadil or Chrome is not installed yet.

When `.factory/property-seed` does not exist, the command offers to create it with the default
seed 4141. It writes the file only after you answer `y`.

When the input or the output is not a terminal, or you give `--non-interactive`, the command
prints the status and the install commands and exits 0. It does not wait and writes no file.

An interactive `factory-init` with no parameters offers this setup when a property tool is
missing or not set up. The default answer is N. A non-interactive `factory-init` does not offer it.

The command never adds a property library or bombadil to `.factory/required-tools.txt`.

## Property status at task creation

`factory-rules --plan-check` and `factory-rules --properties --libs` print one status line for
each detected language and for the web UI:

- `WARN: property status MISSING <tool>`: the tool is not installed. The line gives the install
  command and `factory-init --properties`. The planner and the orchestrator show this line to the
  user before the user approves the tasks. When the user installs the tool before approval, the
  agents check again with `factory-rules --plan-check` and update the pending tasks to include
  the property tests or Bombadil UI specs that use the tool.
- `property status NEEDS_SETUP <tool>`: the tool is installed, but property testing is not set up
  for the project. For a language, no registered or tagged property test exists. For a web UI,
  `.factory/bombadil.txt` or a `bombadil/*.ts` spec does not exist. The planner adds a planning
  task to work with the user to set up property testing, before task approval. The user can
  approve, adjust or drop that task.
  For each NEEDS_SETUP item, the script also prints a "property setup task draft for <tool>" block.
  The planner copies this block into the setup task. The script writes the draft; it writes no file.
- `property status READY <tool>`: the tool is installed and property testing is set up. No
  warning and no setup task.

The status lines never change the exit code of `factory-rules --plan-check`.

## factory-gate

A missing property library or a missing Bombadil gives a WARN in `factory-gate`. It does not fail
the gate, also when `.factory/required-tools.txt` names the library or bombadil.
