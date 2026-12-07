### A4. The list of models, and one model for each agent (the allow-list step)

The factory does not limit the models. It needs one thing from you: the list of models that OpenCode can reach for you. From that list, the factory gives each agent a main model and a fallback model. The list and the choices stay in the kit (`~/factory-kit/models/`). Nothing is written to your global OpenCode config.

1. Get the list. Run `opencode models`. Write the IDs that you accept into a text file, for example `/tmp/allowed-models.txt`, one full ID on each line, exactly as `opencode models` prints it (`provider/model`). A line that starts with `#` is a comment. A blank line between two IDs is an error. The list must have at least one ID.
2. Show the table (this changes nothing):

   ```zsh
   python3 ~/factory-kit/bin/factory_models.py allow --file /tmp/allowed-models.txt
   ```

   The script checks each ID (a blank, a line with spaces, a line with no provider prefix or a wrong form is refused with a clear message, and nothing is written). When `opencode` is present, it warns about each ID that `opencode models` does not list. Then it prints one line for each agent: the main model and the fallback model, chosen only from your list. A preferred model is matched to the ID with the same model name, with any provider prefix. When a preferred model is not in the list, the script takes the closest known model by tier, with the family rules (A4a.1). A model that the script does not know is never chosen by itself. In that case the table has an `ASK` line: choose a model yourself and add `--set factory-verifier=provider/model` (for the agent that needs it).
3. Show the table to the user and ask: "Write these models?" Continue only when the user says yes.
4. Write them: run the same command with `--apply` (or `--yes`). It saves the list and the main set in the kit (`models/allowed-models.txt`, `overrides.txt`, `active-set.txt`) and sets the `model:` line of each kit agent file and the root model and the title model of the kit repo config. It writes nothing when an `ASK` or a `FAIL` line is on the screen.
5. If the list changes later, edit the list (or give a new file) and run steps 2 to 4 again. The assignments are computed again.
6. Use the fallback set on a heavy day: `python3 ~/factory-kit/bin/factory_models.py use fallback --apply` (and `use main --apply` to go back).
7. Quit every OpenCode window, run `opencode service restart`, and run `factory-status --models` in a factory repo. Each model ID must be in the output of `opencode models`.

Until you do step 4, each kit agent file has the placeholder `PROVIDER/<model name>`. `factory-status --models` prints FAIL for a placeholder.

If an agent names a model that is not available, OpenCode does not stop. It uses the session model instead (tested with OpenCode 2.3.2). Thus run the check of step 7.

How to see which model a session uses (at run time):

- In the OpenCode TUI, the line under the input shows `<Agent> · <model name> <provider name>`, for example `Builder · <model name> <provider>`. After a slash command, OpenCode prints `Switched agent to …` and `Switched model to …`.
- `/models` in the TUI lists all the models that you can use.
- `opencode debug agents` (in the repo) prints each loaded agent as JSON with its model. Not verified: the key names of the model object (a public report of `opencode debug agent <name>` shows `providerID` and `modelID`; an older note in this file said `id`) and the output format of OpenCode 2.3.2. The factory scripts do not read this output; `factory-status --models` reads the agent files, the `agents` object of the kit repo config and `opencode models`.
- A subagent runs in a child session. Open it with the subagent picker under the input box. Its line shows the agent and model of that child.

### A4a. Change one model

To change one model by hand, edit the `model:` line of the kit file, for example `~/factory-kit/opencode/agents/factory-review-bugs.md`, with an ID from `opencode models`. A better way is `factory_models.py allow --set factory-review-bugs=provider/model --apply`: the choice is saved in `models/overrides.txt` and stays when you run the step again. You can also add an entry to the `agents` object of the kit file `opencode/factory-repo.jsonc` (it wins over the agent file in `factory-status --models`). Do not put these keys in your global `opencode.jsonc`: `factory-install` stops on a key that starts with `factory`. Unverified with a live OpenCode: that an `agents.<id>` entry replaces the model of a file based agent. The agent file line is the sure way.

Four reviewers start at the same time. If your gateway limits parallel requests, give them the same model, or use a model with a higher limit.

#### A4a.1 Check the models, and which model for which job (version 3.7)

After each change of a model, run `factory-status --models` in a factory repo. It runs `bin/factory_models.py check` (Python 3.9 or later) and prints `FAIL`, `WARN` or `OK` lines: a placeholder that is not replaced, a model that `opencode models` does not list, a verifier with the family of the builder (FAIL), a verifier with the family of the strong builder (WARN), a reviewer with the family of the builder (WARN), and a Gemini model of unknown class (WARN). Families (version 3.7): every `gemini-4-*` model is one family `gemini-4` (Google: Gemini 4 Carbon is based on Gemini 4 Argon, and Hydrogen pairs with Carbon); other Gemini models are `gemini-pro` or `gemini-flash` (Gemini Pro and Gemini Flash are different families); `gpt-oss-*` is `gpt-oss` (the open-weight line), `gpt-5.x` is `gpt`; `nova-*` is `nova`; `nemotron-*` is `nemotron`; other names are cut at the first digit, dash or dot. A Gemini name with no known class is `gemini-other` with a WARN. If `opencode` is not found, the model IDs are "not verified" (a WARN line). The orchestrator runs the same check in its first reply. `factory_models.py sets` checks the family rules of the main set and the fallback set.

| Job | Which model | Why |
|-----|-------------|-----|
| Orchestrator, planner | The strongest model that you can use | They grill, plan and judge. A weak plan costs more than a slow model. |
| Builder (`factory-builder`) | A weak or fast model (for example a Flash class model) | Tasks are small and exact. The verifier catches mistakes. |
| Strong builder | A strong model | It handles escalations and merge conflicts. |
| Verifier | A strong model of ANOTHER family than the builder | A checker of the same family shares the same blind spots. |
| Reviewers (`factory-review-*`) | The session model, or a model of another family than the builder | Four reviewers start at once; give them a model with a high rate limit. |
| Scorer (`factory-review-score`) | A mid-size model is enough | It checks each issue against the code and gives a number. |

With Gemini only, a common set is: builder Flash class, strong builder and verifier Pro class. The check then prints one WARN (the verifier and the strong builder share a family); a model of another vendor for the verifier removes it.
