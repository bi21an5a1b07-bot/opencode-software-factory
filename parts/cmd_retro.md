Do a factory retro.
1. Read .factory/ledger.md and .factory/findings.md.
2. Report: escalation rate, verifier rounds per task, escaped bugs, reverts,
   and which task types needed the strong model.
3. For each pattern with a count of 3 or more (2 when the same pattern came back after
   a fix), propose one enforced check (lint, factory-integrity rule, permission rule)
   and one line for ~/factory-kit/standards/factory-rules.md or
   .factory/notes.md. A rule that only text enforces is a wish: list each rule that
   failed twice, and for each say what check would make it impossible (first choice: a
   type, a lint or a permission; last choice: more text). Add the rule and its check to
   the "Rule table" of .factory/findings.md.
4. Write the proposal to .factory/retro-<YYYY-MM-DD>.md.
   Do not change gates, hooks or config yourself.

!`git log --oneline -30`
