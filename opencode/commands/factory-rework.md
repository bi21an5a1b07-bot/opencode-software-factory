---
description: "The builder fixes the findings of the last verifier verdict"
agent: "factory-builder"
---
If the task file and handoff are already inlined below, do not spend a turn re-reading them.
Read .factory/handoff/to-builder.md and .factory/handoff/from-verifier.md if they exist (context only; the task file wins).
Load the skills of your SKILLS list whose trigger is true, and each one that the "Skills:" line of the handoff names.
Task $1 got the verdict CHANGES. Read .factory/tasks/$1.md and the
verdict below. Fix only the findings. Do not change tests to make them pass.
Before you edit, write in 2 lines or fewer why each finding happened (the root cause) and
fix that, not only the line that the finding names. If a first fix did not work, write the
"Premise:" line of the builder rules. Commit, then end with the HANDOFF block.

Last verdict note on this branch:
!`git log -1 --notes=factory --format=%N`
