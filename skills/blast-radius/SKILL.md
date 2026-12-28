---
name: blast-radius
description: "Find what a change can break outside its diff, and prove the one fact that makes it safe with a real run. The factory verifier loads it in step 4b, only when the task file says Blast: yes."
---

<!-- Adapted for OpenCode and the factory from the pstack skill "blast-radius" (https://github.com/cursor/plugins/tree/main/pstack/skills/blast-radius, commit cdc384e, Dec 8, 2026). Changed: the arena step, the PR fetch and the writing skill are removed; the proof is an existing command or an acceptance test. MIT License, Copyright (c) 2026 Lauren Tan. Full text: ../LICENSE-pstack.txt -->

# Blast radius (factory verifier, step 4b)

A list of callers is not the job: a search finds those. The job is the breakage that a
search does not show. A writeup that sounds right proves nothing.

1. Read the change: git diff <start>..HEAD. Name each symbol, config key, file and public
   name that it adds, changes or deletes, and what now behaves differently.
2. Find the one fact that makes the change safe (for example "this call only drops cache
   entries that are already dead"). If that fact holds, most risks are cleared at once.
3. Look where a search stops: the source and pinned version of a library that the code
   calls, when things run (teardown, async order), a JSON or wire format, a database
   column, a config key or a feature flag, another language that reads the same data.
4. For each risk give how likely, how bad, and a real file:line. A search that finds
   nothing is an answer. Never invent a caller or an API.
5. Prove the one fact with a run: an existing test or command that you may run, or an
   acceptance test that you commit (step 2 rules). Paste the key output lines.

"How sure" levels for each user of the change: 1 you said so; 2 you point at the line;
3 you show the bad case cannot happen; 4 you ran a command; 5 you reproduced it in the real
artifact. A user at level 1 or 2 goes under "Not verified".

Put in the verdict under Findings or Methods run: the safety fact and its level (or
"unproven"), each confirmed risk with file:line, and what you checked and cleared.
