---
description: "Same builder rules and permissions, strong model"
agent: "factory-builder-strong"
---
Read .factory/handoff/to-builder.md and .factory/handoff/from-builder.md if they exist (context only; the task file wins).
Load the skills of your SKILLS list whose trigger is true, and each one that the "Skills:" line of the handoff names.
Task $1 failed with the normal builder model. Read .factory/tasks/$1.md,
the commits below and the last gate output. First state the root cause in
3 lines or fewer. Then fix it with the smallest change.
End with the HANDOFF block and add the line "Escalated: yes".

Commits of this task (from .factory/TASK_START):
!`git log --oneline "$(cat .factory/TASK_START)"..HEAD`
