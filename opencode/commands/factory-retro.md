---
description: "Strong model reviews the factory after every 5 merged tasks"
agent: "factory-planner"
---
Do a factory retro.
1. Use the pre-computed retro counts below (from factory-status --retro); read
   .factory/ledger.md or .factory/findings.md only for pattern details not in the counts.
2. Report: escalation rate, verifier rounds per task, escaped bugs, reverts,
   and which task types needed the strong model.
3. For each pattern with a count of 3 or more (2 when the same pattern came back after
   a fix), propose one enforced check (lint, factory-integrity rule, permission rule)
   and one line for ~/factory-kit/standards/factory-rules.md or
   .factory/notes.md. A rule that only text enforces is a wish: list each rule that
   failed twice, and for each say what check would make it impossible (first choice: a
   type, a lint or a permission; last choice: more text). Add the rule and its check to
   the "Rule table" of .factory/findings.md. When the fix is a check, propose only the
   check: the text rule is the symptom (pstack principle "encode lessons in structure").
   Also count the review issues that start with "tool candidate:" in
   .factory/runs/*.md and an older .factory/runs.md (the review rounds). For each one that came 2 times or more, propose the exact
   check: a line for .factory/checks.txt ("LAYER NAME: COMMAND") or a lint rule. The user adds it.
   Version 4.0: a finding about the same behavior that came 2 times or more becomes a
   proposed business rule with a test: a draft .factory/brc/BRC-<n>.md (rule line,
   paths, the test that proves it). The user approves it; you never edit business-rules/.
   Version 4.4 (the old example): for each pattern with a count of 2 or more, search the repo
   (git grep, then git log -S or git blame on the matches) for the oldest line that has the
   same pattern (for example an old suppression or an old unsafe call): the example that a
   builder can copy. Name it (file:line, commit, date) in the proposal and record it with
   factory-issue add --by planner --req retro --task retro --title "old example: <pattern>"
   --where FILE:LINE --evidence "<the line>" --why "a builder copies it" --severity low|medium|high
   --action "The user decides on a cleanup request". Do not fix it in this retro.
4. Write the proposal to .factory/retro-<YYYY-MM-DD>.md.
   Do not change gates, hooks or config yourself.

!`git log --oneline -30`

!`factory-status --retro`
