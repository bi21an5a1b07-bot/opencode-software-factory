# Software factory setup for OpenCode, Worktrunk and Ghostty

Version: 3.7, Dec 6, 2026 (MST). Changes in 3.7: (1) the default kit folder is `~/factory-kit` (change it with `--kit` or `$FACTORY_KIT`), and the example project paths are generic (`~/src/<project>/main`); (2) a new step, the allow list (A4, Part 0): you give the list of models that OpenCode can reach (one `provider/model` on each line), and `factory_models.py allow` gives each agent a main model and a fallback model, only from that list, with the family rules; the files of the kit carry the placeholder `PROVIDER/<model name>` until you run it; (3) this file is for a fresh install only: it has no upgrade, no cleanup and no removal of an older factory. Version 3.6, Dec 6, 2026. Changes in 3.6: one Python script, `factory_setup.py`, installs the kit with a dry run first, a backup of each file that it changes and a short summary (Part 0); each factory agent has its own model (A2); the model check is the Python script `factory_models.py` (`factory-status --models` calls it), with the families gemini-4, gemini-pro, gemini-flash, gpt, gpt-oss, nova and nemotron. Version 3.5, Dec 6, 2026. Changes in 3.5: (1) a review step after all tasks are done and before you accept: four read-only reviewers and a scorer, nothing posted to GitLab or GitHub (D1a); (2) the builder agents follow four working rules (think before coding, simplicity first, surgical changes, goal driven execution); (3) the orchestrator grills you with `grill-with-docs` first, writes the agreed glossary and ADRs as drafts, and `factory-run --apply-docs` commits them on the request branch; (4) the built-in `build` and `plan` agents stay available; (5) a review fix task needs no approval click of yours (every other task still does); (6) ideas of the public `pstack` plugin (MIT), written again for the factory (D1b): a model check, a decision log, an Attention block, an optional merge request body, blast radius, repro of review bugs and more. Version 3.4, Dec 5, 2026. Change in 3.4: `factory-ship` opens a GitLab merge request with `glab mr create` (your own glab login), and uses the GitLab push options only when glab is missing or cannot list the merge requests before the push; every host except github.com is GitLab; the old-task cleanup is left to you. Version 3.3, Dec 4, 2026. Change in 3.3: one request runs on one new Worktrunk branch from the branch that you are on; after your acceptance `factory-ship` pushes that branch and opens a merge request into it; the Ghostty file is back (C6) (Part D). Version 3.2, Dec 4, 2026: the workers run as OpenCode subagents. Version 3.1, Dec 1, 2026: the model lock is removed (A4). Version 3.0: Nov 18, 2026. Tested against OpenCode 2.3.2 and Worktrunk 0.83.0; the subagent flow is not tested with a live OpenCode (D5).

Two main rules of this version:

- **You install the factory one time, globally.** The factory agents, commands and skills go into your global OpenCode folders as links to your kit. The kit is `~/factory-kit`. It is never a work repo and never gets a GitLab remote.
- **You commit no factory file to a work repo.** In each project, `/factory-init` adds only files that git ignores through `.git/info/exclude`, plus local git settings. `git status --porcelain` stays empty.

For a short install walkthrough on your Mac (prerequisites, the steps in order, and a model table for each factory agent), see `install.md` in the same folder as this file. This file is the source of truth for the full procedure and the kit file contents. `install.md` links here and does not replace it.

## Part 0. For the OpenCode build agent: install with one script (version 3.7)

The user gives you this file. Do this part, and only this part. The script `factory_setup.py` does every step of Parts B and C1 and turns the factory on in each project folder. You do not write the kit files one at a time. You run one command and read its short summary. The script uses Python 3.9 or later and the standard library only (the macOS system `python3` is 3.9). It never commits, resets, pushes, fetches or deletes. This file is for a fresh install: it has no upgrade of an older factory.

Start the `build` agent in a neutral folder, not in a work project. The script does not use your current folder: it reads this file from the path in step 1, writes the kit to `~/factory-kit` (or `--kit`, or `$FACTORY_KIT`), and runs `factory-install` in that kit folder. Any neutral folder works, for example your home folder or the folder that holds this file. The kit folder is created when the script applies the changes.

1. Ask the user three questions, and wait for the answers:
   - The full path of this file (for example `~/Downloads/factory-setup.md`), if you do not know it.
   - The models that OpenCode can reach. Tell the user to run `opencode models` and to give you the IDs that they accept, one full ID on each line, exactly as it is printed (`provider/model`). Write them into the file `/tmp/allowed-models.txt`, one ID on each line and nothing else. Do not guess an ID.
   - The project folders to turn the factory on in (git repositories or Worktrunk worktrees, for example `~/src/<project>/main ~/src/<project>/dev`). Give the main or master worktree of each project, and any other worktree that the user uses. "None" is a correct answer.
2. Check Python: `python3 -c 'import sys; print(sys.version)'`. It must show 3.9 or later. If not, stop and tell the user.
3. Copy the script out of this file (it is section B5 `bin/factory_setup.py`). Use exactly this command, with the path of step 1 as `SETUP`:

   ```zsh
   SETUP=~/Downloads/factory-setup.md
   python3 -c 'import re,sys; t=open(sys.argv[1]).read(); m=re.search(r"`~/factory-kit/bin/factory_setup\.py`\n\n(`{3,4})python\n(.*?)\n\1\n", t, re.S); open(sys.argv[2], "w").write(m.group(2) + "\n")' "$SETUP" /tmp/factory_setup.py
   ```

4. Dry run (changes nothing). Give the project folders of step 1 after `--projects`, or leave out `--projects`:

   ```zsh
   python3 /tmp/factory_setup.py --setup-file "$SETUP" --models-file /tmp/allowed-models.txt --projects ~/src/<project>/main --dry-run
   ```

   Show the user the output. Each line starts with one word: `INFO` (a fact, and the table of models: one line for each agent with its main model and its fallback model), `PLAN` (a change that `--apply` will do), `HAND` (a step for the user), `WARN`, `SKIP` (a bad project path, not changed) or `FAIL`. The last line is the summary. A line that begins `FAIL model list` means that a line of the list is wrong (a blank line, a line with spaces, a line with no provider prefix): tell the user which line, fix the file, and run again. A `HAND model ...` line means that no known model of the list fits that agent: ask the user for an ID of the list, and add `--set factory-<agent>=<ID>` to the command. A `WARN` line about an ID that `opencode models` does not list: tell the user. If a line starts with `FAIL`, stop and tell the user.
5. Ask the user: "Write these models and apply these changes?" Continue only when the user says yes. The script writes the models only after this yes.
6. Apply. Use the same options, with `--apply` in place of `--dry-run`. The script copies each existing file that it changes into `~/factory-backup-<time>/`, writes the kit, saves the list of models and the models in the kit (not in your global OpenCode config), runs `factory-install`, runs `factory-init --main` and `factory-init` in each project folder, and then runs the checks.
7. Report to the user: the summary line, each `FAIL`, `WARN`, `HAND` and `SKIP` line, and the backup folder if one was made. The `HAND` lines are steps for the user: put the kit `bin` folder on PATH (C1), add the Worktrunk hook (C2) and the Ghostty file (C6), then quit every OpenCode window and run `opencode service restart`. The script edits none of those files.
8. Later (any time): to change the models after the list changes, edit the list file and run `python3 ~/factory-kit/bin/factory_models.py allow --file /tmp/allowed-models.txt` (a dry run that prints the table), ask the user, then run it again with `--apply`. To run the checks only: `python3 ~/factory-kit/bin/factory_setup.py --projects <folders> --check`.

The script changes only these items: the kit folder, the links that `factory-install` adds in `~/.config/opencode` (it never replaces a file of yours), and in each project the local git settings, the hook wrappers, `.git/info/exclude` and the ignored `.factory/` and `.opencode/opencode.jsonc` (`factory-init`). It backs up each file that exists before it changes it. A project folder that is not a git folder, or a project without its main or master worktree, is skipped and reported.

## Quick start

a. One time, global install (Parts A to C1):

   1. Do Part A: check the versions, pick your default models, back up `~/.config/opencode`, set the default models.
   2. Give this file to OpenCode in the kit folder (Part B). It creates the kit. It does not touch `~/.config` or a work repo.
   3. Review the kit, set PATH, then run `factory-install` in the kit folder (C1). It links the agents, commands and skills into `~/.config/opencode`. It merges: it adds links and never replaces or edits your files.
   4. Add the Worktrunk hook (C2) and the Ghostty file (C6).

b. For each project, one time (C3):

   1. Open a terminal in the default-branch worktree: `cd ~/src/<project>/main` (or `/master`).
   2. Start `opencode` and type `/factory-init`. It runs `factory-init --main` on the strong model.
   3. Restart OpenCode in that folder. `/factory-init --check` checks the setup again. It is safe to run `/factory-init` again at any time.

c. Every day (C5):

   1. Go to the branch that the work starts from: `wt switch dev` (or `cd` into its worktree). Any branch works, also `main`.
   2. Start `opencode` (or `factory`). The orchestrator is the default agent. Check the line under the input box: `Factory-Orchestrator` and your strong model. Type `/factory-status` for a full check.
   3. Talk only to the orchestrator. Give it your directions. For one request it makes ONE new branch `factory/<request>` from your branch, runs all tasks there, and after your acceptance pushes that branch and opens a merge request (GitLab) or pull request (GitHub) into your branch.

### How it works

| What | Where | In git? |
|---|---|---|
| Factory agents `factory-orchestrator` (primary), and the subagents `factory-planner`, `factory-builder`, `factory-builder-strong`, `factory-verifier`, `factory-reviewer`, and the read-only review agents `factory-review-rules`, `factory-review-bugs`, `factory-review-history`, `factory-review-score` | `~/.config/opencode/agents/factory-*.md`, links to `~/factory-kit/opencode/agents/` | No |
| Factory commands `/factory`, `/factory-init`, `/factory-status`, `/factory-spec`, `/factory-build`, `/factory-rework`, `/factory-escalate`, `/factory-resolve`, `/factory-verify`, `/factory-repro`, `/factory-ledger`, `/factory-retro`, `/factory-review` | `~/.config/opencode/commands/factory*.md`, links to `~/factory-kit/opencode/commands/` | No |
| Skills: `factory-gate`, and from Matt Pocock's skills (MIT license, attributed in each file): `grill-me`, `grilling`, `handoff`, `grill-with-docs`, `domain-modeling`, `wayfinder`, `to-questionnaire` (orchestrator only), `code-review`, `diagnosing-bugs` (verifier only), `resolving-merge-conflicts` (builder only, for `/factory-resolve`) | `~/.config/opencode/skills/<id>`, links to `~/factory-kit/skills/` | No |
| The repo config: policies, `default_agent`, instructions. The built-in `build` and `plan` agents stay on. | `~/factory-kit/opencode/factory-repo.jsonc`, linked as `<worktree>/.opencode/opencode.jsonc` by `factory-init` | No. Ignored by `.git/info/exclude`. |
| Rules, coding standards, templates | `~/factory-kit/standards/`, `templates/` | No |
| Scripts (`factory`, `factory-install`, `factory-init`, `factory-sync`, `factory-ship`, `factory-gate`, `factory-integrity`, `factory-status`, `factory-approve`, `factory-run`, `factory-protected`) and the hook dispatcher | `~/factory-kit/bin/`, `~/factory-kit/hooks/`. They stay in the kit. | No |
| The models of the agents (A4). There is no model limit. | `~/factory-kit/opencode/agents/factory-*.md`, `~/factory-kit/opencode/factory-repo.jsonc`, and the list in `~/factory-kit/models/` (written by `factory_models.py allow`). Not your global config. | No |
| Specs, tasks, approved tasks, requests (base branch and merge request target), ledger, findings, notes, run table, handoff files | `<home>/.factory/`. The home is the worktree where you start OpenCode (for example `dev`). Repo-wide `notes.md`, `required-tools.txt` and `protected-paths.txt` come from the main checkout. | No. Ignored. |
| Spec-phase files: draft glossary and ADRs of the grill (`grill-with-docs`), the agreed understanding, wayfinder map and tickets, questionnaires | `<home>/.factory/docs/<request>/` (drafts, same paths as in the repo), `<home>/.factory/docs/<request>-understanding.md`, `.factory/wayfinder/`, `.factory/questionnaires/` | No. Ignored. The orchestrator cannot write `GLOSSARY.md` or `docs/adr/` in the repo (tested). `factory-run --apply-docs` commits the drafts on the request branch. |
| Review files: summary and candidate issues of the review step | `<home>/.factory/review/` | No. Ignored. |
| Copies for the request, `.factory/BASE` (the merge request target, for example `origin/dev`), `REQUEST`, `TASK`, `TASK_START` and the lock `ACTIVE` | `<request worktree>/.factory/` | No. Ignored. |
| Git hooks | `<git common dir>/factory-hooks/` (inside `.git`), set by local `core.hooksPath` | No |
| Settings `factory.main`, `factory.defaultBranch`, `factory.prevHooksPath`, `core.hooksPath` | the local git config, `.git/config` | No |
| Worktrunk hook that runs `factory-init` in each new worktree | `~/.config/worktrunk/config.toml` (your user config) | No |

Why the global agents are safe in every repo: each factory agent file has its full permission list. It has the deny rules of the repo config policies too (no `git push`, no `kubectl`, no `helm install` or `upgrade`, no `docker push`, no cloud CLIs, no edit of `.gitlab-ci.yml`, `.gitlab/` or `.factory/protected-paths.txt`). The first action of each factory agent is `factory-status --summary`. Outside a factory repo, it prints `NOT A FACTORY REPO`, and the agent stops (only `/factory-init` continues). Tested in a repo with no factory setup.

Why a repo config link is still necessary: policies are the only rules that a saved "Always allow" cannot undo. Global policies would apply to all your repos. The repo config also sets `default_agent` to `factory-orchestrator` (only in factory repos, never globally), and loads the factory rules and `.factory/notes.md`. The built-in `build` and `plan` agents stay on (the table above). The factory does not change their prompts or permissions.

Why `.git/info/exclude` and not `.gitignore`: a `.gitignore` change is a commit. `info/exclude` is local and never committed. Git keeps it in the common git folder, so it applies to the main checkout and to every linked worktree of the repo (tested).

Why `factory-init` runs in each worktree: a new worktree gets only the tracked files. Ignored files, such as `.opencode/opencode.jsonc` and `.factory/`, do not appear in it. The Worktrunk `pre-start` hook (C2) runs `factory-init` in each new worktree before you or an agent can use it.

Default branch: a project uses `main` or `master`. `factory-init --main` finds it and saves it as the local git setting `factory.defaultBranch`, and runs only in that worktree. The base of a request is different: it is the branch of the folder where you start OpenCode (any name, for example `dev`), and its upstream is the merge request target (Part D).

---

## Part A. For the user: do this first

### A1. Check the versions

Run these commands in zsh:

```zsh
opencode --version   # expect 2.3.2 or later
wt --version         # expect 0.83.0 or later (Worktrunk)
command -v jq git    # both must exist
command -v glab      # GitLab repos (merge requests); log in once: glab auth login
command -v gh        # GitHub repos (pull requests); log in once: gh auth login
ghostty --version    # expect 1.4.0 or later
python3 --version    # expect 3.9 or later (the factory scripts in Python use the standard library only)
```

If `ghostty` is not found, run `/Applications/Ghostty.app/Contents/MacOS/ghostty --version`, or look in the Ghostty menu > About Ghostty.

If `opencode --version` shows 1.x, stop. This file uses OpenCode 2 keys. (Note: OpenCode 1 uses `agent`, `permission`, `bash`, `task`, `prompt`, `maxSteps` and `command` in place of the OpenCode 2 keys `agents`, `permissions`, `shell`, `subagent`, `system`, `steps` and `commands`.)

If `wt` is a different program on your Mac, check that `wt --help` shows "Worktrunk". The user uses Worktrunk for all worktrees. The factory makes every worktree with Worktrunk, never with the worktree subcommand of git.

### A2. The models for each agent (version 3.7)

The factory does not limit the models. It gives each agent a main model and a fallback model, only from the list that you give it (A4). The role preferences below are bare model names, with no provider. The script matches each name to the ID in your list with that model name, whatever the provider prefix is. When a preferred model is not in your list, it takes the closest known model by tier, with the family rules (A4a.1), or it leaves the agent for you (an `ASK` line).

| Agent | Preferred model (main) | Preferred model (fallback, heavy days) |
|---|---|---|
| `factory-orchestrator` | `gemini-4-hydrogen` | `gemini-3.8-flash` |
| `factory-planner` | `gemini-4-carbon` | `gemini-4-hydrogen` |
| `factory-builder` | `gemini-4-hydrogen` | `gemini-3.8-flash` |
| `factory-builder-strong` | `gemini-4-carbon` | `gemini-4-hydrogen` |
| `factory-verifier` (and `/factory-repro`) | `gpt-5.6-terra` | `gpt-5.6-terra` |
| `factory-reviewer` | `gpt-5.6-luna` | `gpt-5.6-luna` |
| `factory-review-rules` | `gpt-5.6-luna` | `gpt-oss-120b` |
| `factory-review-bugs` | `gpt-5.6-terra` | `gpt-5.6-luna` |
| `factory-review-history` | `nemotron-super-120b` | `nemotron-super-120b` |
| `factory-review-score` | `gpt-oss-120b` | `gpt-oss-20b` |
| title agent (repo config) | `nova-micro` | `nova-micro` |

These are preferences, not IDs. Until you run the allow step (A4), each kit agent file holds the placeholder `PROVIDER/<model name>`, and `factory-status --models` prints FAIL for it. The reasons, and an example of the cost for the Dec 6, 2026 price list, are in `install.md`, section 3.

You can use other models too, for example with `/models`. Only the defaults go into the files. The default branch is not set here: `/factory-init` finds `main` or `master` in each project (C3).

### A3. Back up your global OpenCode setup and look for conflicts

You already have a global OpenCode setup. The factory adds to it in one place: the global factory links (`factory-install`, C1). The models stay in the kit (A4). `factory-install` adds links only. It never edits or replaces one of your files. It stops before any change when a name is already in use. Some global settings can change or weaken the factory rules. Do this check one time.

Before you start:

- Use a strong model from your list for the setup session (A5).
- Back up `~/.config/opencode` (step 1). The backup is your way back.
- Read each edit and each command before you allow it. During the setup, no factory permission is in force.
- After the setup, and after each kit change, quit OpenCode, run `opencode service restart`, and start OpenCode again. The service keeps the old config until it restarts (tested).

1. Back up (zsh):

   ```zsh
   ts=$(date +%Y%m%d-%H%M%S)
   cp -Rp ~/.config/opencode ~/.config/opencode.backup-$ts
   [ -d ~/.config/worktrunk ] && cp -Rp ~/.config/worktrunk ~/.config/worktrunk.backup-$ts
   ls -d ~/.config/*.backup-$ts
   ```

2. See which config files OpenCode loads, and the agents that it sees. Run these in a work repo after C3, and now in any folder:

   ```zsh
   opencode debug config    # lists the configuration sources
   opencode debug agents    # lists the agents
   opencode debug paths     # shows the global paths
   ```

   Tested on Linux with OpenCode 2.3.2: `opencode debug config` prints each config file that it loads and the values that it read from that file. It does not print one merged result. `opencode debug agents` prints each agent with its resolved model.

3. Look for name conflicts and loose rules (zsh; the quotes stop zsh from expanding `*` and `?`):

   ```zsh
   cd ~/.config/opencode
   ls agents agent modes mode commands command skills plugins 2>/dev/null
   ls -d agents/factory* commands/factory* agent command 2>/dev/null
   grep -n -E '"factory[a-z-]*"' opencode.json opencode.jsonc 2>/dev/null
   ls -d ~/.claude/skills/* ~/.agents/skills/* 2>/dev/null
   grep -n -E '"policies"|provider\.use|"enabled_providers"|"disabled_providers"|"permissions"|"permission"|"share"|"mcp"' opencode.json opencode.jsonc 2>/dev/null
   echo "OPENCODE_DISABLE_PROJECT_CONFIG=${OPENCODE_DISABLE_PROJECT_CONFIG:-unset}"
   ls '/Library/Application Support/opencode' '/Library/Managed Preferences' 2>/dev/null
   ```

4. Use this table to decide. Change your global setup only when a row says so.

| What you find | What it does to the factory rules (from the current docs) | What to do |
|---|---|---|
| `OPENCODE_DISABLE_PROJECT_CONFIG=1` | OpenCode skips project `AGENTS.md`. Unverified: it can also skip the project config, and the factory repo config is a project config (the link). | Unset it for factory work. This is required. |
| A global `policies` statement with `"effect": "allow"` | Policies are the reverse of normal settings: global policies are evaluated after project policies, so they win. A global allow can lift a deny policy of the factory repo config (for example `git push` or `kubectl`). | Required: remove each global allow that matches a factory deny. A global `provider.use` allow is OK, because the factory has no provider limit. |
| A global `model` or `small_model` | These set the default model in every project. | Nothing. The factory writes its models into the kit (A4), never into your global config. |
| A global `provider`, `providers` or `enabled_providers` | These set which providers and models you can use. The factory does not change them. | Nothing. |
| A global `policies` deny | It stays in force in factory repos. It can only make the rules stricter. | Nothing. |
| `enabled_providers` or `disabled_providers` (OpenCode 1 keys) | Still loaded in OpenCode 2. They do not override policies. | Nothing. |
| A global agent or command whose name starts with `factory` (in `opencode.json(c)`, `agents/`, `commands/`, or the OpenCode 1 folders `agent/` and `command/`) | Agents and commands merge by name. Yours would change the factory one. | `factory-install` stops and changes nothing. Rename yours. Your agents with other names (for example your own `reviewer`) are not touched (tested). |
| A skill with the same ID as a kit skill (for example `grill-me` or `code-review`) in `~/.config/opencode/skills`, `~/.claude/skills` or `~/.agents/skills` | OpenCode loads one skill for each ID. | Same text as the kit: `factory-install` uses yours and makes no link. Other text: it stops. Rename or remove yours, or delete the kit copy. |
| Global top-level `permissions` | Global rules load first, then repo rules, then agent rules. The last match wins. Each factory agent has a full list that starts with broad rules (`shell *`, `webfetch *`, `websearch *`, `external_directory *`), so it resets them. Global rules for actions that the repo does not cover (for example `read` paths or MCP tools) stay in force. | Check each global `allow`. If one allows a risky action, add a matching deny rule at the end of the `permissions` list in each kit file `opencode/agents/factory-*.md`. |
| Global "Allow always" approvals | Saved approvals are per project. They never override a configured deny. | Nothing. |
| Global MCP servers | The factory repo config adds a `mcp.use` deny policy, so they are off in factory repos. | If you need one here, add an allow line in the policies of `opencode/factory-repo.jsonc`. Unverified: the exact resource name for `mcp.use` (I assume the server name). |
| Global plugins | Plugins load for every project. A plugin can change an `allow` or `ask` decision. It cannot undo a configured `deny`. | Keep only plugins that you trust. The factory needs no plugin. |
| A global `~/.config/opencode/AGENTS.md` | OpenCode loads it with the repo `AGENTS.md` and the factory instructions. It combines them and does not resolve conflicts. | Read it. If it says "push when done", "skip tests" or a similar instruction, move that instruction into the non-factory repos that need it. |
| Files in `/Library/Application Support/opencode` or `/Library/Managed Preferences` | Your employer's managed settings. They outrank all user and repo files. | Do not change them. Tell your IT team if they conflict. |
| A global `share` value | The factory repo config sets `"share": "disabled"`. For normal settings, the nearest config wins, so the factory value wins. | Nothing. |
| A global `default_agent` | It selects the agent of a new session. The factory repo config sets `factory-orchestrator` in factory repos only, and it wins there. | Nothing. Do not set `factory-orchestrator` as your global default. |

{{PART:partA4.md}}

### A5. Start OpenCode for the setup

1. Make the kit folder. Make it a local git repo, so that you can review and undo each change. Never add a remote of a work server to it, and never push it to work:

   ```zsh
   mkdir -p ~/factory-kit && cd ~/factory-kit && git init
   ```

2. Copy this file to a place outside every repo, for example `~/factory-setup.md`.
3. Start OpenCode in `~/factory-kit` (not in a work repo) with a strong model from your list and the built-in `build` agent: `cd ~/factory-kit && opencode`. Select the model with `/models`, and check the model name in the line under the input.
4. Type: `Read ~/factory-setup.md and do Part B exactly.`
5. During the setup, no factory permission is in force. Read each edit and each command before you allow it.
6. When Part B is done, quit OpenCode. Do C1 in your own terminal. Part B never changes `~/.config`.

---

## Part B. Instructions for OpenCode

You are setting up a software factory kit in the folder `~/factory-kit`. The user links it into their global OpenCode folders later with `factory-install`. Follow these rules exactly.

### B1. Rules

1. Work only inside `~/factory-kit`. Do not create, change or delete files outside it. Do not open, change or run commands in any other git repository. Do not change `~/.config` or any global setting.
2. Do not commit. Do not push. Do not run `git config`. The user reviews and commits the kit himself.
3. Create each file in section B5 at the path shown, with the exact contents shown. Do not add, remove or rename keys. Do not "improve" the contents.
4. Do not invent config keys. Every key in `opencode/factory-repo.jsonc` must exist in the schema at https://opencode.ai/config.json.
5. Existing files: before you write a file, check if it exists. If it does not exist, create it. If it exists, do not change it. Stop and show me the difference.
6. Create `opencode/factory-repo.jsonc` LAST.

### B2. Order of work

1. Create all files in B5 except `opencode/factory-repo.jsonc`.
2. Make the scripts executable (B3).
3. Create `opencode/factory-repo.jsonc`.
4. Validate (B6).
5. Report (B7).

### B3. Make the scripts executable

```bash
cd ~/factory-kit && chmod +x bin/factory bin/factory-install bin/factory-init bin/factory-sync bin/factory-ship bin/factory-gate bin/factory-integrity bin/factory-status bin/factory-approve bin/factory-run bin/factory-protected hooks/dispatch
```

### B4. Paths in the kit files

The kit files use the path `~/factory-kit` (in the config, the prompts and the command texts) and `$HOME/factory-kit` (in the scripts, which also accept `FACTORY_KIT`). Use the folder `~/factory-kit`. Do not move the kit to another folder, because the config uses `{file:~/factory-kit/...}` paths.

### B5. Files to create

{{FILES}}

### B6. Validate

1. Get the schema from https://opencode.ai/config.json. Check that every key in `opencode/factory-repo.jsonc` exists in the schema at that place, and that each value has an allowed type and value. Check the front matter of each file in `opencode/agents/` and `opencode/commands/` the same way: an agent file has the keys of one entry of `agents` in the schema, and a command file has the keys of one entry of `commands`. If any key or value fails, stop. Report the key and the schema error. Do not fix it by a guess.
2. Check that each `model:` line in the kit agent files is `PROVIDER/<model name>` (the placeholder that the allow step A4 replaces). If one is not, stop and tell me.
3. Run `bash -n` on each file in `bin/` and `hooks/`. If `shellcheck` is installed, run `shellcheck` on them too. Report the output.

### B7. Report

At the end, print:

1. A list of each file that you created, with its path.
2. Each existing file that you did not change, and the difference.
3. The validation results from B6.
4. This list of manual steps that remain for me (Part C): C1 review the kit, PATH and `factory-install` (global), C2 Worktrunk hook, C3 `/factory-init` in each project, C4 gate tools, C5 daily use, C6 Ghostty.

---

## Part C. For the user: manual steps

Do these steps yourself. These are your personal configs. Back up each file first (A3 made backups). Never overwrite a config. Add to it.

All commands below are for zsh. In zsh, an unquoted `*`, `?` or `[...]` is a pattern. If it matches no file, zsh stops with "no matches found". The commands below quote these characters where it is necessary. Do the same when you type your own commands.

### C1. Review the kit, set PATH, install the factory globally

1. Review the kit: `cd ~/factory-kit && git status && git diff`. Then commit it to the local kit repo: `git add -A && git commit -m "Factory kit"`. This is your kit repo, not a work repo. Never add a GitLab remote to it.
2. The scripts start with `#!/bin/bash`. They run in the macOS bash 3.2 whatever your login shell is. They need `jq` and `wt`. `factory-ship` also uses `glab` (GitLab) or `gh` (GitHub) with your own login. It stores no token.
3. Add the kit and `~/bin` to your PATH in `~/.zshrc` (not `~/.bashrc`). First check:

   ```zsh
   grep -n -E 'factory-kit/bin|HOME/bin' ~/.zshrc
   ```

   If no line has `factory-kit/bin`, add this line and reload. (A line that has only `$HOME/bin`, for example from the old setup, is not sufficient. The new line adds both folders.)

   ```zsh
   cp -p ~/.zshrc ~/.zshrc.backup-$(date +%Y%m%d-%H%M%S)
   echo 'export PATH="$HOME/factory-kit/bin:$HOME/bin:$PATH"' >> ~/.zshrc
   source ~/.zshrc
   ```

4. Agents run `factory-gate`, `factory-status` and `factory-sync` by name, so the OpenCode process must have this PATH. Start OpenCode from a new shell after this step.
5. Install the factory globally. Run it in the kit folder, never in a work repo (it refuses there):

   ```zsh
   ls -d ~/.config/opencode.backup-* | tail -1   # A3 made this backup
   cd ~/factory-kit
   factory-install --check     # checks for name clashes and lists each missing link; changes nothing
   factory-install
   ```

   It does these steps:
   - First it checks for name clashes: a global agent or command whose name starts with `factory`, a `factory` key in your global `opencode.json(c)`, the OpenCode 1 folders `agent/` and `command/`, and skills with the same ID in `~/.config/opencode/skills`, `~/.claude/skills` and `~/.agents/skills`. On a clash, it stops and changes nothing.
   - It links each kit file `opencode/agents/factory-*.md` into `~/.config/opencode/agents/`, each `opencode/commands/factory*.md` into `~/.config/opencode/commands/`, and each kit skill folder into `~/.config/opencode/skills/`.
   - It never edits, moves or deletes one of your files. Your `opencode.jsonc` is not changed. A second run changes nothing.

6. Quit every OpenCode window, then run `opencode service restart`.
7. To update the kit later: edit and commit the kit, run `factory-install` again (it adds links for new files), then `opencode service restart`. To take the factory out of your global config: `factory-install --remove`. It removes only the links that point into the kit. Only you run `--remove`.

### C2. Worktrunk: run `factory-init` in each new worktree

Use your Worktrunk user config, `~/.config/worktrunk/config.toml`. Do not use the project config `.config/wt.toml`, because that file is tracked in the repo.

Facts that I checked in the Worktrunk 0.82.0 docs and tests (the 3.3 flags checked again in the 0.83.0 docs and with `wt` 0.83.0 on Linux, Dec 4, 2026):

- `pre-start` runs when Worktrunk creates a worktree, before `wt switch` returns. It blocks. A `post-start` hook runs in the background, so it is too late for an agent that starts at once.
- User hooks (in `~/.config/worktrunk/config.toml`) need no approval. Project hooks (in the tracked `.config/wt.toml`) need approval, which Worktrunk saves in `~/.config/worktrunk/approvals.toml`. User `pre-*` hooks run before project hooks.
- Worktrunk shell-escapes template variables such as `{{ worktree_path }}`. Do not put quotes around them. Tested with a path that has a space.
- A hook in table form runs its commands at the same time. A hook as one string runs one command.
- Tested: when a `pre-start` hook fails, `wt switch` exits with code 1, but the worktree stays. Remove it with `wt remove`.
- Tested: in a shell that has no terminal (an agent or a script), an unapproved project hook makes `wt switch --create` fail and create nothing. Approve the project hooks of a repo one time yourself (run `wt switch` in your terminal, or `wt config approvals add`). The factory never uses `--yes`.

1. Look at your current config:

   ```zsh
   grep -n -E 'pre-start|post-start|worktree-path|copy-ignored|^\[projects' ~/.config/worktrunk/config.toml 2>/dev/null
   wt config show
   ```

2. Add the factory hook. Pick ONE form.

   Form A (recommended), for every repo. The hook does nothing in a repo where you did not run `factory-init --main`, so other repos are not changed:

   ```toml
   [pre-start]
   factory = "$HOME/factory-kit/bin/factory-init --hook {{ worktree_path }}"
   ```

   Form B, only for the repos that you name. Get the identifier with `wt config show` in the repo (the line `Identifier:`):

   ```toml
   [projects."github.com/acme/service".pre-start]
   factory = "$HOME/factory-kit/bin/factory-init --hook {{ worktree_path }}"
   ```

   Merge rules: TOML does not allow a table two times. If you already have a `[pre-start]` table, add only the `factory = ...` line under it. If you have `pre-start = "some command"` (one string), change it to a table with two lines, for example `[pre-start]`, `setup = "some command"` and `factory = ...`. If you have a pipeline (`[[pre-start]]` blocks), add the factory line to the first block.

3. If you use `wt step copy-ignored` (for example in a `post-start` hook, to copy build caches), add this to the same file. Without it, `copy-ignored` copies the `.factory/` of the source worktree into each worktree, with unapproved task drafts, the ledger and the run table (tested):

   ```toml
   [step.copy-ignored]
   exclude = [".factory/", ".opencode/"]
   ```

   Use `factory-init`, not `copy-ignored`, for the factory files. `factory-init` copies only the approved tasks, links (not copies) the config, installs the hooks and checks the setup. `copy-ignored` copies all ignored files and checks nothing.

4. Set the `worktree-path` template for the sibling layout. A project folder holds the default-branch worktree (`main` or `master`), your own worktrees (for example `dev`) and one folder for each request beside them:

   ```
   ~/src/<project>/main      (or master)
   ~/src/<project>/dev
   ~/src/<project>/login-timeout   (branch factory/login-timeout)
   ```

   Add this line at the top of `~/.config/worktrunk/config.toml`, before the first table. If you already have a `worktree-path` line, change it, or set this line only for the factory projects under `[projects."<id>"]`:

   ```toml
   worktree-path = "{{ repo_path }}/../{{ branch | replace('factory/', '') | sanitize }}"
   ```

   The template works for `main` and for `master` (tested). The factory scripts never compute a worktree path. They read it from `wt switch --format json` and `wt list --format=json`. A request name that is the name of another folder (for example `dev`) makes `wt switch --create` stop, and nothing is created. Choose another name. The Worktrunk default template is `{{ repo_path }}/../{{ repo }}.{{ branch | sanitize }}`.
5. Worktrunk can make commit messages with an LLM (`[commit.generation]`, used by `wt step commit` and `wt merge`). That LLM call does not go through OpenCode, so the OpenCode settings do not apply to it. Use it only with a model that your employer permits, or do not configure it. When Worktrunk offers to configure it on the first commit, decline unless you are sure.

### C3. Turn on the factory in a project: `/factory-init`

Do this one time for each project, in its default-branch worktree. Nothing is committed.

1. Check what the repo already tracks:

   ```zsh
   cd ~/src/<project>/main      # or .../master
   git ls-files -- AGENTS.md CLAUDE.md opencode.json opencode.jsonc .opencode .factory .config/wt.toml .husky lefthook.yml .pre-commit-config.yaml .githooks
   git config --get core.hooksPath
   git config --get-regexp '^remote\..*\.(push|fetch)$'
   ```

2. Decide with this table:

| What you find | What it means | What to do |
|---|---|---|
| A tracked `.opencode/opencode.json(c)` or `.factory` | The factory link would replace a tracked file. | `factory-init` stops. Do not use the factory in this repo, or ask your team. |
| A tracked `opencode.json(c)` (in the repo root) or other files in `.opencode/` | OpenCode loads it with the factory repo config. For settings, `.opencode/opencode.jsonc` (the factory link) wins. Its `policies` and `permissions` still apply, and its agents and commands can add to the factory ones. | Read it. Look for `policies` allow lines, broad `permissions` allows and agents or commands whose names start with `factory`. |
| A tracked `AGENTS.md` (or `CLAUDE.md`) | OpenCode loads it first, then the factory rules (tested: the repo `AGENTS.md`, then `factory-rules.md`, `coding-standards.md` and `.factory/notes.md`). It does not resolve conflicts. | Do not edit it. Write each conflicting line (for example "push when done" or other test commands) in `.factory/notes.md` under "Repo AGENTS.md". `factory-rules.md` says that the factory rules win. |
| `core.hooksPath` is set (husky sets `.husky/_`), or `.git/hooks` has hooks (for example from `pre-commit install` or lefthook) | The repo has a hook manager. | `factory-init` keeps it: it saves the old path in `factory.prevHooksPath` and the factory hooks run the old hook after the factory checks (tested with a husky-style relative path and with a plain `.git/hooks/pre-commit`). |
| A remote refspec with `refs/notes` | A push can send the verdict notes. | Remove that refspec. `factory-init --check` fails while it is there. |
| A tracked `.config/wt.toml` with hooks | Team Worktrunk hooks. | Approve them one time in your terminal (C2). The factory does not change them. |

3. Turn it on. Start OpenCode in the default-branch worktree and type `/factory-init`:

   ```zsh
   cd ~/src/<project>/main      # or .../master
   opencode
   ```

   `/factory-init` is a global command. It runs on the orchestrator agent and its model, in any repo. It runs only `factory-init --main` (or `factory-init --check` when you type `/factory-init --check`). It never runs `factory-init --remove`. You can also run `factory-init --main` in your terminal. The result is the same.

   `factory-init --main` does these steps:
   - Finds the default branch, in this order: `origin/HEAD`, then the Worktrunk setting (`wt config state default-branch get`), then the one of `main` and `master` that exists. If both exist or neither exists, it stops and asks you to set it: `git config --local factory.defaultBranch main` (or `master`). A name other than `main` or `master` is refused.
   - Refuses when this worktree is not on the default branch. Then open the correct folder. In a sibling worktree of a repo that is already on, it sets up only that worktree.
   - Saves the local git settings `factory.main` (this folder) and `factory.defaultBranch`.
   - Adds `/.factory/` and `/.opencode/opencode.jsonc` to `$(git rev-parse --git-common-dir)/info/exclude`.
   - Sets `factory.prevHooksPath` (your old hooks) and `core.hooksPath` (`<git common dir>/factory-hooks`, an absolute path inside `.git`). Local git settings are shared by all worktrees of the repo.
   - Writes one small wrapper for each hook (`pre-commit`, `pre-push`, and each hook in your old hooks folder) that runs `~/factory-kit/hooks/dispatch`.
   - Creates `.factory/` from the kit templates and links `.opencode/opencode.jsonc` to the kit file `opencode/factory-repo.jsonc`.
   - Runs `factory-init --check` and prints `git status --porcelain`, which must be empty. The check warns when a global factory agent or `/factory-init` is missing (run `factory-install`).

4. Quit OpenCode, run `opencode service restart`, and start OpenCode again in this folder (or run `factory`, C5). The repo config loads only at start.
5. Write the repo map in `.factory/notes.md` (stack, build and test commands, layout). Agents read it. If the repo needs gate tools, list them in `.factory/required-tools.txt` (C4).
6. Existing worktrees: run `factory-init <path>` one time for each of them (for example your `dev` worktree). Then each of them is a home: you can start OpenCode there, and a request starts from its branch. New worktrees from `wt switch --create` get it from the Worktrunk hook.
7. Check: `/factory-init --check` (or `factory-init --check`) prints no FAIL line, and `git status --porcelain` prints nothing, in the main checkout and in a worktree.

`/factory-init` is idempotent. Run it again at any time:

- A second and third run change nothing. The exclude file, `git config --local --list`, the hook wrappers and `.factory/` are identical after each run (tested with snapshots and hashes).
- It never adds a second exclude line, never saves `factory.prevHooksPath` again over your real old hooks path, and never chains the factory hooks to themselves.
- It never overwrites a file in `.factory/`. It creates a template file only when it is missing. Your specs, tasks, notes, ledger and protected paths stay as they are.
- It repairs drift: a `core.hooksPath` that a hook manager set back to your old path (or removed), a missing config link, a missing exclude line and a missing hook wrapper (each tested).
- If `origin` later names a different default branch, it prints a WARN and keeps the saved one. Change it yourself with `git config --local factory.defaultBranch <main|master>` if that is correct.
- The order does not matter: in a sibling worktree before the default-branch worktree, it refuses and changes nothing; after it, it sets up that worktree only (tested in both orders).

To turn the factory off in a repo, run this yourself in your terminal: `factory-init --remove`. It sets `core.hooksPath` back, removes the factory settings (also `factory.defaultBranch`), the hook wrappers and the config links. It keeps `.factory/` and the exclude lines. Delete them by hand if you want. The agents cannot run `--remove`.

How the hooks work:

- `pre-commit`: stops a commit that has a staged factory file (an agent or a person can stage an ignored file with `git add -f`), runs `factory-init --check`, runs `factory-gate fast`, then runs your old `pre-commit` hook.
- `pre-push`: stops a push of `refs/notes/*` (the verdict notes stay on your Mac). For a `factory/*` branch it stops a push whose exact SHA has no `Verdict: APPROVE` note, a push to a different branch name, and a push that is not a fast-forward. In a request worktree it allows only `refs/heads/factory/<request>`. It checks that the push changes no protected GitLab CI file (compared with `.factory/BASE`), then runs your old `pre-push` hook with the same input.
- Each other hook: runs your old hook.
- If a hook manager sets `core.hooksPath` again (husky does this on `npm install`), the factory hooks do not run. `factory-init` (the Worktrunk hook and `factory-run` run it) sets it back when the new value is the old saved path or empty, and fails when it is a different path. Run `factory-init --check` if you are not sure.
- If a hook manager adds a new hook name later, run `/factory-init` again, so that it gets a wrapper.
- During a merge commit (`factory-sync`), the pre-commit gate checks the staged merge result. A protected file is allowed in the merge only when it equals the version of the merged target.

### C4. Gate tools and required tools

`factory-gate` finds each stack by its files (`build.gradle(.kts)` or `settings.gradle(.kts)`, `pom.xml`, `pyproject.toml` or `requirements*.txt`, `package.json` and `tsconfig.json`, `Cargo.toml`, `Chart.yaml`, `Dockerfile`, and YAML files with `apiVersion:` and `kind:`). It uses the repo's own wrappers first: `./gradlew`, `./mvnw`, the `package.json` scripts, `uv run` or `poetry run`. When a tool is missing, it prints a WARN and skips that check. It does not fail.

1. Run `factory-gate fast` in the work repo and read the WARN lines.
2. Install only the tools that the repo needs. Get your employer's approval first. Example (zsh):

   ```zsh
   brew install hadolint kubeconform kube-linter helm   # Helm, Docker, Kubernetes
   brew install conftest trivy grype                    # optional
   ```

   Unverified: these Homebrew formula names. Check each one with `brew info <name>` first. Java, Kotlin, Python and JS/TS tools (Spotless, ktlint, detekt, PIT, ruff, mypy or pyright, pytest, mutmut, ESLint, tsc, Stryker) come from the project build (`build.gradle`, `pom.xml`, `pyproject.toml`, `package.json`). Do not install them globally.
3. Make the important tools required: add one command name per line to `.factory/required-tools.txt` in the main checkout (for example `ruff`, `mypy`, `helm`, `kubeconform`, `hadolint`). Then a missing tool is a FAIL. A new home copies it one time; each request worktree gets a copy from its home.
4. Optional slow checks: `FACTORY_MUTATION=1 factory-gate full` runs PIT, mutmut or Stryker if the repo configures them. `FACTORY_SCAN=1` runs trivy and grype. These download vulnerability data.
5. Rust: if the repo has a `Cargo.toml`, `factory-init --main` copies `nextest.toml` to `.factory/`. `factory-gate full` passes it to `cargo nextest run --tool-config-file`, so the repo's own `.config/nextest.toml` wins where both set a value. Unverified: I did not run nextest with this file.
6. Java and Kotlin acceptance tests: with Gradle, the verifier writes them in `src/acceptanceTest/`. That needs a JVM test suite named `acceptanceTest` in the build. That is a build change, so it is a commit. If you cannot commit it, use the Maven layout: a package named `acceptance` under `src/test/`. That needs no build change.

### C5. Daily use: talk to the orchestrator

1. Check the project one time after C3:
   - [ ] `git status --porcelain` prints nothing in the main checkout and in each worktree.
   - [ ] `git check-ignore -v .factory/notes.md .opencode/opencode.jsonc` names `info/exclude` for both.
   - [ ] `/factory-init --check` prints no FAIL line.
   - [ ] `opencode debug agents` (in the repo) shows the model that you expect for `factory-orchestrator`, `factory-planner`, `factory-builder`, `factory-builder-strong`, `factory-verifier`, `factory-reviewer` and `title`. `build` and `plan` are not in the list, because the repo config turns them off (tested).
2. After each change to the kit, run `opencode service restart`. Tested: the service keeps the old config until it restarts. Then commit the change in `~/factory-kit`.
3. Start the orchestrator in the folder of the branch that the work starts from. The user's way: switch with Worktrunk, or `cd` into the worktree, then start OpenCode:

   ```zsh
   wt switch dev          # or: cd ~/src/<project>/dev
   opencode               # or: factory
   ```

   In a factory worktree the repo config makes `factory-orchestrator` the default agent of a new session (`default_agent`), so it starts with no extra step. In other repos your own default agent stays (the factory never sets a global default agent). `factory` is a small wrapper in the kit: it refuses outside a factory repo and in a request worktree, prints the branch that a new request starts from, and starts `opencode`. If the worktree has no config link yet, run `factory-init` in it one time (C3, step 6).
4. Know that you talk to the orchestrator. Tested in the OpenCode 2.3.2 TUI:
   - The line under the input box shows the active agent and its model, for example `Factory-Orchestrator · <your strong model>`. Look there first.
   - Type `/factory-status`. It always runs on the orchestrator and prints the active agent, the configured model, the repo, the main checkout, the default branch, what this folder is (home and its branch, or a request worktree), the factory state and the request table. The model in the footer must match the configured model.
   - The first reply of the orchestrator starts with one line: `factory-orchestrator | model <model> | <repo> on <main|master>`. Then it runs `factory-status --models` and shows each FAIL or WARN line (a placeholder that is not replaced, a model that `opencode models` does not list, a verifier with the family of the builder), or `models: OK`.
   - Its color is violet (`#8b5cf6`). Unverified: where the TUI shows the agent color. My tests read the screen as text only.
   - To switch agents: `Shift+Tab` cycles through the agents (the factory agents, and also the built-in `build` and `plan` agents, which the factory leaves on), `Ctrl+X` then `A` opens the agent list (tested). The docs name `/agents` for the same list. To go back to the orchestrator at any time, type `/factory <message>`: the command always runs on `factory-orchestrator`, and the session stays on it.
   - `opencode` has no `--agent` option for the TUI. Do not look for one.
   Talk only to the orchestrator. The builders and verifiers run as its subagents in child sessions. You can open a child session to read it or to answer a permission prompt: use the subagent picker under the input box, or the child session keys (`session.child.next`, `session.child.previous`, `session.parent`; see the OpenCode keybinds docs). Unverified: the exact keys on your version.
5. Name the request, then the grill. The orchestrator asks you for the request name (for example `login-timeout`). Then it runs `factory-run --docs-seed <request>`, loads the three skills `grill-with-docs`, `grilling` and `domain-modeling` by exact ID (it tells you "Loaded: ..."; if one does not load, it stops), and grills you in this main session before any plan. It asks rounds of numbered questions, each with a recommended answer, and waits for you. It writes each resolved term at once into a draft `GLOSSARY.md`, and a decision record (ADR) only for a decision that is hard to reverse, surprising without context and a real trade-off. The drafts are in `<home>/.factory/docs/<request>/` with the same paths as in the repo, because the orchestrator cannot write the repo and nothing may go on the base branch. The grill stops only when you say that the understanding is complete. Then the orchestrator writes `.factory/docs/<request>-understanding.md` (request, success criteria, terms, decisions, not in scope), checks that each agreed term and ADR is in the draft files (the file writes of `grill-with-docs` can fail with no error inside an orchestration layer, a known open problem of the skill) and writes any missing one itself. It plays back the summary and waits for your "yes". To use another method, name it in your first message, for example `use wayfinder: <spec>`:
   - `grill-me`: the same interview with no files.
   - `wayfinder`: for work that is too large for one session. It makes a map and decision tickets as local files in `.factory/wayfinder/<effort>/`. It does not use GitLab issues.
   - `to-questionnaire`: it writes a questionnaire to `.factory/questionnaires/to-questionnaire-<slug>.md` for a person who knows the answers. Send it yourself, then give the answers to the orchestrator.
   Unverified: whether you can also type these skill names as slash commands (for example `/wayfinder`) in OpenCode 2.3.2. Naming the method in your message works (tested with a stub model). A skill with `disable-model-invocation: true` is hidden from the model's list, but OpenCode still loads it by exact ID (docs: https://opencode.ai/docs/skills/); the orchestrator prompt names the IDs. Not tested with a live model.
6. Approve the plan: the planner reads the understanding file (its success criteria become the ACs), and the orchestrator writes `.factory/tasks/T-n.md` and runs `factory-approve --show T-n`. Read the task. Then the orchestrator asks to run `factory-approve T-n --code <code>`, and OpenCode shows a permission prompt. Click "Allow once" only. Never click "Always allow": then `factory-approve` refuses all approvals until you remove that rule. The agents cannot edit `.factory/approved/`.
7. Start the request: the orchestrator runs `factory-run --start <request>`. It records the branch of your folder as the base (for example `dev`) and its upstream as the merge request target (for example `origin/dev`), in `.factory/requests/<request>`. Then Worktrunk makes ONE branch `factory/<request>` from the base, and its worktree beside your folder (`wt switch --create factory/<request> --base dev`). It refuses when your folder is on no branch or on a factory branch, when the base has no upstream, or when the base has commits that are not pushed (the merge request would carry them). It never bases the branch on `main` or `master` unless that is your branch. Then the orchestrator runs `factory-run --apply-docs <request>`: it copies the draft files (`GLOSSARY.md`, `GLOSSARY-MAP.md`, `docs/adr/*.md` only) into the request worktree, commits them there (`docs: agreed glossary and ADRs for <request>`) and compares each file with its draft, so they go into the merge request. It writes nothing on the base branch. The planner still works in your folder with no branch (the 3.3 rule).
8. Build and verify, one task after the other, all on the same branch. For each task the orchestrator writes the handoff files and runs `factory-run <request> T-n build`. That prints the subagent call and sets the lock `.factory/ACTIVE` in the request worktree. The orchestrator starts the `factory-builder` subagent with that exact prompt. The subagent first moves its session into the request worktree and checks `pwd` (Part D). After the report the orchestrator removes the lock (`factory-run --release <request>`), runs `factory-run <request> T-n verify` and starts the `factory-verifier` subagent (strong model). Only one subagent works in the worktree at a time. The builders follow four working rules that are in their prompt files (think before coding, simplicity first, surgical changes, goal driven execution). A builder cannot ask you: when a task is unclear it stops with `Escalate: yes`, a `Question:` and `Options:`, and the orchestrator puts that question to you. With no answer the task stays stopped (`BLOCKED` in `runs.md`). The builders and the verifier also read `.factory/UNDERSTANDING.md` (the agreed terms and success criteria). If the builder escalates, the orchestrator asks you, and the `factory-builder-strong` subagent needs your click. The verifier uses two more skills. For each failing gate or test, `diagnosing-bugs` (phases 1 to 3 only) gives a reproduce command, a minimal repro and ranked causes in the finding. The verifier does not change code: the builder does the fix on rework. For the review, `code-review` runs two `factory-reviewer` subagents (read-only), one for your coding standards and one for the approved task, and the verifier copies both reports into the verdict. The verifier and the reviewers check the diff of the task (`.factory/TASK_START..HEAD`); earlier tasks of the request are not out of scope. If a subagent cannot move into its worktree, use the manual way (Part D, D3).
9. Sync before DONE. An `APPROVE` is not the end. The orchestrator then runs `factory-sync <request>`:
   - It fetches the target (for example `dev` from `origin`) with your own git credentials. It does not change your base branch or your folder. When the fetch fails (offline or your login), it stops with exit 3, and the orchestrator tells you.
   - In the request worktree, it merges the target with a merge commit (`<request>: merge origin/dev into factory/<request>`). It never rebases, resets, stashes or forces.
   - Conflicts in protected files (`.gitlab-ci.yml`, `.gitlab/`, the `include: local` files and `.factory/protected-paths.txt`) take the target version. For other conflicts it stops with exit 4. The orchestrator then runs `factory-run <request> <last task> resolve` and starts the `factory-builder-strong` subagent (your click): the builder rules on the strong model. It loads the `resolving-merge-conflicts` skill, resolves within the factory rules, runs `factory-gate fast` and finishes with `git commit --no-edit`. It never aborts the merge and never uses `ours`, `theirs`, rebase, reset or stash. After 2 resolve rounds with conflicts left, the orchestrator asks you.
   - A merge changes HEAD, so the earlier `APPROVE` no longer counts. The orchestrator runs the verifier again on the new HEAD.
   - `factory-sync <request> --check` prints `DONE` only when the target is merged in, no merge is in progress, the tree is clean, no lock is set, and an `APPROVE` note is on that exact HEAD.
   - The agents cannot run `git fetch`, `git pull`, `git merge` or any other remote or history command themselves. Only the `factory-sync` script does it, and only the orchestrator can run that script.
10. Review. After `DONE` and before you accept, the orchestrator runs `factory-review <request>` and the review step (Part D, D1a): four read-only reviewers (two for rules files, one for clear bugs, one for git history), one of which also checks that each changed line traces to an acceptance criterion, then one scorer. Issues with a score of 80 or more stay. It shows you each one with a link (file and lines at the full commit SHA) and writes the result in `runs.md`. For each kept bug issue the verifier runs one existing command and the issue gets a label: `RUN: reproduced`, `RUN: not reproduced` or `read only, not run`. In round 1 the fix starts at once, with no approval click of yours: the planner writes ONE fix task (line `Review-fix: round 1`), `factory-review <request> --approve-fix T-n` approves it (only when exactly one round is done with kept issues, the branch tip is the reviewed commit and no fix task exists yet), the builder fixes it on the same branch, then verify, sync and a second review. You can stop the fix by saying so in chat. After round 2, or when the helper refuses (no third round, no second fix task), you decide about the issues that remain. Nothing goes to GitLab or GitHub. By default the review agents use the model of your session. To give a reviewer its own model, for example a Gemini model, see A4a.
11. Accept and ship. After the review, the orchestrator shows you the tasks, the verdicts, the diff stat and the review result, then an Attention block (5 lines or fewer: what you must decide or look at, and how sure the team is), and asks you to review the branch (for example `git log -p origin/dev..factory/<request>` in your terminal). It also writes the merge request text to `.factory/review/<request>-mr.md`. When you accept, it runs `factory-ship <request> --title "<type(scope): subject>" --body-file .factory/review/<request>-mr.md`, and OpenCode asks you. Click "Allow once": that click is your acceptance. `factory-ship` checks `factory-sync --check` again, refuses a base or protected branch name and a push that is not a fast-forward, then pushes only `factory/<request>` to the remote of the base, with the hooks on. The host comes from the remote URL: `github.com` is GitHub, every other host is GitLab. Override it only if needed: `git config --local factory.forge github` (or `gitlab`). For GitHub it runs `gh pr create --base <base>` with your `gh` login. For GitLab, first it asks glab for the open merge requests of the branch (this proves your glab login and the network before anything is pushed). If that works, it pushes the branch with no options, then runs `glab mr create --source-branch factory/<request> --target-branch <base> --title <title> --description <text> --push=false --no-editor --yes` with your `glab` login (docs: https://docs.gitlab.com/cli/mr/create/, checked Dec 5, 2026). If glab is missing or cannot list, it pushes with the GitLab push options `merge_request.create`, `merge_request.target=<base>` and `merge_request.title` instead (fallback). It prints `path: glab` or `path: push options (fallback: <reason>)` and the link, and saves them in the request file; the orchestrator writes them in `runs.md`. If glab fails after the push, the branch is already on the remote and a push option cannot act on it: you get exit 5 and the glab command to run yourself. Exit 3: the push failed (network or login). Exit 5: the push worked but no merge request was opened; open it yourself. The body file must have the headings `## Why`, `## What changed`, `## Scope`, optionally `## Tradeoffs`, `## Blast Radius` and `## Verification`, in that order, in 40 lines or fewer and 6000 bytes or fewer. A wrong body stops with exit 1 before the push. `glab` and `gh` get the body as it is; the push-option fallback writes each line break as `\n`, and a body with a backslash is replaced there by the factory line. Without `--body-file` the text is the factory line alone, as in 3.4. To protect more branch names, set `git config --local factory.protectedBranches "release/* production"`.
12. Merge the merge request yourself in GitLab or GitHub. Then remove the worktree yourself: `wt remove factory/<request>`. It deletes the ignored `.factory/` copies in that worktree too, and Worktrunk deletes the branch when it is merged (for a branch that is not merged it tells you to use `wt remove -D`). The data in your home stays.

What appears in your work history: the factory commits have the message `T-1: <summary>`, and the verifier commits have the trailer `Factory-Role: verifier`. If your team must not see these, change the message rules in the kit files `opencode/agents/factory-builder.md` and `opencode/agents/factory-verifier.md`, and remove the trailer check in `factory-integrity` (rule 2 and 3 look for it). Squash on merge also removes them from the main branch.

### C6. Ghostty: merge into your config

You use Ghostty as the terminal for OpenCode and Worktrunk. The factory needs only a few Ghostty settings. Ghostty reads the main config from `~/.config/ghostty/config.ghostty` (or `config` before 1.2.3), and on macOS also from `~/Library/Application Support/com.mitchellh.ghostty/`. Do not replace your file. Add one `config-file` line that loads a separate factory file.

1. Find and back up your config files:

   ```zsh
   ls -l ~/.config/ghostty/ "$HOME/Library/Application Support/com.mitchellh.ghostty/" 2>/dev/null
   for f in ~/.config/ghostty/config.ghostty ~/.config/ghostty/config "$HOME/Library/Application Support/com.mitchellh.ghostty/config.ghostty" "$HOME/Library/Application Support/com.mitchellh.ghostty/config"; do
     [ -f "$f" ] && cp -p "$f" "$f.backup-$(date +%Y%m%d-%H%M%S)" && echo "backed up: $f"
   done
   ```

2. Look for keys that the factory file also sets:

   ```zsh
   grep -n -E 'macos-option-as-alt|clipboard-paste-protection|confirm-close-surface|macos-applescript|config-file' ~/.config/ghostty/config.ghostty ~/.config/ghostty/config 2>/dev/null
   ```

3. If `~/.config/ghostty/factory.ghostty` exists from an earlier setup, compare it with the contents below and keep your file if the four settings are there. Else create it with the contents below. Delete any line from it that you do not want to override. Ghostty reads `config-file` files after the main file, so a key in `factory.ghostty` overrides the same key in your main file.
4. If it is not there yet, add this line at the end of your main Ghostty config. The `?` makes the file optional. Type it in your editor. Do not type it on the zsh command line:

   ```
   config-file = ?factory.ghostty
   ```

   A relative path is relative to the file that contains the `config-file` line.
5. Reload Ghostty (Ghostty menu > Reload Configuration) and check for config errors.
6. Optional quick terminal. Add these two lines to `factory.ghostty` only if you do not already use `cmd+backquote`. It needs Accessibility permission for Ghostty in macOS System Settings:

   ```
   quick-terminal-position = top
   keybind = global:cmd+backquote=toggle_quick_terminal
   ```

```
{{PART:factory.ghostty}}
```

Why each setting stays:

- `macos-option-as-alt = left`: the left Option key sends Alt. OpenCode uses Alt keys (for example `alt+up` and `alt+down` for session tabs, `alt+return` for a new line in the input; OpenCode keybinds docs, checked Dec 4, 2026). The Worktrunk picker uses Alt keys (`Alt-c` create, `Alt-x` remove, `Alt-p` preview) and says that on macOS the terminal must send Option as Meta (https://worktrunk.dev/switch/, checked Dec 4, 2026). The zsh line editor uses Alt for word moves. The right Option key still types special characters.
- `clipboard-paste-protection = true`: Ghostty asks before it pastes text that can run commands (for example several lines). You paste commands from the factory and from the orchestrator into zsh.
- `confirm-close-surface = true`: Ghostty asks before it closes a window or tab with a running program, so a running OpenCode session with its subagents does not stop by mistake.
- `macos-applescript = false`: no other app can type into the terminal where OpenCode and your git login run.

### Risks of the no-commit design

- `git clean -fdX` and `git clean -fdx` delete ignored files. In a home (the main checkout or another worktree where you start OpenCode), that deletes `.factory/` with your specs, tasks, approved tasks, ledger and findings. Use `git clean -fd` (no `x` or `X`), which keeps ignored files. The agents are not allowed to run `git clean`. Back up `.factory/` of each home, for example to a folder in `~/factory-kit/backups/<repo>/` (never into the work repo).
- Search tools can skip ignored files. Tested in OpenCode 2.3.2: the `grep` tool found nothing in `.factory/` with no path, and found the files with `path: ".factory"`. The `glob` tool found nothing in `.factory/`, also with `hidden: true`. The `read` tool reads `.factory/...` by exact path. The prompts give the agents exact paths, and `factory-rules.md` tells them that search can skip these files.
- The repo can track an `opencode.json`, a `.opencode/` folder or an `AGENTS.md`. See the table in C3. A tracked `.opencode/opencode.json(c)` stops `factory-init`.
- A teammate's or a tool's change to the repo config can change the factory. A `.gitignore` rule never hides a tracked file, but a tracked `.config/wt.toml`, `.husky/`, lefthook or pre-commit config can add hooks, and a tracked `opencode.json` can add rules. `factory-integrity` fails when a `factory/*` branch changes these files, and warns on your own branches.
- A hook manager can set `core.hooksPath` again (husky on `npm install`). Then the factory hooks do not run until `factory-init` runs again (C3).
- `git commit --no-verify` skips all hooks. The agents are not allowed to use it, but you can.
- No CI gate. See "The gate is local only" below.
- The orchestrator and the agents can read the kit files. They cannot edit them (policy deny), but the kit is not secret.

### The gate is local only

There is no `.github` workflow, because that is a committed file. What you lose:

- No server-side check. A push from another computer, a push with `--no-verify`, or a teammate's push is not gated.
- Pull requests show no `factory-gates` status, and branch protection cannot require it.
- The verdict note is local, so a reviewer cannot see it. Paste the verdict into the PR description if your team wants it.

What stays: the team's own CI runs as before. The pre-commit and pre-push hooks run on your Mac, and the agents run the gate themselves.

---

{{PART:partD.md}}

---

## Notes and limits

Version 3.5, tested on Linux (Dec 6, 2026, MST) with the same scratch setup (Worktrunk 0.83.0, a local bare remote). No OpenCode run. The test files are `review35.py` and `review35.sh` in `tests/` of this repository (not in the kit):

- `review35.sh` (81 checks): `factory-run --docs-seed` copied the repo glossary into `.factory/docs/<request>/` and did not overwrite a draft; `--apply-docs` was refused before `--start`, then committed the drafts on `factory/<request>` (the home, `dev` and `origin/dev` did not change, `git status` stayed empty), compared each file with its draft, made no second commit for the same drafts, committed again after a draft changed, and refused a draft path that is not `GLOSSARY.md`, `GLOSSARY-MAP.md` or `docs/adr/*.md` (nothing copied), a set lock and a dirty tree. `.factory/UNDERSTANDING.md` reached the worktree. `factory-review` skipped a documentation-only branch and a change of 1 line, refused with no `APPROVE` note, a set lock, a dirty tree, and a run inside a request worktree, printed the full SHAs, the `AGENTS.md` files and the coding standards, gave four briefs with the pinned SHAs, the answer format and the surgical changes check, made GitLab style links (also for a host with no "gitlab" in its name), GitHub style links and local links, refused bad paths and lines, recorded round 1 and round 2, skipped an already reviewed commit and refused a third round. The git commands of the review agents (`diff`, `show SHA:path`, `blame -s BASE..HEAD`, `log -n`) worked from the home. The 3.4 `factory-ship` tests (10 cases, `ship34.sh`) gave the same results as in 3.4.
- `review35.py` (316 checks, a model of the documented permission rules, not OpenCode): the config parses; `build` and `plan` are not disabled and not named in the repo config; no kit or setup file says they are turned off, `default_agent` is `factory-orchestrator`, `subagent_depth` is 2; no command file is named `build`; each review agent has a model line (`PROVIDER/<model name>` until the allow step) and no vendor name outside it, denies edit, web and skills, allows only `git diff`, `git log`, `git show` and `git blame`, and denies `git push`, `gh`, `glab`, commits, pipes, redirects, `;`, `&`, `$(`, backticks, `--output` and `--ext-diff`; no review agent can start any subagent; only the orchestrator may start the review agents or run `factory-review`; the policies and global denies apply to `build` and `plan`; both builder prompts hold the four working rules; the three grill skills are present with the license and the pinned commit; the orchestrator prompt grills first, before the plan, the approval and the start.

Version 3.3 and 3.4, tested on Linux (Dec 4 and 5, 2026, MST) with Worktrunk 0.83.0 (`wt` binary from the release), git, GNU bash 5.2, shellcheck, a scratch repo with `main` and `dev` (upstream `origin/dev`) and a local bare repo as the remote. No OpenCode run, no model, no real GitLab or GitHub. The 3.4 tests use a stub `glab`, a stub `gh` and a stub `ssh` (every host reaches the local bare repo). Results:

- `factory-init` in the `dev` worktree made it a home (`.factory/` with `requests/`), and `git status --porcelain` stayed empty.
- `factory-run --start r1` in `dev`: Worktrunk made `factory/r1` from `dev` and the worktree `<project>/r1`, the pre-start hook set it up, and the request file recorded base `dev`, upstream `origin/dev` and the worktree path. Refused, with nothing created: a request name with capitals or `_` (exit 2), a run inside a request worktree, a `dev` with a commit that `origin/dev` does not have, a detached HEAD, a `dev` with no upstream, and a request name whose folder exists (`main`; Worktrunk stopped).
- `factory-run r1 T-1 build` printed the subagent call and set the lock. A second run was refused until `--release`. An unapproved task was refused. A new task on the same request moved the old handoff files to `handoff/done/<task>/` and set `TASK_START` to HEAD. The verify call showed the task diff (`TASK_START..HEAD`) and the request diff.
- `factory-sync`: no change when the target was already merged in; when a teammate pushed to `dev`, a merge commit in the request worktree, and the folder `dev` did not change. The earlier `APPROVE` then did not count. A conflict gave exit 4 two times; after the resolve commit and a new `APPROVE`, `--check` said DONE.
- `factory-ship` 3.4, GitLab, host with no "gitlab" in its name: path `glab` ran `glab mr list` (before the push), a plain push (no push options reached the remote), then `glab mr create --source-branch factory/<r> --target-branch dev --title ... --description ... --push=false --no-editor --yes`; the link was printed and saved as `mr=` and `ship_path=glab` in the request file (exit 0). With no `glab`, and when `glab mr list` failed, it printed `path: push options (fallback: <reason>)` and the remote received `merge_request.create`, `merge_request.target=dev` and `merge_request.title` (exit 0 with the link). When `glab mr create` failed after the push, it gave exit 5 and the manual glab command (a push option cannot act on a branch that is already on the remote; checked: git sends nothing when the branch is up to date). When glab listed an open merge request, it reused it and did not create one. Refused as before: no `APPROVE`, a lock, a changed tracked file, a title with two lines (exit 2), a protected name pattern, and a remote branch with a commit that is not on this computer.
- Forge detection: `git@github.com:...` gave GitHub (`path: gh`; stub `gh pr view`, then `gh pr create --base dev --head factory/<r>`; link printed; without `gh`, exit 5 and the compare link). `git@git.corp.example:...` gave GitLab. `git config factory.forge github` on that host gave GitHub. `factory.forge bitbucket` was refused.
- pre-push hook: from the request worktree, a push to `dev` and a force-push (also as `HEAD:refs/heads/factory/r1`) were refused. A force-push from the `dev` folder to `factory/r1` was refused. I found and fixed one gap here: a push of `HEAD:<factory branch>` skipped the fast-forward check.
- `factory-status` showed the request table, `--summary` named the folder as a home or a request worktree, and `--handoff` worked. `wt remove factory/r1` removed the worktree and kept the unmerged branch.
- `bash -n` and shellcheck found nothing in all scripts. The kit config parsed (104 policies, `default_agent` is `factory-orchestrator`).

The tests below are for version 3.0 (Nov 18, 2026, MST): Linux with OpenCode 2.3.2, Worktrunk 0.82.0, git, GNU bash 5.2 and GNU tools, and a local stub model server (no real model). In 3.0 each task had its own branch `task/<task>` from the default branch, and the sync fast-forwarded the main checkout; version 3.3 changed both (Part D). I did not run macOS. The subagent flow (3.2 and 3.3) is not tested with a live OpenCode. Part D, D5, lists what is not verified.

Global install, tested with a temporary HOME and XDG_CONFIG_HOME that had a global config before the install (your own `opencode.jsonc` with `model` and `policies` keys, your own agent `reviewer.md`, command `build.md` and skill `my-notes`):

- `factory-install` made 27 links (5 agents, 11 commands, 11 skills; version 3.2 adds a sixth agent, `factory-builder-strong`). Your files had the same hashes before and after. A second run made 0 links. `--check` passed. `--remove` removed only the kit links.
- It stopped and changed nothing for: a real file `commands/factory-build.md`, a key `factory-orchestrator` in the global `opencode.jsonc`, and a skill `grilling` with other text in `~/.agents/skills`. A skill with the same text was used, and no link was made. It refused to run inside a factory repo.
- `opencode debug agents` listed the 5 factory agents with their models, and your own `reviewer`. In 3.2 to 3.4 `build` and `plan` were not listed in a factory repo, because the config disabled them. Version 3.5 does not disable them.
- In a repo with no factory setup: the factory agents could not run `git push`, `kubectl`, `docker push` or `helm install`, or edit `.gitlab-ci.yml` or `.gitlab/`. `factory-status --summary` printed `NOT A FACTORY REPO`, and `factory-sync` and `factory-run` refused. Your own `build` agent still worked there. The `factory` wrapper refused.
- TUI (OpenCode 2.3.2): in a factory repo, `factory` started OpenCode with `Factory-Orchestrator · <strong model>` under the input box. In a repo with no setup, the footer showed `Build`, and `/factory-init` ran on the orchestrator and the strong model and ran `factory-init --main`. After a restart, the default agent was the orchestrator. `Shift+Tab` cycled through the 4 primary factory agents only (version 3.0 modes). `Ctrl+X` `A` opened the agent list. From the builder, `/factory <text>` ran on the orchestrator and the session stayed on it. `/factory-status` ran `factory-status --summary` on the orchestrator.
- Permission probes with the `factory-*` names (63 checks): the orchestrator, the builder and the verifier had the same results as before the rename. The verifier loaded `code-review` and `diagnosing-bugs`. The builder loaded `resolving-merge-conflicts` and `factory-gate` only. No agent except the orchestrator could run `factory-sync`.

Default branch and sync, tested with a local bare repo as the GitLab remote, for a `main` project and a `master` project (21 checks each):

- `factory-init --main` found `main` and `master` from `origin/HEAD`. The task worktrees went beside the default-branch folder (`<project>/T-7`). Task IDs `main` and `master` were refused.
- `factory-sync`: a clean fast-forward of the main checkout; a merge commit in the task; refusal (and no change) for a dirty main checkout, another branch and a non-fast-forward; exit 3 when the fetch failed; exit 4 on a conflict and again on a second run; a resolve with `git commit --no-edit` passed the hooks; a conflict in a file that a new `include: local` line protects took the default-branch version, and `factory-integrity` passed after the merge; a resolve that deleted a test was blocked by the gate.
- The `APPROVE` on the pre-merge SHA no longer counted: `--check` said NOT DONE, and pre-push refused the merge commit. After a new `APPROVE` on that exact HEAD, `--check` said DONE and the push passed. A commit on top of an approved SHA was refused.
- Idempotency (`master` project): 3 runs gave identical snapshots of `info/exclude`, `git config --local --list`, the hook wrapper hashes and the `.factory/` hashes. Your edits in `.factory/` stayed. One run repaired each drift item. A changed default branch on `origin` gave a WARN and no switch. The sibling-first and default-first orders both worked.

No-commit design, tested in a sample repo with a husky-style hooks folder (`core.hooksPath = .husky/_`), a main checkout and Worktrunk worktrees (one with a space in its path):

- After `factory-init --main` and after each `wt switch --create`, `git status --porcelain` was empty in the main checkout and in each worktree (up to 5 worktrees at one time). `git check-ignore` named `info/exclude`.
- Spec-phase skills (stub model, OpenCode 2.3.2): the orchestrator loaded `grilling`, `wayfinder` and `to-questionnaire`, and wrote to `.factory/docs/adr/`, `.factory/wayfinder/` and `.factory/questionnaires/`. It could not write `GLOSSARY.md`, `docs/adr/0001-x.md`, `.gitlab-ci.yml` or `.factory/approved/`. The builder and the verifier could not load `grilling`, `grill-with-docs`, `wayfinder`, `to-questionnaire` or `handoff`, and the builder could load `factory-gate`. These skills do not add a shell or edit permission. `git status` stayed clean.
- Verify-phase skills (stub model): the verifier loaded `code-review` and `diagnosing-bugs`. The builder and the orchestrator could not load them. With these skills the verifier still could not edit `app.py` or `.factory/findings.md`, and could not write a git note other than `git notes --ref=factory add`. Unverified: a full review with two real `factory-reviewer` subagents.
- The Worktrunk user `pre-start` hook ran `factory-init` in each new worktree: the config link, the approved task copies, the spec copies and the hooks were in place before `wt switch` returned. The per-project form (`[projects."<id>".pre-start]`) worked too.
- In a fresh task worktree, the pre-commit hook ran `factory-init --check`, `factory-gate fast` and then the husky `pre-commit` and `commit-msg` hooks. The pre-push hook blocked a `task/*` branch with no verdict, passed it with an `APPROVE` note, passed the push input to the husky `pre-push` hook, and blocked a push of `refs/notes/factory`.
- A plain `.git/hooks/pre-commit` ran after the factory checks. A staged factory file (`git add -f .factory/...`) stopped the commit.
- `factory-init` stops when the repo tracks `.opencode/opencode.jsonc`. When husky set `core.hooksPath` back to `.husky/_`, `factory-init` set it back to the factory hooks. When another path was set, it failed, and the Worktrunk hook then made `wt switch` exit 1 (the worktree stayed). `factory-init --remove` restored the old hooks setting.
- OpenCode loaded the linked `.opencode/opencode.jsonc` (a symlink to the kit). Global Markdown agent and command files that are symlinks into the kit loaded (tested). The `instructions` entries `~/factory-kit/standards/...` and `.factory/notes.md` (an ignored file) loaded, after the tracked `AGENTS.md`.
- The OpenCode background service kept the old config after I changed the kit config. `opencode service restart` loaded the new config.
- `factory-integrity`: the earlier sample repos for Gradle (Java and Kotlin), Maven, Python, TypeScript and Helm with a Dockerfile and Kubernetes manifests gave the same results as before, except the new message text. A `task/*` branch that changed `.husky/`, `.gitignore`, `AGENTS.md` or `.config/wt.toml` failed; your own branch got a WARN.
- shellcheck 0.11.0 found nothing in the scripts. The kit config passed the JSON schema from https://opencode.ai/config.json (copy of Nov 17, 2026).

Also in version 3.5 (the pstack items and the review fix rule), with `pstack35.sh` and `pstack35.py` (in `tests/`):

- `pstack35.sh` (106 checks, scratch repo, stub `glab`, `gh`, `ssh` and `opencode`): `factory-review --approve-fix` refused with no round, with kept 0, with a moved branch tip, with no `Review-fix: round 1` line, with more ACs than kept issues, with a bad or missing task, for a second fix task, for the same task again and after round 2 (round 3 cannot be recorded); it approved the one good fix task without a click (the file in `.factory/approved/`, `fix_task=` in the request file) and `factory-run` accepted it; a normal task with no approval was still refused by `factory-run`. `factory-log` wrote a header and rows, kept 6 fields when a cell had a tab or line break, quoted a leading `=`, refused a token-like cell and a wrong phase, and refused to run in a request worktree. `factory-run <request> <task> repro` printed the verifier call, set the lock and was refused while the lock was set. `factory-ship --body-file`: body passed to `glab mr create` and to `gh pr create`; the push-option fallback carried the body with `\n`; a backslash on that path gave a warning and the factory line; refused with exit 1 and nothing pushed for more than 40 lines, a missing, extra or wrongly ordered heading, a token-like text, a file outside `.factory/review/`, a link, a missing file and more than 6000 bytes; the optional Tradeoffs section was accepted; with no `--body-file` the text was the 3.4 factory line; exit 5 and the printed glab command stayed. `factory-status --models`: OK, FAIL and WARN cases (Gemini Pro verifier with a Flash builder is no FAIL, a Flash verifier with a Flash builder is a FAIL, a model that the stub `opencode models` does not list, a placeholder, no `opencode` on the PATH, an override in the repo config).
- `pstack35.py` (71 checks): the orchestrator text for the fix without a click, the click rules that stay (`factory-approve` and `factory-ship` ask, the strong builder click), R1 to R14 in the prompts, the `factory-log` allow and deny order, no dash characters, no vendor tool named as a dependency, and no run of 8 words that is also in the pstack sources (so no pstack license file is needed).

Version 3.7 (Dec 6, 2026, MST), test files in `tests/`, Python 3.13 on Linux; both Python scripts are also parsed with the Python 3.9 grammar (the macOS system python3):

- `models37.py`: the allow list. A list with one provider prefix, and the same list with another prefix (the IDs follow the prefix); a list that misses preferred models (the closest known model by tier is used, the family rules hold, a model that the script does not know is never chosen by itself and gives an `ASK` line); a list with only one family (refused, nothing written); an empty list, a blank line in the list, a line with spaces, a line with no provider prefix and the placeholder provider (each refused with a message, nothing written); `--set` and the saved overrides; a dry run writes nothing, `--apply` writes the list and the main set into the kit; `use fallback` and `use main`; running the step again after the list changes; `check` and `check --json`; the preferences have a model for each agent and pass the family rules; 3.9 grammar, standard library only, no dash characters, no Claude, Anthropic, Grok or xAI name; the edit functions of `factory_setup.py`.
- `install37.sh`: a fresh install in a temporary HOME. The extract command of Part 0, a dry run (nothing changed, the table of models printed), `--apply` with a list, `--check`, a second `--apply` (nothing new), a project with a `dev` worktree and a second project with two worktrees, given in a projects file, a project that has no main worktree in the list, a plain folder, a missing path and the kit folder itself (each skipped and reported), a wrong list (nothing written), the backup of an existing file before it is changed, the kit folder given with `--kit` and with `$FACTORY_KIT`, and the checks with a stub `opencode models`. Nothing was committed, reset or pushed, and `git status` stayed empty in each project.
- A text test: no file of the kit, this file, `install.md`, the tests or the research report holds the old company folder name or the old gateway provider name (case does not matter); no file says that `build` or `plan` is turned off; the name of the old terminal tool does not appear in any of them.
- The earlier tests (`review35.py`, `review35.sh`, `pstack35.sh`, `pstack35.py`, `install35.py`, `ship34.sh`) pass with the 3.7 kit; the asserts for the review agent model line (now `PROVIDER/<model name>` until the allow step) and for the model check (now in `factory_models.py`) were changed.

Not tested:

- macOS, zsh as the login shell, bash 3.2 and BSD tools (`awk`, `sed`, `cp -R`, `readlink`, `pwd -P`). The scripts use no bash 4 features (no `readarray`, `mapfile`, associative arrays, `${x,,}`, `;&`), no `sed -i`, no `grep -P`, only POSIX `tr` classes, and only `find`, `grep` and `awk` options that BSD tools also have.
- Worktrunk on macOS, Worktrunk shell integration (`wt switch` with `cd`), and `wt merge`.
- A real husky install (`npm install` with `prepare`), real lefthook and real pre-commit framework hooks. I used hook folders that behave like them.
- The allow step with a live OpenCode and a real gateway, the tier prices and the cost per request (an example in `install.md`, section 3.4), and `factory_setup.py` with the macOS system python3.
- Real models, Ghostty, and `cargo nextest` with the factory tool config. For 3.5: a live OpenCode run of the review step, of four subagents that start at the same time, of the grill with the three skills, and of an `agents` model entry for a file based agent; a commit hook that refuses the docs commit of `--apply-docs` (the script restores the files in that case, not tested); a real model that follows the four builder rules. For the pstack items: a live OpenCode run of the repro step, the Attention block and the merge request body; `opencode debug agents` output (the key names of its model object are not verified); a real `glab mr create` with a long multi-line description; a real GitLab push option with `\\n`; and whether a real verifier model follows the two-wrong-versions and blast radius steps.
- A global `~/.config/opencode/AGENTS.md` together with the factory instructions.
- A real GitLab remote with your credentials (SSH or HTTPS). `factory-sync` sets `GIT_TERMINAL_PROMPT=0` and SSH `BatchMode`, so a login prompt does not hang: the fetch fails with exit 3, and the orchestrator tells you. Run `git fetch` yourself in your terminal to log in.
- The agent color in the TUI, and the `/agents` command (from the docs).

Other notes:

- The checks in `factory-integrity` are pattern checks on the diff. They catch the usual ways to skip or weaken a test. They do not understand the code. The coverage check compares the sum of the numbers on threshold lines before and after the change, so a threshold that moves to a different scale (0.8 and 80) can give a wrong result.
- The infra deny lines in `policies` match text. The leading `*` also blocks a command that only mentions these words, for example a commit message with "kubectl" in it, or a Gradle test filter with "deploy" in it. Change the message or run that command yourself. The same is true for the `wt merge`, `wt remove`, `git clean` and `factory-approve` lines.
- Agents never run `kubectl`, not even `kubectl apply --dry-run=client`. Unverified: that a client dry run never contacts the cluster (it can need the cluster for API discovery). `kubeconform` validates manifests with no cluster.
- `factory-integrity` does not support file paths with spaces in test files.
- The pre-commit hook checks the commits that are already on the branch, not the commit that you make now. The next commit checks it. The exception is a merge commit: then it checks the staged merge result.
- `opencode run "/factory-build T-1"` does not run the command; it sends the text (tested with OpenCode 2.3.2). For the manual way (D3), use the TUI.
- The `Factory-Role: verifier` trailer is a check against mistakes, not proof, because anyone can type it. The builder permissions are the main control.
- The "3 attempts" and "about 150 lines" limits are starting values. Change them after `/factory-retro` shows what works for your weak model.
- Unverified: the exact OpenCode wildcard rules for `edit` paths (for example, that `*` also matches `/`, and that paths are relative to the worktree root). The deny rules for `.factory/`, `.factory/approved/` and `.opencode/` worked in my test.
- Tested for `permissions` and `policies` on Linux: OpenCode checks each part of a chained shell command (`a && b`, `a; b`) separately. Policies matched arguments (`--push`, `--validate`, `-f`). `git -C <dir> clean` did not match `*git clean*`, so the config also denies `git -C`, `--git-dir` and `--work-tree`.
- Unverified: current flags of the gate tools on your versions. I checked these on Nov 17, 2026: Helm 4.3.2, kubeconform 0.8.0 (`-strict`, `-summary`, `-ignore-missing-schemas`), hadolint 2.15.1, kube-linter (`kube-linter lint <path>`), mutmut 3 (`mutmut run`, config in `[tool.mutmut]`), gradle-pitest-plugin 1.19.0, cargo-nextest (`--tool-config-file tool:path`). PIT on changed code only needs the paid Arcmutate Git plugin. Without it, scope PIT with `targetClasses`.
- No model limit (version 3.1). The factory adds no `provider.use` policy, no model list and no plugin. OpenCode then permits each model of each provider that you connect. Each agent and command file still names a default model. If an agent names a model that is not available, OpenCode uses the session model instead (tested with OpenCode 2.3.2). `agents.title.model` set the model of the title request (tested). Unverified: not tested again with a live OpenCode after the removal of the lock.
- Your employer must approve each tool, each provider and each model, and must allow local tools that are not in the repo.
