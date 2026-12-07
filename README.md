# OpenCode Software Factory

A setup kit for a "software factory" on top of [OpenCode](https://opencode.ai). The
factory is a set of OpenCode agents, commands, skills, and scripts. It splits one
change request into small tasks. A planner, a builder, a verifier, and reviewers each do
one part. A gate checks each task. A human approves each step that matters.

Version: 3.7 (Dec 6, 2026). This version is for a fresh install only.

## What is in this repository

| Path | Content |
|---|---|
| `factory-setup.md` | The setup file. It is one file, and it has the full procedure and all kit files. Give it to the OpenCode `build` agent. |
| `install.md` | A short install walkthrough: prerequisites, steps, model table, update, uninstall. |
| `template.md`, `parts/`, `src/`, `gen.py`, `build.py`, `models36/` | The source. `build.py` makes `factory-setup.md` and the kit from these files. |
| `tests/` | The tests (Python and bash). |
| `docs/` | The research record for the model choice (an example, from Dec 2026). |
| `LICENSE`, `THIRD_PARTY_NOTICES.md` | The MIT license, and the credits and license texts of other authors. |

## Requirements

- OpenCode 2.3.2 or later.
- Python 3.9 or later (standard library only).
- git, jq, bash (the scripts are written for macOS bash 3.2 and BSD tools).
- Worktrunk (`wt`) 0.83.0 or later. The factory makes every worktree with it.
- Ghostty 1.4.0 or later (for the terminal file).
- `glab` for a GitLab remote, or `gh` for a GitHub remote. You log in yourself. The
  factory stores no token.
- A list of the models that your OpenCode can reach (see the allow-list step).

## Quick start (fresh install)

1. Download `factory-setup.md` from this repository.
2. Start OpenCode in a neutral folder (not in a work project). Use the `build` agent.
3. Tell the agent: "Do Part 0 of `<path to factory-setup.md>`".
4. The agent asks you three questions: the path of the file, your model list, and your
   project folders ("None" is a valid answer).
5. The agent runs `factory_setup.py` as a dry run. It changes nothing. Read the output.
   Lines start with `INFO`, `PLAN`, `HAND`, `WARN`, `SKIP`, or `FAIL`.
6. If the dry run is correct, say yes. The script then backs up each file that it
   changes, writes the kit to `~/factory-kit`, links it into OpenCode, turns the factory
   on in each project folder, and runs the checks.
7. Do the steps of the `HAND` lines: put the kit `bin` folder on your PATH, add the
   Worktrunk hook and the Ghostty file, quit all OpenCode windows, and run
   `opencode service restart`. The script does not edit these files.
8. In a project worktree, start OpenCode. The default agent is `factory-orchestrator`.
   Run `/factory-status` to check.

The script never commits, resets, pushes, fetches, or deletes. In a project it adds only
files that git ignores (`.git/info/exclude`), plus local git settings.

`install.md` has more detail. When `install.md` and `factory-setup.md` differ,
`factory-setup.md` is right.

## The model allow-list step

The kit does not name a gateway or a provider. Its files have the placeholder
`PROVIDER/<model name>`. You give the models that you accept, and the script fills in
the placeholders.

1. Run `opencode models`.
2. Write the IDs that you accept into a text file. Use one full `provider/model` ID on
   each line, exactly as `opencode models` prints it. Do not leave a blank line between
   two IDs.
3. Dry run: `python3 ~/factory-kit/bin/factory_models.py allow --file <your file>`.
   It prints one line for each agent with its main model and its fallback model.
4. When the table is correct: run the same command with `--apply`. The result is saved
   in the kit. Nothing goes in your global OpenCode config.

The script picks models only from your list. It uses the family rules (the verifier
and reviewers should come from another model family than the builders). If a preferred
model is missing, it takes the closest known model by tier. It never picks a deprecated
model or a model that it does not know. If nothing fits, it prints an `ASK` line and the
`--set factory-<agent>=<ID>` command to use. Run the step again when your list changes.

The model names and prices in `docs/` and in the cost table of `install.md` are
examples from one gateway list in Dec 2026. Check your own list and prices.

## Build and test

Run these commands from the repository root.

```sh
python3 build.py              # writes factory-setup.md and the kit in .kitout/
python3 tests/models37.py
python3 tests/review35.py
python3 tests/pstack35.py
python3 tests/install35.py
bash tests/review35.sh
bash tests/pstack35.sh
bash tests/install37.sh
bash tests/setup33.sh && bash tests/ship34.sh
```

- Set `KIT_OUT` to use another output folder than `.kitout/`.
- The bash tests need Worktrunk. If `wt` is not on your PATH, set `WORKTRUNK_DIR` to the
  folder that holds the `wt` binary.
- `PSTACK_DIR` (optional) is a local copy of the pstack sources. `pstack35.py` then
  also checks that no text is copied from them.
- The tests use scratch folders in `/tmp` and stub programs for `opencode`, `glab`,
  `gh`, and `ssh`.
- `factory-setup.md` is generated. Change the source files, run `build.py`, and commit
  both.

## What is not verified

- macOS: the scripts are tested on Linux only. The macOS bash 3.2 and BSD tools, and
  the macOS system `python3`, are not tested. The Python scripts are parsed with the
  Python 3.9 grammar.
- A live OpenCode run: the tests use a stub `opencode models` and a stub `wt`. A full
  run of the agents in OpenCode is not tested.
- A real model gateway: no real gateway was used. The prices, token counts, and cost
  numbers are estimates and not from a real bill.
- The vendor facts about model deprecation in `docs/` come from the research record and
  can be out of date.

## License

MIT License. See `LICENSE`. Other authors' work and credits: `THIRD_PARTY_NOTICES.md`.
The Matt Pocock skill files keep their own MIT notice.
