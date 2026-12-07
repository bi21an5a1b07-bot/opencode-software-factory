## Part D. Reference: requests, subagents and ship

Part D explains the design of the flow in C5, and its limits. It needs no new file and no commit.

### D1. The decision

You start OpenCode in the worktree of the branch that the work starts from (for example `dev`). The orchestrator is the default agent there. For one request it makes ONE new branch `factory/<request>` and ONE Worktrunk worktree, based on that branch. All tasks of the request (build, verify, review, fixes, the merge of the newest target) run on that branch, one after the other. When the work passes verification and review and you accept it, `factory-ship` pushes that branch and opens a merge request (GitLab) or a pull request (GitHub) into the base branch.

| Need | How the factory does it |
|---|---|
| Default agent | The repo config sets `default_agent` to `factory-orchestrator`. OpenCode uses it when a session selects no agent. Every worktree where `factory-init` ran has the config link, so `opencode` starts on the orchestrator with no extra step. |
| Base branch | `factory-run --start <request>` reads the branch of the home (the folder where you started OpenCode) and its upstream, for example `dev` and `origin/dev`. It writes them to `.factory/requests/<request>` in the home. The upstream is the merge request target. It never uses `main` or `master` unless that is the branch of the home. |
| One branch and worktree for a request | `wt switch --create factory/<request> --base <base> --no-cd --format json`. Worktrunk picks the path from your `worktree-path` template. The factory uses Worktrunk for every worktree action and never uses the worktree subcommand of git. |
| Subagents share one worktree | Only one subagent at a time. `factory-run <request> <task> <role>` sets the lock `.factory/ACTIVE` in the worktree and refuses while it is there. The orchestrator removes it with `factory-run --release <request>` after the report. The reviewer subagents of the verifier only read, and they run inside the verifier's turn. |
| Task scope on a shared branch | When the task changes, `factory-init` writes `.factory/TASK_START` (the HEAD where the task starts). The verifier and the reviewers check the task diff `TASK_START..HEAD`, and use the request diff `BASE...HEAD` only as context. |
| Model for each worker | Each agent has its own model line (version 3.7, A2 and A4). The model comes from the list that you give the allow step: a main model and a fallback model for each agent. The `subagent` tool has no model parameter, so the strong builder is a separate agent. |
| Folder of a worker | A subagent starts in the folder of the orchestrator. Its first step moves its own session into the request worktree with the session move tool, then it checks `pwd`. It edits nothing before that check passes. |
| See and step in | Each subagent runs in a child session. In the TUI, the subagent picker under the input box and the child session keys open a child, so you can read it and answer its prompts. |
| Sync | `factory-sync <request>` fetches the target (for example `origin/dev`) and merges it into the request branch with a merge commit. It does not change your base branch or your home folder. |
| Finish | `factory-ship <request>` (your click is the acceptance). It checks `factory-sync --check` (DONE), the branch name, and that the push is a fast-forward. Then it runs `git push <remote> refs/heads/factory/<request>:refs/heads/factory/<request>` with the hooks on. GitLab: after a plain push, `glab mr create --source-branch factory/<request> --target-branch <base>` with your own glab login. If glab is missing, or cannot list the merge requests before the push, the push carries the GitLab push options `merge_request.create`, `merge_request.target=<base>` and `merge_request.title` instead. GitHub: `gh pr create --base <base>` with your own gh login. It prints which path ran. |
| Review | After DONE and before you accept, `factory-review <request>` (run by the orchestrator) prints the facts of the review. The orchestrator starts four read-only reviewers at the same time (two for rules files, one for bugs, one for history), then one scorer. Issues with a score of 80 or more stay. Nothing goes to GitLab or GitHub. See D1a. |
| Permissions | Each child uses the rules of its own agent. The orchestrator may start only `factory-planner`, `explore`, `factory-builder`, `factory-verifier` (allow) and `factory-builder-strong` (ask: your click). `factory-ship` is ask for the orchestrator and denied for every other agent. Raw `git push`, `gh`, `glab` and the worktree subcommand of git are hard policies (denied for all agents). |

### D1a. The review step (version 3.5)

- When: the orchestrator runs it as step 9, after `factory-sync --check` prints DONE and before it asks you to accept. Version 3.5 adds it. It does not change `factory-ship`.
- What it reviews: the diff from the merge base of the target (for example `origin/dev`) to the tip of `factory/<request>`, at full commit SHAs. The reviewers read only git objects, so they need no worktree and no lock.
- Skip rules: no change, a change of only documentation files, a change of fewer than 6 lines, or a commit that is already reviewed. The orchestrator writes the reason in `runs.md`.
- Reviewers (they all use the model of your session unless you set one, see A4a): two `factory-review-rules` agents (one for the `AGENTS.md` files of the changed folders, one for the kit coding standards and `.factory/notes.md`), `factory-review-bugs` (clear bugs in the changed lines only) and `factory-review-history` (git log and git blame). Then `factory-review-score` checks every candidate issue and gives a score from 0 to 100.
- Filter: issues below 80 are dropped. Also dropped: issues that exist before the change, nitpicks, what a linter catches, and lines with a suppression comment.
- Depth: the review agents are direct children of the orchestrator and start nothing (`subagent *` is denied for them). `subagent_depth` stays 2.
- Read-only: each review agent denies edit, write, web and every shell command except `git diff`, `git log`, `git show` and `git blame` (with `--output`, `--ext-diff`, pipes, redirects and command substitution denied). No `gh`, no `glab`, no push.
- Output: the orchestrator shows each kept issue with a link (file and lines at the full SHA, GitLab or GitHub style) and writes the round in `runs.md` and in the request file (`review=` lines). A fix of round 1 starts at once, with no click of yours, and you can stop it in chat.
- Fix loop (you decided on Dec 6, 2026 that a review fix needs no approval click; every other task still does): after round 1 with kept issues the planner writes ONE fix task with the line `Review-fix: round 1` and one AC for each kept issue. The orchestrator approves it with `factory-review <request> --approve-fix T-n`, not with `factory-approve`. The helper refuses unless exactly one round is recorded with kept issues, the branch tip is the reviewed commit, no fix task exists yet, and the task file has that line and 1 to `kept` ACs. It copies the task to `.factory/approved/` and writes `fix_task=` in the request file. The builder fixes it on the same branch, then the verifier, sync and round 2. After round 2 the helper always refuses, so there is no third round and no second fix task; you decide about the issues that remain. The merge conflict click for `factory-builder-strong` and the `factory-ship` click stay.
- Rate limits: four reviewers start at the same time. If your provider limits parallel requests, the reviewers can fail or wait. Run the reviewers again with `/factory-review <request>` is not possible for the same commit (it is recorded), so tell the orchestrator to run the failed reviewer again with the same prompt.


### D1b. Ideas from the pstack plugin (version 3.5)

Source: the public `pstack` plugin, https://github.com/cursor/plugins/tree/main/pstack (MIT, Copyright (c) 2026 Lauren Tan, commit ab87fbc). No text is copied: the factory text is written again, so the kit has no pstack license file. Each prompt file that uses an idea has a comment with the credit. Not taken: the arena and swarm skills, several worktrees for one review, the statechart skill, the Cursor-only parts, and the babysit, shipping and autopilot skills.

| Item | What it is in the factory |
|------|---------------------------|
| R1 Attention block | Step 10 of the orchestrator: 5 lines or fewer with what you must decide or look at (the "Not verified" lines, unconfirmed assumptions, remaining review issues, escalations), each with how sure the team is. It feeds the merge request body. |
| R2 Two wrong versions, red run | The verifier names two wrong versions of the code for each AC test and checks by reading that the test fails for both. For a bug task, the builder's Ran line must show a test that failed before the fix. |
| R3 Model check | `factory-status --models` (and one `models:` line in `--summary`): a placeholder not replaced, a model that `opencode models` does not list, verifier family equal to builder family (FAIL; WARN for the strong builder), reviewers with the family of the builder (WARN). Family = model name without provider cut at the first digit, dash or dot; Gemini Pro and Gemini Flash are different families. The orchestrator runs it in its first reply. |
| R4 Blast radius | Task line `Blast: yes`; the verifier lists every user of the changed code with a 5-step "how sure" level. A user at level 1 or 2 goes under "Not verified". |
| R5 Rule table | `/factory-retro` also lists each rule that failed twice, proposes a check that makes it impossible, and fills the "Rule table" in `.factory/findings.md`. A pattern that came back after a fix counts at 2. |
| R6 Decision log | `factory-log` appends one tab-separated row per decision to `.factory/decisions/<request>.tsv` (append only, not in git). Only the orchestrator runs it. |
| R7 Merge request body | `factory-ship --body-file` (see step 11 of the procedure). |
| R8 Shape | The spec has a "Shape" section; a one-way door gets two shapes and a pick, shown to you in step 4. A second opinion from another model: run `/factory-spec` in a new session with that model (a subagent call has no model parameter). |
| R9 Smoke | `.factory/notes.md` has a "Smoke" command. The verifier runs it once on the last task, or writes "Not verified: no run of the real artifact". |
| R10 Repro | After the scorer, the verifier runs one existing command for each kept bug issue (`factory-run <request> <last task> repro`, command `/factory-repro`). It edits nothing and records no verdict. Labels: `RUN: reproduced`, `RUN: not reproduced`, `read only, not run`. A label never drops an issue. |
| R11 Model advice | A4a has a table of which job needs which kind of model. |
| R12 Root cause and premise | The builder writes the root cause in one line before it fixes a bug, and a "Premise:" line after the second failed attempt. `/factory-rework` asks for the root cause too. |
| R13 Refactor pin | Task line `Type: refactor` and a `Pin` (an existing test or command). The builder records "Pin before:"; the verifier runs the pin on HEAD and compares. |
| R14 Comments | A standard and a builder rule: a comment gives a reason that the code cannot show; no comment says what the next line does or what changed. The review agent for standards can quote it. |

What changed from version 3.4, and why:

- New script `factory-review`, new agents `factory-review-rules`, `factory-review-bugs`, `factory-review-history` and `factory-review-score`, new command `/factory-review`, and new step 9 in the orchestrator flow (ship is step 11). The review prompts are written for the factory. They use `AGENTS.md` and the kit rules files, and no tool of any one vendor.
- The orchestrator may run `factory-review` and may edit `.factory/review/*`. Other agents cannot run `factory-review`.
- The grill is now step 1 of the orchestrator flow, in the main session, with `grill-with-docs`, `grilling` and `domain-modeling` (vendored from Matt Pocock's skills at commit 5863806, MIT license file `skills/LICENSE-mattpocock-skills.txt`; vendored and pinned, because a fetch could change or fail, and the skill depends on the other two). The request name comes first. Drafts of `GLOSSARY.md` and ADRs wait in `<home>/.factory/docs/<request>/` (hold, then apply), because the planner stays in the home with no branch (the 3.3 decision) and the orchestrator cannot write the repo. `factory-run --apply-docs <request>` commits them on the request branch after `--start` and compares them with the drafts. The orchestrator also checks the drafts after the grill and writes a missing one itself: the upstream docs report that the file writes of `grill-with-docs` can silently not happen inside an orchestration layer.
- `factory-run --docs-seed <request>` copies the repo's `GLOSSARY.md` files into the draft folder before the grill. `factory-init` copies `<request>-understanding.md` to `.factory/UNDERSTANDING.md` in the request worktree, for the builders and the verifier. The review agents read it from the home.
- The builder prompt (and so `factory-builder-strong`) holds four working rules (think before coding, simplicity first, surgical changes, goal driven execution). A builder cannot ask the user: it writes `Question:` and `Options:` in its handoff, and the orchestrator asks. Rule 3 is also a standard (`standards/coding-standards.md`) and one check of a review agent.
- The built-in `build` and `plan` agents are no longer disabled. The repo config still sets `default_agent` to `factory-orchestrator`, and the factory does not change the prompts or permissions of the two agents. The `policies` of the repo config apply to every agent, also to these two, and no permission can undo them: no `git push`, `gh`, `glab`, `git checkout`, `git switch`, no edit of `.factory/approved/`, `.opencode/`, `factory-kit/`, `.env`, `.gitlab-ci.yml` or `.gitlab/`. The global `permissions` come after the built-in defaults, so `shell *` asks, and the deny lines for `factory-run`, `factory-ship`, `factory-sync`, `factory-approve`, `factory-review` and `wt` apply to them too. The two agents can still edit normal repo files in the home and start the factory subagents with the `subagent` tool (no global rule stops that). This is the built-in behavior that you asked to keep.
- Scripts: new `factory-log`; `factory-status --models`; `factory-review --approve-fix`; `factory-run <request> <task> repro` with the new command `/factory-repro`; `factory-ship --body-file`. The orchestrator may run `factory-log` and `factory-run * repro`; every other agent has `*factory-log*` denied. Prompt changes: orchestrator (steps 3, 6a, 9, 10, 11 and the decision log), planner and `TEMPLATE.md` (Shape, Type, Blast, Pin, Review-fix), builder and `/factory-rework` (root cause, premise, pin, comments), verifier (steps 4b and 5a, two wrong versions, repro mode), standards (comments), retro and findings (rule table), notes (Smoke).
- Fix to the version 3.3 `factory-reviewer`: its start check runs `pwd` and `factory-status --summary`, and its shell rules denied both. It may now run these two commands.

What changed from version 3.2, and why:

- One request has one branch and one worktree. Before, each task had its own branch from the default branch. Now the branch starts from the branch that you are on, so a merge request into `dev` contains only the request.
- Tasks run one after the other, with a lock. One worktree has one index and one working tree, so two agents in it at the same time could mix their changes and commits.
- `.factory/` state lives in the home: the worktree where you start OpenCode. Before, it was always the main checkout. `factory-init` makes a full `.factory/` in each worktree that is not a request worktree, and copies only for a request worktree.
- `factory-sync` merges the upstream of the base (the merge request target), not the default branch, and it does not fast-forward your home any more.
- New script `factory-ship`. It replaces the old rules "nothing goes into GitLab" and "no git push" with one checked push of the request branch. All other pushes stay denied: to the base, to a protected branch, a force-push, a delete, a push of notes.
- The pre-push hook: in a request worktree it allows only `refs/heads/factory/<request>` to the same name, and refuses a push that is not a fast-forward. It still needs the `APPROVE` note on the pushed SHA and still refuses changes to protected GitLab CI files.
- The Ghostty file is back (C5). The factory uses keys with Alt (Option) in OpenCode and in Worktrunk.

What the orchestrator cannot do:

- It does not choose the model of a task. Each agent has its default model (A2). These are defaults, not a limit.
- It cannot run `git push`, `gh`, `glab`, the worktree subcommand of git, `git fetch`, `git merge`, `git pull`, a commit, approve a task or a verdict, add a git note, edit code or tests, or remove worktrees. Its git writes are only `factory-run` (Worktrunk), `factory-sync` and `factory-ship` (after your click). It cannot run `wt merge`, `wt remove`, `wt step`, `wt config` or `wt hook`.
- It does not merge the merge request. You do, in GitLab or GitHub.
- It does not answer permission prompts of a child session. You do.

### D2. Before you start

1. Make sure that A4 (the allow step for the models) is done: `opencode debug agents` (in a factory worktree) shows the model that you expect for each factory agent, also `factory-builder-strong`.
2. Make sure that the Worktrunk hook (C2) is in place, and that you approved the project hooks of the repo, if it has any (C2). The orchestrator cannot approve them.
3. Each worktree where you start OpenCode needs `factory-init` one time (new worktrees get it from the Worktrunk hook). The branch of that worktree must have an upstream on the remote (for example `origin/dev`), with no local commits that are not pushed.
4. Log in once for the host of your remote: `glab auth login` for GitLab (`glab` must be installed), or `gh auth login` for GitHub. `factory-ship` uses these logins and stores no token.
5. To change the kit later, change the kit files, commit them in the local kit repo, run `factory-install`, run `opencode service restart`, and run `factory-init --check` in each worktree where you start OpenCode.

### D3. Recovery and names

- Names: the request name has lowercase letters, digits and `-` (40 or fewer). The branch is `factory/<request>`. The subagent description is `<request> <task> <role>`.
- After a crash or restart, start OpenCode in the home again and type `/factory rebuild the state table and show it`. It uses `factory-status` and `.factory/requests/`. Child sessions of an old orchestrator session do not continue by themselves. The worktree, branch, commits and notes stay. If `factory-status` shows a LOCK but no child works, the orchestrator runs `factory-run --release <request>`, then starts the role again.
- When the merge request is merged, remove the worktree yourself: `wt remove factory/<request>`. Worktrunk deletes the branch when it is merged.
- If a subagent cannot move into its worktree (it replies BLOCKED), use the manual way: `factory-run --release <request>`, open a terminal in the request worktree, start `opencode`, and type the role command, for example `/factory-build T-3` or `/factory-verify T-3`. The command selects its agent and model. (Before the first manual run of a task, let the orchestrator run `factory-run <request> T-3 build` one time, then release, so that the task copies and `TASK_START` are in place.)

### D4. Worktrunk facts (checked on Dec 4, 2026)

Sources: https://worktrunk.dev/switch/, https://worktrunk.dev/remove/, https://worktrunk.dev/list/ and https://github.com/max-sixty/worktrunk (release v0.83.0, Nov 21, 2026).

- `wt switch --create <branch> --base <base>` creates a new branch from `<base>` and its worktree. Without `--base` the base is the default branch, so `factory-run` always passes `--base`. `--base=@` means the current HEAD. `--no-cd` keeps the shell where it is; `--format json` prints one result with `path` and `created_branch`. `-C <path>` runs the command for another folder.
- A new branch tracks its base only when the names are the same, so `factory/<request>` has no upstream. `factory-ship` pushes with an explicit refspec, so it needs none.
- `wt list --format=json` prints `items[]` with `branch` and `worktree.path`. The factory scripts read worktree paths only from it.
- `wt remove <branch>` removes the worktree and deletes the branch when it is merged (`-D` deletes an unmerged branch, `-f` removes a dirty worktree). Only you remove worktrees.
- Tested on Linux with Worktrunk 0.83.0: `factory-run --start` with `--base dev` made the branch from `dev`, and the scripts found the worktree with `wt list --format=json`.

### D5. OpenCode facts, limits and unverified items

Facts from the OpenCode documentation (checked on Dec 4, 2026):

- `default_agent` chooses the primary agent when a session does not select one. Source: https://opencode.ai/docs/config/
- Subagents run in child sessions with a fresh context, always in the background. The parent gets a report when a child goes idle. The `subagent` tool takes an agent ID, a description and a prompt, and returns a `sessionID`. Only agents with mode `subagent` or `all` can be used. Sources: https://opencode.ai/docs/agents/ and https://opencode.ai/docs/tools/
- A subagent uses its configured model, or the model of the parent. The parent's `subagent` rules control which agents it may start. The child uses its own permissions. Sources: https://opencode.ai/docs/agents/ and https://opencode.ai/docs/permissions/
- `experimental.subagent_depth` sets how deep subagents can start subagents. The default is 1. The repo config sets 2 (the verifier starts the reviewers). Source: https://opencode.ai/docs/config/
- The session move tool (`opencode_session_move`) moves a session to another folder at a safe boundary, so work in the new folder belongs in a later call. Source: https://opencode.ai/docs/tools/
- Proxy settings are on https://opencode.ai/docs/network/ (`HTTP_PROXY`, `HTTPS_PROXY`, and `opencode service set env` for the background service).
- The TUI has keys for child sessions: the subagent picker, next and previous child, and back to the parent. Source: https://opencode.ai/docs/cli/keybinds/

Limits:

- A subagent has no folder parameter. Each worker moves its own session (D1). If the move fails, use the manual way (D3).
- One request runs one subagent at a time. Two requests (two worktrees) can run at the same time, but each needs its own home session or careful use of the locks. Run at most 3 subagents at a time, or your provider rate limits can stop them.
- The orchestrator context gets each child report. Keep reports short: the agents end with the HANDOFF block, and the details stay in git and in the handoff files.
- `wt switch` prints progress lines to stderr and the JSON to stdout. `factory-run` reads only stdout.

Unverified (not tested with a live OpenCode for version 3.3 or 3.5):

- That a child session can move itself with the session move tool, and that its edits and shell commands then use the worktree. The `pwd` check stops the work if the move did not happen.
- That `experimental.subagent_depth` in the repo config lets the verifier start the reviewer.
- That a permission prompt of a child session shows in the TUI so that you can answer it.
- That a real strong model follows the orchestrator prompt well, and copies the prompt from `factory-run` without change. Watch the first runs.
- `glab mr create` and `glab mr list` with your GitLab login, the GitLab push options on your server, and `gh pr create` with your GitHub login. The `glab` flags are from https://docs.gitlab.com/cli/mr/create/ and https://docs.gitlab.com/cli/mr/list/ (checked Dec 5, 2026). GitLab documents `merge_request.create`, `merge_request.target=<branch>` and `merge_request.title=<title>` for Git 2.10 and later, on GitLab.com, Self-Managed and Dedicated (https://docs.gitlab.com/topics/git/commit/, checked Dec 4, 2026). Tested only with a local bare remote and a stub `glab` and `gh`; the bare remote only prints the push options.
- That an `agents` entry with a model in the repo config overrides a file based agent (A4a). If it has no effect, put the `model:` line in the agent file.
- That OpenCode starts four subagents at the same time from one orchestrator step, and that the permission rules of the review agents work as the tests of the kit read them (the tests use a model of the documented rules, not OpenCode).
- That a real model finds useful issues, and that the scores filter noise well. Check the first reviews, and change the limit 80 in `factory-review` if needed.
- macOS, a real remote and a real model.

### D6. Remove a saved "Always allow" rule

`factory-approve`, `factory-ship` and the subagent `factory-builder-strong` need your click each time. If you clicked "Always allow" for one of them, OpenCode saved a rule, and `factory-approve`, `factory-ship` or `factory-run` refuses to run until you remove it. OpenCode keeps saved rules in the table `permission` of `~/.local/share/opencode/opencode.db`, one row for each project.

1. Quit every OpenCode window.
2. Back up the database, then remove the rules:

   ```zsh
   db=~/.local/share/opencode/opencode.db
   cp -p "$db" "$db.backup-$(date +%Y%m%d-%H%M%S)"
   sqlite3 "$db" "select action, resource from permission where resource like '%factory-approve%' or resource like '%factory-ship%' or resource like '%factory-builder-strong%' or resource = '*';"
   sqlite3 "$db" "delete from permission where resource like '%factory-approve%' or resource like '%factory-ship%' or resource like '%factory-builder-strong%';"
   ```

3. Run `opencode service restart`.

Unverified: whether OpenCode has a menu item that removes a saved rule. I found the table and its columns in a test database with OpenCode 2.3.2. I did not test this removal with a running OpenCode.
