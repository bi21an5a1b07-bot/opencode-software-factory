# Install the software factory on your Mac

Version: 3.7, Dec 6, 2026 (MST). This guide is for a fresh install. It has no upgrade of an older factory.

## Which file is the source of truth

This file is the install walkthrough for your Mac: prerequisites, the steps in order, how to set a model for each factory agent, how to update, how to uninstall, and what to do when a check fails.

The full procedure, the kit file contents, the permission rules, the Worktrunk hook, the Ghostty merge, and `factory-init` live in `factory-setup.md` (the same folder as this file). When the two files differ, `factory-setup.md` wins. This file links to its sections and does not repeat them.

The kit path on your Mac is `~/factory-kit`. That folder is never a work repo and never gets a GitLab or GitHub remote. You commit no factory file to a work repo (`factory-setup.md`, Quick start).

## 1. Prerequisites

Run these checks in zsh before you start. Expected versions and more notes: `factory-setup.md`, A1.

```zsh
opencode --version          # expect 2.3.2 or later. If it shows 1.x, stop (A1).
wt --version                # expect 0.83.0 or later. Then: wt --help | head
                            # The first lines must name Worktrunk. If `wt` is a different
                            # program, stop. The factory never uses the worktree subcommand of git.
command -v jq git           # both must exist. Several kit scripts need jq (factory-status,
                            # factory-run, factory-ship, factory-sync, factory-review, factory-init).
git --version
command -v glab && glab --version
glab auth status            # GitLab: log in once with `glab auth login` (your login, no token in the factory)
command -v gh && gh --version
gh auth status              # GitHub: log in once with `gh auth login`
ghostty --version           # expect 1.4.0 or later
```

If `ghostty` is not found, run `/Applications/Ghostty.app/Contents/MacOS/ghostty --version`, or look in the Ghostty menu, About Ghostty (`factory-setup.md`, A1).

You need `glab` for a GitLab remote and `gh` for a GitHub remote. `factory-ship` uses your own login and stores no token (`factory-setup.md`, C1 and D2).

### Bash on macOS

The kit scripts start with `#!/bin/bash` and are written for macOS bash 3.2 and BSD tools (each script says this in its header). They use no bash 4 feature (no `readarray`, `mapfile`, associative arrays, `${x,,}` or `;&`).

On macOS the system bash is `/bin/bash` and is version 3.2. Homebrew can also install bash 5 as `bash` on your PATH (`/opt/homebrew/bin/bash` or `/usr/local/bin/bash`). The shebang still runs `/bin/bash`, so the kit uses the system 3.2 bash, even when Homebrew bash is first on PATH. Your login shell can be zsh. That does not change which bash runs the scripts.

```zsh
/bin/bash --version         # the bash that the kit scripts run; expect 3.2 on macOS
command -v bash; bash --version
                            # may show Homebrew bash 5; the scripts do not use this binary
```

You do not need Homebrew bash for the factory.

## 2. Install steps (in this order)

Do the work in `factory-setup.md` for each step. The short list below is only the order and the check at the end.

1. **Get the setup file.** Use `factory-setup.md` version 3.7. It is one file. Start the `build` agent in a neutral folder, not in a work project (any such folder works; for example your home folder). Give this file to that agent and tell it to do Part 0. Part 0 asks you for three things: the path of the file, the list of models that OpenCode can reach for you, and the project folders to turn the factory on in. Then it runs one Python script, `factory_setup.py`: a dry run first, then your yes, then the install. It never commits, resets or pushes.
2. **Give the list of models.** Run `opencode models`. Give the build agent the IDs that you accept, one full ID on each line, as `opencode models` prints it (`provider/model`). The list must not have a blank line between two IDs. Section 3 explains what the script does with the list: it shows a table with a main model and a fallback model for each agent, and writes it only after your yes.
3. **Say yes to the table.** The dry run prints one line for each agent. Read it. If a line says `HAND model ...`, no known model of your list fits that agent: give the script an ID of your list for it (`--set factory-<agent>=<ID>`).
4. **The script installs the kit** (Part B and C1 steps 1 to 5 in `factory-setup.md`). It writes `~/factory-kit`, saves your list in the kit (not in your global OpenCode config), runs `factory-install` (links only), and runs `factory-init` in each project folder. It makes a backup of each existing file that it changes in `~/factory-backup-<time>/`. A project folder that is not a git folder is skipped and reported.
5. **Review the kit, set PATH** (C1). The script does not edit your shell files. Add `~/factory-kit/bin` and `~/bin` to PATH in `~/.zshrc` (not `~/.bashrc`). Start later OpenCode windows from a new shell, so agents can find `factory-status` by name. Then, in the kit folder (never in a work repo; the script refuses there):

   ```zsh
   cd ~/factory-kit
   git status && git diff
   # This is your kit repo. Commit it locally. Never add a GitLab or GitHub remote.
   factory-install --check     # lists clashes and missing links; changes nothing
   factory-install
   ```

   `factory-install` adds symbolic links only. It never edits or replaces your `opencode.json(c)`, or your own agents, commands or skills. On a name clash it stops and changes nothing. Then quit every OpenCode window and run `opencode service restart`.
6. **Worktrunk hook** (C2). Merge the `pre-start` factory hook into `~/.config/worktrunk/config.toml`. Do not replace the file. Do not use a project `.config/wt.toml` for this hook. Approve any project hooks of a repo one time in your terminal if the repo has them.
7. **Ghostty** (C6). Do not replace your Ghostty config. Add one `config-file` line that loads the factory file.
8. **Turn the factory on in a project** (C3). Do this one time per project, in its default-branch worktree (`main` or `master`). Start OpenCode there and type `/factory-init`. It runs `factory-init --main`. It commits nothing. `git status --porcelain` must stay empty. Then quit OpenCode, run `opencode service restart`, and start OpenCode again in that folder so the repo config loads.
9. **Write the repo map** in `.factory/notes.md`, and install only the gate tools that the repo needs (C3 step 5, C4). Get your employer's approval before you install a tool.
10. **First run** (C5). In the folder of the branch that the work starts from:

    ```zsh
    wt switch dev          # or: cd ~/src/<project>/dev
    opencode               # or: factory
    ```

    In a factory worktree the repo config sets `default_agent` to `factory-orchestrator`, so a new session starts with that agent and no extra step. In a repo with no factory setup, your own default agent stays. The `factory` wrapper refuses outside a factory repo and in a request worktree. The line under the input box shows `Factory-Orchestrator · <your strong model>`.

The built-in OpenCode agents `plan` and `build` stay available. They are not factory agents. `Shift+Tab` cycles through the factory agents and also through these two (`factory-setup.md`, C5).

### Check the install

In a factory worktree (after C3):

```zsh
factory-status --summary
factory-status --models
```

`--summary` must print `factory: on`, the repo path, the home or request-worktree line, and one `agent factory-...: configured model ...` line for each factory agent. It ends with a `models:` line (the same check as `--models`).

`--models` must print `models: OK`, or only WARN lines that you accept (section 3.5). A FAIL line means a placeholder is still in a file, a model ID is not in `opencode models`, or the verifier has the same family as the builder. Exit 1 means one or more FAIL lines. Fix the model files, run `opencode service restart`, and run the check again.

Also useful (C5): `git status --porcelain` prints nothing; `/factory-init --check` prints no FAIL line.

## 3. Models

The factory does not limit the models. It uses only the list that you give it: the models that OpenCode can reach for you. From that list, each factory agent gets a main model and a fallback model. The list and the choices stay in the kit (`~/factory-kit/models/`). Nothing goes into your global config.

### 3.1 Give the list, and check it

```zsh
opencode models                                  # all the models that you can use
python3 ~/factory-kit/bin/factory_models.py allow --file /tmp/allowed-models.txt          # dry run: prints the table
python3 ~/factory-kit/bin/factory_models.py allow --file /tmp/allowed-models.txt --apply   # after your yes: writes it
```

The file has one full ID on each line, as `opencode models` prints it (`provider/model`, with an optional `#variant`). A line that starts with `#` is a comment. The script refuses the whole list, and writes nothing, when the list is empty, when a line is blank between two IDs, when a line has spaces, when a line has no provider prefix, or when a line is not a valid ID. Each message names the line. `--file -` reads the list from the input (paste). When `opencode` is present, the script warns about each ID that `opencode models` does not list. Run the same command again after the list changes: the assignments are computed again.

### 3.2 How the script chooses

The role preferences are bare model names (no provider), from the Dec 6, 2026 price list (table in 3.3). For each agent the script does this, in order:

1. It looks in your list for the ID with the preferred model name, with any provider prefix (`acme/gpt-5.6-terra` and `lab/gpt-5.6-terra` both match `gpt-5.6-terra`).
2. If that model is not in the list, it takes the closest known model by tier (tier 1 cheap, 2 small, 3 mid, 4 strong; one tier lower or higher at most), with the family rules (3.5). It never picks a deprecated model.
3. If no known model fits, or the only fitting models have the family of the builder (for the verifier), the table has an `ASK` line (`HAND` in the setup script). A model that the script does not know is never chosen by itself. Choose one yourself: `factory_models.py allow --set factory-verifier=provider/model`. The choice is saved in `models/overrides.txt`.

Where the models are written (only after `--apply`, or your yes in Part 0):

| Place | What the script writes |
|---|---|
| Kit agent file `~/factory-kit/opencode/agents/factory-<name>.md` | The `model:` line in the front matter |
| Kit repo config `~/factory-kit/opencode/factory-repo.jsonc` | `model` (the orchestrator model) and `agents.title.model` |
| `~/factory-kit/models/` | `allowed-models.txt` (your list), `overrides.txt`, `active-set.txt` (`main` or `fallback`) |
| Your global `~/.config/opencode/opencode.jsonc` | Nothing. Do not add a key that starts with `factory` there: `factory-install` stops on it. |

Until the allow step is done, each kit agent file holds the placeholder `PROVIDER/<model name>`, and `factory-status --models` prints FAIL.

To use the fallback set on a heavy day, and to go back:

```zsh
python3 ~/factory-kit/bin/factory_models.py use fallback           # dry run: shows the changes
python3 ~/factory-kit/bin/factory_models.py use fallback --apply
python3 ~/factory-kit/bin/factory_models.py use main --apply       # back to the main set
```

After each change: quit every OpenCode window, run `opencode service restart`, then run `factory-status --models` in a factory repo (A4 in `factory-setup.md`).

### 3.3 Table of every factory agent

| Agent | What it does | Config key | Preferred main | Why | Preferred fallback |
|---|---|---|---|---|---|
| Orchestrator | The agent you talk to. Default agent in a factory repo. Grills, plans, starts subagents, ships. | `factory-orchestrator` | `gemini-4-hydrogen` | Many turns, so cost counts. The vendor names it for the coordinator and worker role, with tool use and 1M context. | `gemini-3.8-flash` |
| Planner | Writes the spec and the small task files. Never writes product code. | `factory-planner` | `gemini-4-carbon` | The hardest thinking, few tokens. The vendor names it its most capable reasoning model. | `gemini-4-hydrogen` |
| Builder | Implements one approved task. | `factory-builder` | `gemini-4-hydrogen` | Most tokens. Fast, good on the terminal benchmark of the vendor, half the price of Carbon. | `gemini-3.8-flash` |
| Strong builder | The builder rules on a strong model, for an escalation or a merge conflict. You click to start it. | `factory-builder-strong` | `gemini-4-carbon` | Hard cases only. Model card: Terminal-Bench 4.0 65.2%, the highest score that we found for this list. | `gemini-4-hydrogen` |
| Verifier | Writes acceptance tests, runs the gates, records a verdict. Also runs `/factory-repro`. | `factory-verifier` | `gpt-5.6-terra` | Another vendor than the builders, so no FAIL and no WARN. GPT-5.6 mini tier, reasoning effort up to max, 1M context, mid price. | `gpt-5.6-terra` |
| Reviewer (for the verifier) | Read-only. Reviews a task diff against the spec. | `factory-reviewer` | `gpt-5.6-luna` | Many short reads. Another vendor than the builder, low price. | `gpt-5.6-luna` |
| Review rules | Read-only. Checks the request diff against the project rules files. | `factory-review-rules` | `gpt-5.6-luna` | Simple rule matching. Cheap, another vendor. | `gpt-oss-120b` |
| Review bugs | Read-only. Looks for clear bugs in the changed lines. | `factory-review-bugs` | `gpt-5.6-terra` | Bug finding needs a strong model. | `gpt-5.6-luna` |
| Review history | Read-only. Uses git log, blame and show for context. | `factory-review-history` | `nemotron-super-120b` | A third family, made for tool use, very cheap. | `nemotron-super-120b` |
| Scorer | Read-only. Scores each candidate issue from 0 to 100. | `factory-review-score` | `gpt-oss-120b` | A short scoring task. Cheap open-weight model. | `gpt-oss-20b` |
| Title | OpenCode title agent (not a factory worker). | `title` | `nova-micro` | A few words per session. The cheapest model in the list. | `nova-micro` |

Models that the script knows and does not prefer: `gemini-4-neon`, `gpt-5.4`, `gemini-3.1-pro-preview`, `gemini-3.5-flash`, `nova-lite` and `nova-pro`. It can use them as a substitute. It never chooses `gemini-4-argon` (deprecated by the vendor; from Dec 15, 2026 it routes to Carbon) or `gemini-3.7-flash` (reported deprecated) by itself.

`/factory-repro` is a command, not an agent. It starts `factory-verifier` in REPRO MODE (existing commands only, no edit, no verdict). It has no model of its own. The other slash commands also use an agent from the table (`/factory-spec` and `/factory-ledger` and `/factory-retro` use the planner; `/factory-build` and `/factory-rework` use the builder; `/factory-escalate` and `/factory-resolve` use the strong builder; `/factory-verify` uses the verifier; `/factory`, `/factory-init`, `/factory-status` and `/factory-review` use the orchestrator).

The built-in OpenCode agents `plan` and `build` stay on. They are not factory agents and they are not in this table. The factory does not change their prompts or permissions. Do not give them a `factory-` name.

### 3.4 Cost per request: an example only

This is an example for the Dec 6, 2026 price list (USD per 1M input and output tokens: nova-micro 0.035 and 0.14; gpt-oss-120b 0.15 and 0.60; nemotron-super-120b 0.15 and 0.65; gpt-5.6-luna 0.26 and 1.58; gemini-3.8-flash 0.75 and 3.75; gemini-4-hydrogen 1.50 and 7.50; gpt-5.6-terra 2.64 and 15.84; gemini-4-carbon 4.00 and 20.00), with the preferred models of 3.3. Your prices and your list can be different. Compute the cost again for them.

Assumptions for one typical request: 3 tasks, 5 builder runs (3 tasks, 1 rework, 1 review fix), 6 verifier runs (one is a repro), half an escalation, 2 review rounds. Input tokens count each re-read of the context in the agent loop. No cache discount. Input 7.2M tokens and output 261k tokens in total. Calculation: `models36/budget.py` in this repository.

| Set | Cost per request (example) | Requests per $50 day (example) |
|---|---|---|
| Main preferences | about $15.60 | 3 |
| Fallback preferences (until Dec 31, 2026) | about $9.90 | 5 |
| Fallback preferences (from Jan 1, 2027, when Gemini 3.8 Flash goes to $1.50 and $7.50) | about $12.80 | 3 |

The verifier is the largest part of each set (about $5.50). The orchestrator and the builder come next. The real numbers can be different: a large repo makes each re-read larger, and a cache discount makes input cheaper.

### 3.5 Family rules (`factory-status --models`)

`factory-status --models` runs `python3 bin/factory_models.py check`. A family is:

- `gemini-4-*` (Hydrogen, Neon, Argon, Carbon): one family, `gemini-4`.
- Other Gemini models: `gemini-pro` or `gemini-flash`. Gemini Pro and Gemini Flash are different families. A Gemini name with no known class: `gemini-other` and a WARN.
- `gpt-5.x`: `gpt`. `gpt-oss-*`: `gpt-oss` (another family than `gpt`).
- `nova-*`: `nova`. `nemotron-*`: `nemotron`.
- Another name: the name without the provider, cut at the first digit, dash or dot.

The rules:

- A placeholder (`PROVIDER/...`, `STRONG_*`, `WEAK_*`): FAIL.
- A model that `opencode models` does not list: FAIL.
- A model that is not in the saved list of the kit: WARN.
- The verifier family is the same as the builder family: FAIL.
- The verifier family is the same as the strong builder family: WARN.
- A reviewer with the family of the builder: WARN.
- `opencode` is not found: WARN, and the model IDs are "not verified".

When the script substitutes a model, it avoids these cases. The preferences themselves pass with no FAIL and no WARN (tested). When your list has only one family, the allow step refuses to write (a FAIL line) and tells you.

### 3.6 What happens when a model ID is wrong

- `factory-status --models` prints FAIL when the ID is still a placeholder or is not in the output of `opencode models`. That check is in the factory script. It does not change how OpenCode starts.
- If an agent names a model that is not available, OpenCode does not stop. It uses the session model instead. This was tested with OpenCode 2.3.2 (`factory-setup.md`, A4 and Notes and limits). Not verified again against the current OpenCode docs: the docs describe the `provider/model#variant` form and that a subagent with no model inherits the session, but they do not state this fallback in the local copy of the docs.
- An unknown `#variant`: not verified in the local OpenCode docs (they show the form, not the error). If you are not sure, remove the `#variant` from the list and run the allow step again.

## 4. Update

The short path (`factory-setup.md`, C1 step 7 and C5 step 2):

1. Change the kit files in `~/factory-kit` and commit them in that local repo. Never add a remote.
2. Run `factory-install` again in the kit folder (it adds links for new files and changes nothing that already points at the kit).
3. Quit every OpenCode window, run `opencode service restart`, and start OpenCode again. The service keeps the old config until it restarts (tested).
4. In a factory repo run `factory-status --summary` and `factory-status --models`.

To change the models after your list changes, edit the list and run the allow step again (section 3.1). To run only the checks: `python3 ~/factory-kit/bin/factory_setup.py --check --projects <folder> ...`.

## 5. Uninstall

- **Global links only:** in the kit folder, run `factory-install --remove`. It removes only the symbolic links that point into the kit. It does not edit your `opencode.json(c)`. Only you run `--remove`.
- **One work repo:** in your terminal, run `factory-init --remove` (`factory-setup.md`, C3). It sets `core.hooksPath` back, removes the factory git settings and the hook wrappers and the config links. It keeps `.factory/` and the exclude lines. Delete those by hand if you want. The agents cannot run `--remove`.

## 6. Troubleshooting

| Symptom | What to do |
|---|---|
| `factory-install`: run this from a neutral folder, not from a work repo | `cd ~/factory-kit` and run it again. |
| `factory-install` stops with a name clash | A global agent, command or JSON key that starts with `factory`, or a skill with the same ID and other text, is already there. Rename or remove yours. The script changed nothing. See C1. |
| `factory: NOT A FACTORY REPO` | This folder has no factory git settings. Run `/factory-init` in the default-branch worktree (C3), or open a worktree of a repo that already has the factory. |
| `factory-status --models` prints FAIL for a placeholder | The allow step is not done. Run `factory_models.py allow --file LIST` (dry run), ask yourself if the table is right, then `--apply` (section 3.1). |
| `factory-status --models` prints FAIL: the ID is not in `opencode models` | Copy the ID again from `opencode models`. If the gateway does not list a model today, run `factory_models.py use fallback --apply`, or set another listed ID in that agent file. |
| `factory-status --models` prints FAIL: verifier family equals the builder | Give the verifier a model of another family (for Gemini, Pro and Flash are different families). |
| The footer model is not the model you set | Quit OpenCode, run `opencode service restart`, start it again (C1, C5). |
| An agent cannot run `factory-status` or `factory-gate` | PATH in the OpenCode process does not include the kit `bin`. Add it to `~/.zshrc`, open a new shell, start OpenCode from there (C1 steps 3 and 4). |
| `ghostty` is not on PATH | Use the path in section 1, or the Ghostty About menu. Merge the factory file as C6 describes. |
| `wt --help` does not name Worktrunk | Another `wt` is on PATH. Fix PATH. Do not use `git worktree`. |
| `opencode --version` shows 1.x | Stop. This kit uses OpenCode 2 keys (A1). |
| After `npm install`, factory hooks do not run | A hook manager set `core.hooksPath` again. Run `factory-init --check`, then `/factory-init` if needed (C3). |
| OpenCode has a saved "Always allow" for `factory-ship` or `factory-approve` | Each of those must be your click. The script refuses. Remove the rule (`factory-setup.md`, D6). |
| `glab auth status` or `gh auth status` fails | Log in once in your terminal: `glab auth login` or `gh auth login`. The factory stores no token. |

More recovery steps: `factory-setup.md`, D3.
